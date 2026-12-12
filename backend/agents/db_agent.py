"""
Database Agent - Fully Dynamic NL-to-SQL Agent.

Architecture:
  1. Load DB schema once at startup (cached)
  2. LLM generates a safe PostgreSQL SELECT query from the user message + schema
  3. Security validation (SELECT-only, blocked tables)
  4. Execute the SQL dynamically via SQLAlchemy text()
  5. Return compacted raw rows (the GRM synthesizes the guest-facing answer)
  6. On SQL error: 1 retry with error feedback to LLM
"""
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
import asyncio
import json
import re
import time
import unicodedata

from sqlalchemy import text, inspect
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base_agent import BaseAgent
from backend.models.database import AsyncSessionLocal, engine
from backend.services.hotel_data_catalog import (
    CATALOG_TABLES, GUEST_TABLES, PRIVATE_TABLES, INTENT_TABLES,
    RESERVATION_SAFE_COLUMNS,
)
from backend.utils.temporal_context import hotel_now, build_temporal_context
from backend.config import settings
from backend.config.logging import logger


# ---------------------------------------------------------------------------
# Security: Tables that the guest AI must never access
# ---------------------------------------------------------------------------
BLOCKED_TABLES = PRIVATE_TABLES
# Tables the guest AI IS allowed to read.
# NOTE: menu_templates / menu_template_items / bar_menu_templates /
#       bar_menu_template_items are admin-side draft copies of the live menus
#       (contain test/garbage rows) — the live data is menu_items / bar_menu_items.
#       content_translations is UI-translation metadata; the GRM already answers
#       in the guest's language, so it is intentionally excluded.
ALLOWED_TABLES = GUEST_TABLES

# ---------------------------------------------------------------------------
# Live schema cache (short TTL, force-refreshed after SQL errors)
# ---------------------------------------------------------------------------
_SCHEMA_CACHE: Optional[str] = None   # Human-readable schema string for LLM prompt
_SCHEMA_TABLES: frozenset[str] = frozenset()
_SCHEMA_COLUMNS: Dict[str, frozenset[str]] = {}
_SCHEMA_NEIGHBORS: Dict[str, frozenset[str]] = {}
_SCHEMA_LAST_REFRESH: float = 0.0
_SCHEMA_LOCK = asyncio.Lock()
_SCHEMA_REFRESH_TASK: Optional[asyncio.Task] = None
# Every live table/schema name a guest query must not mention.
_RESTRICTED_NAMES: frozenset[str] = frozenset()


def _partition_tables(live_tables) -> tuple[List[str], frozenset[str]]:
    """Split live table names into the guest allowlist and everything else."""
    names = {str(name).lower() for name in live_tables}
    return sorted(names & ALLOWED_TABLES), frozenset(names - ALLOWED_TABLES)


class DatabaseAgent(BaseAgent):
    """
    Fully dynamic NL-to-SQL agent.
    - No hardcoded keywords, category functions, or field mappings.
    - LLM sees the live DB schema and writes the SQL.
    - Supports 1 retry on SQL execution error.
    """

    def __init__(self, openai_manager_instance, context: Optional[Dict[str, Any]] = None):
        super().__init__(name="DatabaseAgent", model=None)
        self.openai_manager = openai_manager_instance
        self.agent_name = "database_agent"
        self.context = context

    # -----------------------------------------------------------------------
    # Public entry point
    # -----------------------------------------------------------------------
    async def execute(
        self,
        user_message: str,
        conversation_history: List[Dict] = None,
        intent: Optional[str] = None,
        resolved_venue: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Execute a natural-language database query.

        Flow:
          schema → LLM SQL → validate → execute → (retry on error) → raw rows (GRM synthesizes)
        """
        try:
            logger.info(f"DatabaseAgent executing query: {user_message[:120]} | Intent: {intent}")
            start_time = datetime.now()
            total_tokens = 0
            total_cost = 0.0
            verified_sql = self._deterministic_sql(
                user_message, intent, resolved_venue
            )

            # Unknown proper names and description fragments must not depend on
            # the router guessing one domain. Search the whole guest catalog
            # first with a fixed, parameterized query; if lexical search finds
            # nothing, the normal multilingual NL-to-SQL path remains available.
            if intent == "catalog_query" and verified_sql is None:
                catalog_terms = self._scoped_catalog_terms(
                    user_message, resolved_venue
                )
                if catalog_terms:
                    source_types = self._catalog_source_types(
                        user_message, resolved_venue
                    )
                    query_mode = self._catalog_query_mode(user_message)
                    catalog_sql, catalog_params = self._catalog_search_sql(
                        catalog_terms, resolved_venue, source_types, query_mode
                    )
                    catalog_data, catalog_error = await self._execute_sql(
                        catalog_sql, catalog_params
                    )
                    if catalog_error:
                        logger.warning(f"Catalog lexical lookup failed: {catalog_error}")
                    elif catalog_data or resolved_venue:
                        data = self._compact_rows(catalog_data)
                        fallback_answer = self._fallback_summary(data)
                        execution_time = (datetime.now() - start_time).total_seconds()
                        logger.info(
                            f"Catalog lookup completed in {execution_time:.2f}s | "
                            f"rows={len(data)} terms={catalog_terms}"
                        )
                        return {
                            "agent": self.agent_name,
                            "query_intent": "catalog_lookup",
                            "intent": "catalog_lookup",
                            "query_mode": query_mode,
                            "sql": catalog_sql,
                            "query_terms": list(catalog_terms),
                            "request_text": user_message,
                            "resolved_venue": resolved_venue,
                            "data": data,
                            "records_found": len(data),
                            "answer": fallback_answer,
                            "data_summary": fallback_answer,
                            "execution_time": execution_time,
                            "tokens_used": 0,
                            "cost": 0.0,
                        }

            # 1. Use a verified plan for high-confidence catalog facts.
            needed_tables = self._select_relevant_tables(user_message, intent)
            schema_str = None
            sql = verified_sql
            if sql:
                logger.info(f"Using deterministic SQL plan: {sql}")
            else:
                # Dynamic questions inspect the cached live schema. Verified
                # common plans below avoid this network round-trip entirely.
                await self._get_schema_string()
                needed_tables = self._select_relevant_tables(user_message, intent)
                schema_str = await self._get_filtered_schema_string(needed_tables)

                logger.info(f"Filtered DB schema tables: {needed_tables}")
                sql_result = await self._generate_sql(user_message, schema_str, needed_tables=needed_tables)
                sql = self._ensure_bounded_sql(sql_result["sql"])
                total_tokens += sql_result.get("tokens_used", 0)
                total_cost += sql_result.get("cost", 0.0)
                logger.info(f"Generated SQL: {sql}")

            # 3. Safety check
            safe, reason = self._validate_sql(sql)
            if not safe:
                logger.warning(f"SQL validation failed: {reason} | SQL: {sql}")
                return self._error_response(
                    f"Güvenli bir sorgu üretilemedi ({reason})."
                )

            # 4. Execute — with 1 retry on error
            data, exec_error = await self._execute_sql(sql)
            if exec_error:
                logger.warning(f"SQL execution error (attempt 1): {exec_error}")
                # Retry: tell the LLM about the error after loading live schema.
                if schema_str is None:
                    schema_str = await self._get_filtered_schema_string(needed_tables)
                # A migration may have landed after the cached schema was read.
                # Refresh once before retrying so schema changes are immediate.
                await self._get_schema_string(force_refresh=True)
                needed_tables = self._select_relevant_tables(user_message, intent)
                schema_str = await self._get_filtered_schema_string(needed_tables)
                retry_result = await self._generate_sql(
                    user_message, schema_str, previous_sql=sql, error=exec_error, needed_tables=needed_tables
                )
                sql = self._ensure_bounded_sql(retry_result["sql"])
                total_tokens += retry_result.get("tokens_used", 0)
                total_cost += retry_result.get("cost", 0.0)
                logger.info(f"Retry SQL: {sql}")

                safe, reason = self._validate_sql(sql)
                if not safe:
                    return self._error_response(
                        "Yeniden deneme sonrası da güvenli sorgu üretilemedi."
                    )

                data, exec_error = await self._execute_sql(sql)
                if exec_error:
                    logger.error(f"SQL execution error (attempt 2): {exec_error}")
                    return self._error_response(
                        "Veritabanı sorgusu iki denemede de başarısız oldu. "
                        "Lütfen sorunuzu farklı şekilde sorun veya resepsiyona başvurun."
                    )

            # 5. Return raw rows — the GRM synthesizes the guest-facing answer.
            #    (Removing the summary LLM call saves ~1 call per DB query and
            #    lets the GRM see actual values instead of a summary-of-summary.)
            data = self._compact_rows(data)
            fallback_answer = self._fallback_summary(data)

            execution_time = (datetime.now() - start_time).total_seconds()
            logger.info(
                f"DatabaseAgent completed in {execution_time:.2f}s | "
                f"rows={len(data)} tokens={total_tokens}"
            )

            return {
                "agent": self.agent_name,
                "query_intent": "dynamic_sql",   # kept for test suite compat
                "intent": "dynamic_sql",
                "request_intent": intent,
                "request_text": user_message,
                "sql": sql,                       # useful for debugging
                "data": data,
                "records_found": len(data),
                "answer": fallback_answer,
                "data_summary": fallback_answer,
                "execution_time": execution_time,
                "tokens_used": total_tokens,
                "cost": total_cost,
            }

        except Exception as e:
            logger.error(f"DatabaseAgent unexpected error: {e}", exc_info=True)
            return self._error_response(f"Beklenmeyen bir hata oluştu: {e}")

    @staticmethod
    def _deterministic_venue_sql(
        user_message: str,
        intent: Optional[str],
        resolved_venue: Optional[Dict[str, str]] = None,
    ) -> Optional[str]:
        """Return a verified query plan when the requested venue is unmistakable."""
        if intent not in {"restaurant_query", "bar_query"}:
            return None
        message = re.sub(r"\s+", " ", (user_message or "").casefold())
        normalized_message = unicodedata.normalize("NFKD", message)
        normalized_message = "".join(
            char for char in normalized_message
            if not unicodedata.combining(char)
        ).replace("\u0131", "i")
        asks_reservation = bool(re.search(
            r"\b(?:rezerv\w*|reserv\w*|rezerw\w*|booking)\b", normalized_message
        ))
        asks_open = bool(re.search(
            r"\b(?:acil\w*|acilis\w*|open\w*)\b", normalized_message
        ))
        asks_close = bool(re.search(
            r"\b(?:kapan\w*|close\w*)\b", normalized_message
        ))
        asks_hours = bool(re.search(
            r"\b(?:saat\w*|hours?|time)\b", normalized_message
        ))
        named_restaurant = any(term in normalized_message for term in (
            "a la carte", "a-la-carte", "alacarte", "alakart", "snack", "snak",
            "ana restoran", "ana restourant", "main restaurant",
        ))
        mentions_restaurant = bool(re.search(
            r"\b(?:restoran\w*|restaurant\w*)\b", normalized_message
        ))
        mentions_bar = bool(re.search(
            r"\b(?:bar\w*|pub\w*)\b", normalized_message
        ))
        if resolved_venue is None and asks_hours:
            if intent == "restaurant_query" and mentions_restaurant and not named_restaurant:
                return (
                    "SELECT 'restaurant' AS venue_type, name, open_time, close_time, "
                    "reservation FROM restaurants "
                    "WHERE open_time IS NOT NULL OR close_time IS NOT NULL "
                    "ORDER BY order_index NULLS LAST, name LIMIT 100;"
                )
            if intent == "bar_query" and mentions_bar and not mentions_restaurant:
                return (
                    "SELECT 'bar' AS venue_type, name, open_time, close_time "
                    "FROM bars WHERE open_time IS NOT NULL OR close_time IS NOT NULL "
                    "ORDER BY order_index NULLS LAST, name LIMIT 100;"
                )
        if resolved_venue is None and intent == "bar_query":
            return None
        if resolved_venue:
            venue_id = resolved_venue.get("id", "").replace("'", "''")
            venue_name = resolved_venue.get("name", "").replace("'", "''")
            venue_kind = resolved_venue.get("kind")
            asks_operational_fact = (
                asks_reservation or asks_open or asks_close or asks_hours
            )
            asks_alacarte_collection = (
                venue_kind == "restaurant"
                and venue_id == "a-la-carte"
                and bool(re.search(
                    r"\b(?:kac|adet|tane|hangi|hangileri|which|how many)\b",
                    normalized_message,
                ))
                and not any(term in normalized_message for term in ("menu", "menü"))
            )
            if asks_alacarte_collection:
                return (
                    "SELECT 'a_la_carte_venue' AS record_type, name, cuisine, "
                    "reservation, open_time, close_time FROM restaurants "
                    "WHERE id::text LIKE 'a-la-carte-%' ORDER BY name LIMIT 100;"
                )
            # A named venue is scope, not the answer. If another catalog term
            # remains, search/list that term inside the venue instead of
            # collapsing the request into a broad category summary.
            scoped_terms = DatabaseAgent._scoped_catalog_terms(
                user_message, resolved_venue
            )
            if scoped_terms and not asks_operational_fact:
                return None
            broad_menu = any(term in message for term in (
                "ne var", "neler var", "what is on", "what's on", "show me",
                "list", "liste", "was gibt", "was steht", "что есть",
            )) or (
                any(term in message for term in ("menü", "menu"))
                and not asks_operational_fact
            )
            if broad_menu and venue_kind == "restaurant":
                if venue_id in {"a-la-carte", "main-restaurant"}:
                    return (
                        "SELECT r.name AS venue_name, mi.category AS category, "
                        "COUNT(*) AS item_count, "
                        "(ARRAY_AGG(mi.name ORDER BY mi.name))[1:4] AS examples "
                        "FROM menu_items mi JOIN restaurants r ON r.id = mi.restaurant_id "
                        f"WHERE mi.restaurant_id LIKE '{venue_id}%' "
                        "GROUP BY r.name, mi.category "
                        "ORDER BY r.name, mi.category LIMIT 100;"
                    )
                return (
                    f"SELECT '{venue_name}' AS venue_name, category, COUNT(*) AS item_count, "
                    f"(ARRAY_AGG(name ORDER BY name))[1:4] AS examples FROM menu_items "
                    f"WHERE restaurant_id = '{venue_id}' GROUP BY category ORDER BY category LIMIT 100;"
                )
            if broad_menu and venue_kind == "bar":
                return (
                    f"SELECT '{venue_name}' AS venue_name, category, COUNT(*) AS item_count, "
                    f"(ARRAY_AGG(name ORDER BY name))[1:4] AS examples FROM bar_menu_items "
                    f"WHERE bar_id::text = '{venue_id}' GROUP BY category ORDER BY category LIMIT 100;"
                )
            restaurant_id = venue_id
        elif any(term in message for term in ("a la carte", "a-la-carte", "alacarte", "alakart")):
            restaurant_id = "a-la-carte"
        elif any(term in message for term in ("snack", "snak")):
            restaurant_id = "snack-restaurant"
        elif any(term in message for term in ("ana restoran", "ana restourant", "main restaurant")):
            restaurant_id = "main-restaurant"
        else:
            return None

        fields = []
        if asks_reservation:
            fields.append("reservation")
        if asks_open:
            fields.append("open_time")
        if asks_close:
            fields.append("close_time")
        if not fields and asks_hours:
            fields.extend(("open_time", "close_time"))
        if not fields:
            return None

        columns = ", ".join(dict.fromkeys(("name", *fields)))
        table = "bars" if resolved_venue and resolved_venue.get("kind") == "bar" else "restaurants"
        return f"SELECT {columns} FROM {table} WHERE id::text = '{restaurant_id}' LIMIT 1;"

    @staticmethod
    def _deterministic_sql(
        user_message: str,
        intent: Optional[str],
        resolved_venue: Optional[Dict[str, str]] = None,
    ) -> Optional[str]:
        """Return verified read-only plans for frequent, unambiguous hotel questions."""
        normalized = unicodedata.normalize("NFKD", (user_message or "").casefold())
        message = "".join(ch for ch in normalized if not unicodedata.combining(ch))
        message = message.replace("\u0131", "i")
        message = re.sub(r"\s+", " ", message).strip()
        venue_sql = DatabaseAgent._deterministic_venue_sql(
            user_message, intent, resolved_venue
        )
        if venue_sql:
            return venue_sql
        if resolved_venue and DatabaseAgent._scoped_catalog_terms(
            user_message, resolved_venue
        ):
            # The resolved venue/meal is a scope. Remaining terms are filters
            # that belong inside that scope and must not trigger a global plan.
            return None

        room_service_scope = any(term in message for term in (
            "oda servisi", "odama", "odaya", "odana", "room service", "to my room",
        ))
        asks_hours = any(term in message for term in (
            "24 saat", "acik mi", "saat kac", "saatleri", "calisma saati",
            "hours", "open", "round the clock", "24/7", "acil", "kapan",
            "ne zaman", "when",
        ))
        if room_service_scope and asks_hours:
            return (
                "SELECT 'room_service_availability' AS record_type, "
                "COUNT(*) FILTER (WHERE is_available IS TRUE) AS available_item_count "
                "FROM room_service_items LIMIT 1;"
            )

        dietary_terms = {
            "vegetarian": ("vejetaryen", "vegetarian"),
            "vegan": ("vegan",),
            "gluten_free": ("glutensiz", "gluten free", "gluten-free", "colyak", "celiac"),
            "halal": ("helal", "halal"),
        }
        requested_dietary = [
            criterion for criterion, terms in dietary_terms.items()
            if any(term in message for term in terms)
        ]
        if requested_dietary and not resolved_venue:
            clauses = []
            for criterion in requested_dietary:
                if criterion == "vegetarian":
                    predicate = (
                        "is_vegetarian IS TRUE OR name ILIKE ANY "
                        "(ARRAY['%vegetarian%', '%vejetaryen%']) OR "
                        "description ILIKE ANY "
                        "(ARRAY['%vegetarian%', '%vejetaryen%'])"
                    )
                elif criterion == "vegan":
                    predicate = (
                        "name ILIKE '%vegan%' OR description ILIKE '%vegan%'"
                    )
                elif criterion == "gluten_free":
                    predicate = (
                        "name ILIKE ANY (ARRAY['%gluten-free%', '%gluten free%', "
                        "'%glutensiz%', '%glütensiz%', '%celiac%', '%çölyak%']) OR "
                        "description ILIKE ANY (ARRAY['%gluten-free%', '%gluten free%', "
                        "'%glutensiz%', '%glütensiz%', '%celiac%', '%çölyak%'])"
                    )
                else:
                    predicate = (
                        "name ILIKE ANY (ARRAY['%halal%', '%helal%']) OR "
                        "description ILIKE ANY (ARRAY['%halal%', '%helal%'])"
                    )
                clauses.append(
                    "SELECT 'dietary_option' AS record_type, "
                    f"'{criterion}' AS criterion, COUNT(DISTINCT name) AS item_count, "
                    "((ARRAY_AGG(DISTINCT name ORDER BY name) FILTER (WHERE "
                    "name ~ '[A-Za-zÇĞİÖŞÜçğıöşü]' AND name !~ '^[0-9]')))[1:5] "
                    "AS examples "
                    f"FROM menu_items WHERE {predicate}"
                )
            return " UNION ALL ".join(clauses) + " LIMIT 10;"

        pool_or_beach = any(term in message for term in (
            "havuz", "pool", "plaj", "beach",
        ))
        if pool_or_beach and asks_hours:
            return (
                "SELECT 'facility_hours' AS record_type, 'beach' AS facility_code, "
                "beach_open_time AS open_time, beach_close_time AS close_time "
                "FROM beach_pools_info UNION ALL "
                "SELECT 'facility_hours', 'main_pool', main_pool_open_time, main_pool_close_time "
                "FROM beach_pools_info UNION ALL "
                "SELECT 'facility_hours', 'indoor_pool', indoor_pool_open_time, indoor_pool_close_time "
                "FROM beach_pools_info UNION ALL "
                "SELECT 'facility_hours', 'kids_pool', kids_pool_open_time, kids_pool_close_time "
                "FROM beach_pools_info LIMIT 10;"
            )

        spa_predicates = []
        if any(term in message for term in ("sauna", "steam room", "buhar odasi")):
            spa_predicates.append(
                "(name ILIKE ANY (ARRAY['%sauna%', '%steam room%']) OR "
                "tags ILIKE ANY (ARRAY['%sauna%', '%steam room%']))"
            )
        if any(term in message for term in ("hamam", "turkish bath", "hammam")):
            spa_predicates.append(
                "(name ILIKE ANY (ARRAY['%turkish bath%', '%hamam%', '%hammam%']) OR "
                "tags ILIKE ANY (ARRAY['%turkish bath%', '%hamam%', '%hammam%']))"
            )
        if spa_predicates:
            return (
                "SELECT name, is_free, price, requires_reservation, open_time, close_time "
                "FROM spa_services WHERE " + " OR ".join(spa_predicates) +
                " ORDER BY order_index LIMIT 20;"
            )

        if intent == "kids_club_query" and any(term in message for term in (
            "cocuk kulubu", "kids club", "kid club", "mini club",
        )):
            return (
                "SELECT 'kids_club_fact' AS record_type, ks.title, "
                "MAX(CASE WHEN ksi.trigger ILIKE '%hour%' OR ksi.trigger ILIKE '%location%' "
                "THEN ksi.content END) AS hours_text, "
                "MAX(CASE WHEN ksi.trigger ILIKE '%age%' THEN ksi.content END) AS age_text "
                "FROM kids_services ks LEFT JOIN kids_service_items ksi "
                "ON ksi.service_id = ks.id "
                "WHERE ks.title ILIKE '%kids%club%' OR ks.id ILIKE '%kids%club%' "
                "GROUP BY ks.id, ks.title ORDER BY MIN(ks.order_index) LIMIT 1;"
            )

        nearby_targets = []
        for code, terms in (
            ("center", ("merkez", "centre", "center", "downtown")),
            ("beach", ("plaj", "beach")),
            ("mall", ("avm", "mall", "shopping center", "shopping centre")),
        ):
            if any(term in message for term in terms):
                nearby_targets.append(code)
        if nearby_targets and any(term in message for term in (
            "nasil gid", "how do i get", "how to get", "ulas", "yol",
        )):
            predicates = {
                "center": (
                    "CONCAT_WS(' ', name, map_query, section) ILIKE ANY "
                    "(ARRAY['%city center%', '%city centre%', '%downtown%', '%merkez%'])"
                ),
                "beach": (
                    "CONCAT_WS(' ', name, map_query) ILIKE ANY "
                    "(ARRAY['%beach%', '%plaj%'])"
                ),
                "mall": (
                    "CONCAT_WS(' ', name, map_query, section) ILIKE ANY "
                    "(ARRAY['%shopping mall%', '%shopping center%', "
                    "'%shopping centre%', '%avm%'])"
                ),
            }
            selections = []
            for target in nearby_targets:
                predicate = predicates[target]
                selections.append(
                    "SELECT 'nearby_target' AS record_type, "
                    f"'{target}' AS target_type, "
                    f"((ARRAY_AGG(name ORDER BY order_index) FILTER (WHERE {predicate})))[1] AS name, "
                    f"((ARRAY_AGG(distance ORDER BY order_index) FILTER (WHERE {predicate})))[1] AS distance, "
                    f"((ARRAY_AGG(eta ORDER BY order_index) FILTER (WHERE {predicate})))[1] AS eta, "
                    f"((ARRAY_AGG(map_query ORDER BY order_index) FILTER (WHERE {predicate})))[1] AS map_query "
                    "FROM nearby_guide_items"
                )
            return " UNION ALL ".join(selections) + " LIMIT 10;"
        if intent in {"service_query", "recommendation_query"} and room_service_scope:
            asks_alcohol = any(term in message for term in (
                "alkollu", "alcohol", "viski", "whisk", "vodka", "votka",
                "bira", "beer", "sarap", "wine", "kokteyl", "cocktail",
            ))
            asks_drinks = asks_alcohol or any(term in message for term in (
                "icecek", "drink", "kahve", "coffee", "mesrubat", "juice",
            ))
            if asks_alcohol:
                return (
                    "SELECT name, description, price, category "
                    "FROM room_service_items WHERE category IN ('alcohols', 'cocktails') "
                    "ORDER BY category, name, price LIMIT 30;"
                )
            if asks_drinks:
                return (
                    "SELECT name, description, price, category "
                    "FROM room_service_items WHERE category IN "
                    "('beverages', 'alcohols', 'cocktails', 'coffee') "
                    "ORDER BY category, name, price LIMIT 30;"
                )
            if any(term in message for term in (
                "menu yap", "menü yap", "yemek", "dinner", "lunch", "aksam",
                "bütçe", "butce", "dolar", "$",
            )):
                return (
                    "SELECT name, description, price, category "
                    "FROM room_service_items WHERE category NOT IN "
                    "('beverages', 'alcohols', 'cocktails', 'coffee', 'other-services') "
                    "ORDER BY category, price, name LIMIT 40;"
                )

        if intent == "facility_query" and "dart" in message:
            return (
                "SELECT name, description, open_time, close_time, is_paid, "
                "requires_reservation FROM wellness_services "
                "WHERE name ILIKE '%dart%' ORDER BY order_index LIMIT 12;"
            )

        if intent == "event_query":
            now = hotel_now()
            today = now.strftime("%Y-%m-%d")
            current_time = now.strftime("%H:%M")
            if any(term in message for term in ("yarin", "tomorrow")):
                tomorrow = (now.date() + timedelta(days=1)).isoformat()
                return (
                    "SELECT title, description, location, date, start_time, end_time, category "
                    f"FROM events WHERE date = '{tomorrow}' ORDER BY start_time LIMIT 30;"
                )
            if any(term in message for term in ("su an", "simdi", "currently", "right now")):
                return (
                    "SELECT title, description, location, date, start_time, end_time, category "
                    "FROM events "
                    f"WHERE date = '{today}' AND start_time <= '{current_time}' "
                    f"AND end_time > '{current_time}' ORDER BY start_time LIMIT 12;"
                )
            if any(term in message for term in ("bugun", "today")):
                return (
                    "SELECT title, description, location, date, start_time, end_time, category "
                    f"FROM events WHERE date = '{today}' AND end_time > '{current_time}' "
                    "ORDER BY start_time LIMIT 12;"
                )

        if intent == "bar_query" and any(term in message for term in ("kokteyl", "cocktail")):
            is_recommendation = any(
                term in message for term in ("oner", "recommend", "suggest")
            ) or len(message.split()) <= 4
            is_non_alcoholic = any(
                term in message for term in ("alkolsuz", "non alcoholic", "mocktail")
            )
            if is_recommendation and not is_non_alcoholic:
                filters = ["bmi.category ILIKE '%cocktail%'"]
                if any(term in message for term in ("rom", "rum")):
                    filters.append("bmi.description ILIKE '%rum%'")
                if any(term in message for term in ("meyve", "meyveli", "fruit")):
                    filters.append(
                        "(bmi.description ILIKE '%juice%' OR "
                        "bmi.description ILIKE '%strawberry%' OR "
                        "bmi.description ILIKE '%banana%' OR "
                        "bmi.description ILIKE '%pineapple%' OR "
                        "bmi.description ILIKE '%orange%')"
                    )
                where = " AND ".join(filters)
                return (
                    "SELECT DISTINCT b.name AS venue, bmi.name, bmi.description, "
                    "bmi.category, bmi.price_text FROM bar_menu_items bmi "
                    "JOIN bars b ON b.id = bmi.bar_id "
                    f"WHERE {where} ORDER BY b.name, bmi.name LIMIT 10;"
                )

        if intent == "restaurant_query":
            if any(term in message for term in ("hamburger", "burger")):
                return (
                    "SELECT DISTINCT r.name AS venue, mi.name, mi.description, mi.price "
                    "FROM menu_items mi JOIN restaurants r ON r.id = mi.restaurant_id "
                    "WHERE mi.name ILIKE '%burger%' OR mi.name ILIKE '%hamburger%' "
                    "ORDER BY venue, mi.name LIMIT 12;"
                )

            is_main = any(
                term in message for term in ("ana restoran", "ana restourant", "main restaurant")
            )
            if is_main and any(term in message for term in ("kahvalti", "breakfast")):
                return (
                    "SELECT name, description, category, price, is_vegetarian, allergens "
                    "FROM menu_items WHERE restaurant_id = 'main-restaurant-breakfast' "
                    "ORDER BY category, name LIMIT 30;"
                )

            if any(term in message for term in ("a la carte", "a-la-carte", "alacarte")):
                restaurant_id = "a-la-carte"
            elif any(term in message for term in ("snack", "snak")):
                restaurant_id = "snack-restaurant"
            elif is_main:
                restaurant_id = "main-restaurant"
            else:
                return None

            fields = []
            if any(term in message for term in ("rezerv", "reserv", "rezerw", "booking")):
                fields.append("reservation")
            if any(term in message for term in ("ac", "acil", "open")):
                fields.append("open_time")
            if any(term in message for term in ("kapan", "close")):
                fields.append("close_time")
            if not fields and any(term in message for term in ("saat", "hours", "time")):
                fields.extend(("open_time", "close_time"))
            if fields:
                columns = ", ".join(dict.fromkeys(("name", *fields)))
                return (
                    f"SELECT {columns} FROM restaurants "
                    f"WHERE id = '{restaurant_id}' LIMIT 1;"
                )

        return None

    @staticmethod
    def _fold_catalog_text(value: str) -> str:
        normalized = unicodedata.normalize("NFKD", (value or "").casefold())
        return "".join(
            char for char in normalized if not unicodedata.combining(char)
        ).replace("\u0131", "i")

    @classmethod
    def _scoped_catalog_terms(
        cls,
        user_message: str,
        resolved_venue: Optional[Dict[str, str]] = None,
    ) -> tuple[str, ...]:
        """Return requested item/filter terms without venue or meal scope words."""
        terms = cls._catalog_search_terms(user_message)
        if not resolved_venue or not terms:
            return terms
        venue_text = " ".join((
            resolved_venue.get("id", ""), resolved_venue.get("name", "")
        ))
        folded_venue = cls._fold_catalog_text(venue_text)
        venue_words = {
            word for word in re.findall(r"[a-z0-9]+", folded_venue)
            if word not in {"bar", "pub", "restaurant", "restoran", "menu"}
        }
        compact_venue = re.sub(r"[^a-z0-9]+", "", folded_venue)
        return tuple(
            term for term in terms
            if (
                cls._fold_catalog_text(term) not in venue_words
                and re.sub(r"[^a-z0-9]+", "", cls._fold_catalog_text(term))
                not in compact_venue
            )
        )

    @staticmethod
    def _catalog_search_terms(user_message: str) -> tuple[str, ...]:
        """Extract literal catalog terms while removing question boilerplate."""
        normalized = unicodedata.normalize("NFKC", (user_message or "").casefold())
        words = re.findall(r"[^\W_]+(?:&[^\W_]+)*", normalized, flags=re.UNICODE)
        ignored = {
            "acaba", "asagidaki", "bir", "bizde", "bu", "bunlardan", "da", "de",
            "diye", "hangi", "hangisi", "iceren", "icinde", "ile", "mi", "mu",
            "mevcut", "otel", "otelde", "olan", "olarak", "servisi", "servisinde",
            "sizde", "sey", "urun", "urunu", "var", "ve", "veya", "yapilan",
            "kullanilan", "barda", "bar", "pub", "restoran", "restoranda", "oda",
            "spa", "aktivite", "etkinlik", "hizmet", "menu", "menude", "icecek",
            "yemek", "do", "does", "you", "have", "has", "is", "are", "there",
            "a", "an", "the", "with", "using", "used", "in", "on", "at", "of",
            "and", "or", "available", "item", "product", "service", "drink", "food",
            "activity", "treatment", "hotel", "room",
            "ana", "main", "kahvalti", "breakfast", "ogle", "lunch",
            "aksam", "dinner", "yemegi", "yemekleri",
            "ne", "neler", "nedir", "iceriyor", "icerigi", "hakkinda", "bilgi",
            "detay", "what", "does", "contain", "contains", "ingredient",
            "ingredients", "tell", "me", "about",
            "marka", "markalar", "markalari", "cesit", "cesitler", "cesitleri",
            "adet", "tane", "secenek", "secenekler", "seceneklerin",
            "tum", "tamami", "ad", "adi", "adlari", "isim", "isimleri",
            "eksiksiz", "listele", "say", "nerede", "icebilirim", "icilir",
            "bulabilirim", "bulunur", "where", "can", "could", "find", "get",
            "all", "names", "brands", "brand", "kapsamdaki",
        }
        aliases = {
            "viski": "whisk",
            "viskiler": "whisk",
            "viskileri": "whisk",
            "whisky": "whisk",
            "whiskey": "whisk",
            "votka": "vodka",
            "cin": "gin",
            "rom": "rum",
            "alakart": "alacarte",
            "alacart": "alacarte",
        }
        terms = []
        for word in words:
            decomposed = unicodedata.normalize("NFKD", word)
            folded_word = "".join(
                char for char in decomposed if not unicodedata.combining(char)
            ).replace("\u0131", "i")
            for suffix in ("lerden", "lardan", "lerini", "larini", "leri", "lari", "ler", "lar"):
                if folded_word.endswith(suffix) and len(folded_word) - len(suffix) >= 3:
                    folded_word = folded_word[:-len(suffix)]
                    break
            if (
                folded_word in ignored
                or re.fullmatch(
                    r"[a-z0-9]+bar(?:daki|deki|taki|teki|da|de|dan|den)",
                    folded_word,
                )
                or re.fullmatch(
                    r"(?:bar|pub)(?:lar|ler|larda|lerde|lardan|lerden|daki|deki|taki|teki|da|de|dan|den)?",
                    folded_word,
                )
                or re.fullmatch(
                    r"ic(?:er|iyor|elim|sin|sem|sek|ebil|ilir|mek|meye|ece)[a-z]*",
                    folded_word,
                )
                or re.fullmatch(
                    r"(?:marka|cesit|secenek|isim|ad)"
                    r"(?:lar|ler|lari|leri|larini|lerini|in|nin|nın|larin|lerin)?",
                    folded_word,
                )
                or re.fullmatch(r"menu(?:su|si|de|da|sunde|sunda|nun|nin|nuz|nuzde|nuzda)?", folded_word)
                or (len(word) < 2 and "&" not in word)
            ):
                continue
            if folded_word.startswith("viski") or folded_word.startswith("whisk"):
                search_term = "whisk"
            else:
                search_term = aliases.get(folded_word, folded_word)
            if search_term not in terms:
                terms.append(search_term)
        return tuple(terms[:8])

    @staticmethod
    def _catalog_query_mode(user_message: str) -> str:
        """Describe how verified catalog rows should be presented to the guest."""
        normalized = unicodedata.normalize("NFKD", (user_message or "").casefold())
        folded = "".join(
            char for char in normalized if not unicodedata.combining(char)
        ).replace("\u0131", "i")
        folded = re.sub(r"[^a-z0-9]+", " ", folded).strip()
        if re.search(
            r"\b(?:nerede|hangi bar|barlarda|barlerde|where|icebilirim|icilir|bulabilirim)\b",
            folded,
        ):
            return "locations"
        if re.search(
            r"\b(?:hangi|hangileri|neler|listele|say|isimleri|adlari|cesit)\b",
            folded,
        ):
            return "list"
        return "lookup"

    @staticmethod
    def _catalog_source_types(
        user_message: str,
        resolved_venue: Optional[Dict[str, str]] = None,
    ) -> tuple[str, ...]:
        """Restrict catalog searches only when the guest names a clear domain."""
        if resolved_venue:
            if resolved_venue.get("kind") == "bar":
                return ("bar_menu",)
            if resolved_venue.get("kind") == "restaurant":
                return ("restaurant_menu",)

        normalized = unicodedata.normalize("NFKD", (user_message or "").casefold())
        folded = "".join(
            char for char in normalized if not unicodedata.combining(char)
        ).replace("\u0131", "i")
        folded = re.sub(r"[^a-z0-9]+", " ", folded).strip()
        asks_bar = bool(re.search(
            r"\b(?:hangi\s+bar|barlarda|barlerde|which\s+bar|bars?)\b",
            folded,
        ))
        asks_location = bool(re.search(
            r"\b(?:nerede|where|icebilirim|icilir)\b",
            folded,
        ))
        is_beverage = bool(re.search(
            r"\b(?:icebilirim|icilir|drink|viski|whisk(?:y|ey)?|votka|vodka|"
            r"cin|gin|rom|rum|bira|beer|sarap|wine|kokteyl|cocktail)\b",
            folded,
        ))
        if asks_bar or (asks_location and is_beverage):
            return ("bar_menu",)
        return ()

    @staticmethod
    def _catalog_search_sql(
        terms: tuple[str, ...],
        resolved_venue: Optional[Dict[str, str]] = None,
        source_types: tuple[str, ...] = (),
        query_mode: str = "lookup",
    ) -> tuple[str, Dict[str, str]]:
        """Build one fixed cross-domain query; only values are parameterized."""
        clauses = []
        params = {}
        for index, term in enumerate(terms):
            exact_key = f"catalog_term_{index}"
            params[exact_key] = f"%{term}%"
            normalized_term = unicodedata.normalize("NFKD", term.casefold())
            compact_term = "".join(
                char for char in normalized_term
                if not unicodedata.combining(char)
            ).replace("\u0131", "i")
            compact_term = re.sub(r"[^a-z0-9&]+", "", compact_term)
            compact_key = f"catalog_compact_{index}"
            params[compact_key] = f"%{compact_term}%"
            if len(compact_term) >= 7 and compact_term.isalpha():
                prefix_key = f"catalog_prefix_{index}"
                suffix_key = f"catalog_suffix_{index}"
                params[prefix_key] = f"%{compact_term[:4]}%"
                params[suffix_key] = f"%{compact_term[-4:]}%"
                clauses.append(
                    f"(search_text ILIKE :{exact_key} OR "
                    f"compact_search_text ILIKE :{compact_key} OR "
                    f"(compact_search_text ILIKE :{prefix_key} AND "
                    f"compact_search_text ILIKE :{suffix_key}))"
                )
            else:
                clauses.append(
                    f"(search_text ILIKE :{exact_key} OR "
                    f"compact_search_text ILIKE :{compact_key})"
                )
        where_clause = " AND ".join(clauses)
        venue_clause = ""
        if resolved_venue and resolved_venue.get("name"):
            params["catalog_venue"] = resolved_venue["name"]
            venue_clause = "\n  AND LOWER(venue) = LOWER(:catalog_venue)"
        source_clause = ""
        if source_types:
            source_conditions = []
            for index, source_type in enumerate(source_types):
                key = f"catalog_source_{index}"
                params[key] = source_type
                source_conditions.append(f"source_type = :{key}")
            source_clause = "\n  AND (" + " OR ".join(source_conditions) + ")"
        if query_mode == "locations":
            result_query = f"""
SELECT MIN(source_type) AS source_type, venue,
       (ARRAY_AGG(DISTINCT name ORDER BY name))[1:8] AS matched_items,
       COUNT(DISTINCT name) AS match_count
FROM searchable
WHERE {where_clause}{venue_clause}{source_clause}
GROUP BY venue
ORDER BY venue
LIMIT 100;
""".strip()
        else:
            row_limit = 100 if query_mode == "list" else 30
            result_query = f"""
SELECT source_type, venue, name, description, category, price_text
FROM searchable
WHERE {where_clause}{venue_clause}{source_clause}
ORDER BY venue, name
LIMIT {row_limit};
""".strip()
        sql = f"""
WITH catalog AS (
    SELECT 'restaurant_menu' AS source_type, r.name AS venue, mi.name,
           mi.description,
           concat_ws(' ', mi.category,
                     CASE WHEN mi.is_vegetarian THEN 'vegetarian vejetaryen' END) AS category,
           CASE WHEN mi.price = 0 THEN 'Included' ELSE '$' || CAST(mi.price AS text) END AS price_text
    FROM menu_items mi JOIN restaurants r ON r.id = mi.restaurant_id
    UNION ALL
    SELECT 'bar_menu', b.name, bmi.name, bmi.description, bmi.category,
           NULLIF(bmi.price_text, '')
    FROM bar_menu_items bmi JOIN bars b ON b.id = bmi.bar_id
    UNION ALL
    SELECT 'room_service', 'Room Service', rsi.name, rsi.description,
           rsi.category, '$' || CAST(rsi.price AS text)
    FROM room_service_items rsi
    UNION ALL
    SELECT 'spa', 'Spa', ss.name, ss.description, ss.tags, ss.price
    FROM spa_services ss
    UNION ALL
    SELECT 'wellness', 'Wellness', ws.name, ws.description, 'wellness',
           CASE WHEN ws.is_paid THEN 'Paid' ELSE 'Included' END
    FROM wellness_services ws
    UNION ALL
    SELECT 'kids_service', 'Kids Services', ks.title, ks.description,
           'kids', NULL
    FROM kids_services ks
    UNION ALL
    SELECT 'kids_service_detail', ks.title,
           ks.title || ' - ' || ksi.trigger, ksi.content, 'kids', NULL
    FROM kids_service_items ksi JOIN kids_services ks ON ks.id = ksi.service_id
    UNION ALL
    SELECT 'kids_activity', ka.service_id, ka.event,
           ka.day || ' ' || ka.time, 'kids activity', NULL
    FROM kids_activities ka
    UNION ALL
    SELECT 'nearby', ngi.section, ngi.name, ngi.note, ngi.section, NULL
    FROM nearby_guide_items ngi
    UNION ALL
    SELECT 'event', e.location, e.title, e.description, e.category, NULL
    FROM events e
    UNION ALL
    SELECT 'hotel_info', 'Hotel', 'Wi-Fi',
           concat_ws(' ', 'Wi-Fi', hi.wifi_name, hi.about_text),
           'hotel information', NULL
    FROM hotel_info hi
    UNION ALL
    SELECT 'beach_pool', 'Beach & Pools', 'Beach and pools',
           concat_ws(' ', 'beach main pool indoor pool kids pool',
                     bpi.beach_description, bpi.beach_notes,
                     bpi.main_pool_description, bpi.indoor_pool_description,
                     bpi.kids_pool_description, bpi.general_notes),
           'facility', NULL
    FROM beach_pools_info bpi
    UNION ALL
    SELECT 'restaurant', r.name, r.name, r.description, r.cuisine, NULL
    FROM restaurants r
    UNION ALL
    SELECT 'bar', b.name, b.name, b.description, 'bar', NULL
    FROM bars b
), searchable AS (
    SELECT source_type, venue, name, description, category, price_text,
           concat_ws(' ', venue, name, description, category) AS search_text,
           regexp_replace(
               translate(
                   lower(concat_ws(' ', venue, name, description, category)),
                   'çğıöşüñ', 'cgiosun'
               ),
               '[^a-z0-9]+', '', 'g'
           ) AS compact_search_text
    FROM catalog
)
{result_query}
""".strip()
        return sql, params


    # -----------------------------------------------------------------------
    # Schema discovery (cached)
    # -----------------------------------------------------------------------
    async def _get_static_schema_string(self) -> str:
        """
        Returns a compact human-readable DB schema string for the LLM prompt.
        Result is cached for the lifetime of the process.
        """
        global _SCHEMA_CACHE
        if _SCHEMA_CACHE:
            return _SCHEMA_CACHE

        logger.info("Loading DB schema for NL-to-SQL cache...")

        def inspect_guest_schema(sync_connection):
            inspector = inspect(sync_connection)
            discovered = []
            for table_name in sorted(inspector.get_table_names()):
                if table_name not in ALLOWED_TABLES:
                    continue
                for column in inspector.get_columns(table_name):
                    discovered.append((
                        table_name,
                        column["name"],
                        str(column["type"]).lower(),
                    ))
            return discovered

        async with engine.connect() as connection:
            rows = await connection.run_sync(inspect_guest_schema)
        # Build compact schema: only allowed tables
        schema_lines = []
        current_table = None
        current_cols = []

        for table, col, dtype in rows:
            if table not in ALLOWED_TABLES:
                continue
            # Deduplicate (some tables appear twice due to reflection quirks)
            if table != current_table:
                if current_table and current_cols:
                    # Deduplicate columns
                    seen = set()
                    unique_cols = []
                    for c in current_cols:
                        if c not in seen:
                            seen.add(c)
                            unique_cols.append(c)
                    schema_lines.append(f"{current_table}({', '.join(unique_cols)})")
                current_table = table
                current_cols = []
            # Simplify type names
            simple_type = (
                dtype.replace("character varying", "text")
                     .replace("timestamp without time zone", "timestamp")
                     .replace("time without time zone", "time")
                     .replace("double precision", "float")
                     .replace("boolean", "bool")
            )
            current_cols.append(f"{col}:{simple_type}")

        # Flush last table
        if current_table and current_cols:
            seen = set()
            unique_cols = []
            for c in current_cols:
                if c not in seen:
                    seen.add(c)
                    unique_cols.append(c)
            schema_lines.append(f"{current_table}({', '.join(unique_cols)})")

        _SCHEMA_CACHE = "\n".join(schema_lines) or "NO GUEST-FACING TABLES ARE AVAILABLE"
        logger.info(f"Schema loaded: {len(schema_lines)} tables cached.")
        return _SCHEMA_CACHE
    async def _get_schema_string(self, force_refresh: bool = False) -> str:
        """Return a briefly cached schema of the allowlisted guest tables.

        Only GUEST_TABLES are exposed; a new table must be added there first.
        The TTL keeps normal turns memory-only while allowing column changes
        to appear without a deployment.
        """
        global _SCHEMA_CACHE, _SCHEMA_TABLES, _SCHEMA_COLUMNS
        global _SCHEMA_NEIGHBORS, _SCHEMA_LAST_REFRESH, _SCHEMA_REFRESH_TASK
        global _RESTRICTED_NAMES

        cache_age = time.monotonic() - _SCHEMA_LAST_REFRESH
        if (
            not force_refresh
            and _SCHEMA_CACHE
            and cache_age < settings.DB_SCHEMA_CACHE_TTL_SECONDS
        ):
            return _SCHEMA_CACHE

        if not force_refresh and _SCHEMA_CACHE:
            # Serve the known schema immediately and refresh in the background.
            # A user request never waits merely because the TTL expired.
            if _SCHEMA_REFRESH_TASK is None or _SCHEMA_REFRESH_TASK.done():
                _SCHEMA_REFRESH_TASK = asyncio.create_task(
                    self._get_schema_string(force_refresh=True)
                )
            return _SCHEMA_CACHE
        async with _SCHEMA_LOCK:
            cache_age = time.monotonic() - _SCHEMA_LAST_REFRESH
            if (
                not force_refresh
                and _SCHEMA_CACHE
                and cache_age < settings.DB_SCHEMA_CACHE_TTL_SECONDS
            ):
                return _SCHEMA_CACHE

            logger.info("Refreshing live database schema...")

            def inspect_live_schema(sync_connection):
                inspector = inspect(sync_connection)
                tables, restricted = _partition_tables(
                    inspector.get_table_names() + inspector.get_view_names()
                )
                columns = []
                foreign_keys = []
                for table in tables:
                    for column in inspector.get_columns(table):
                        columns.append((
                            table,
                            column["name"],
                            str(column["type"]).lower(),
                        ))
                    for foreign_key in inspector.get_foreign_keys(table):
                        target = foreign_key.get("referred_table")
                        if target and target in tables:
                            foreign_keys.append((table, target))
                return tables, columns, foreign_keys, restricted

            async with engine.connect() as connection:
                if connection.dialect.name == "postgresql":
                    # Names from every schema, so that no other schema's tables
                    # can be smuggled into a query.
                    table_result = await connection.execute(text("""
                        SELECT table_schema, table_name,
                               current_schema() AS active_schema
                        FROM information_schema.tables
                        WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
                    """))
                    live = list(table_result)
                    tables, restricted = _partition_tables(
                        row.table_name for row in live
                        if row.table_schema == row.active_schema
                    )
                    restricted |= {
                        name.lower()
                        for row in live
                        if row.table_schema != row.active_schema
                        for name in (row.table_schema, row.table_name)
                        if name not in ALLOWED_TABLES
                    }
                    column_result = await connection.execute(text("""
                        SELECT table_name, column_name, data_type
                        FROM information_schema.columns
                        WHERE table_schema = current_schema()
                        ORDER BY table_name, ordinal_position
                    """))
                    rows = [
                        (row.table_name, row.column_name, row.data_type)
                        for row in column_result
                        if row.table_name in tables
                    ]
                    foreign_key_result = await connection.execute(text("""
                        SELECT tc.table_name AS source_table,
                               ccu.table_name AS target_table
                        FROM information_schema.table_constraints tc
                        JOIN information_schema.constraint_column_usage ccu
                          ON ccu.constraint_name = tc.constraint_name
                         AND ccu.constraint_schema = tc.constraint_schema
                        WHERE tc.constraint_type = 'FOREIGN KEY'
                          AND tc.table_schema = current_schema()
                    """))
                    foreign_keys = [
                        (row.source_table, row.target_table)
                        for row in foreign_key_result
                        if row.source_table in tables and row.target_table in tables
                    ]
                else:
                    tables, rows, foreign_keys, restricted = (
                        await connection.run_sync(inspect_live_schema)
                    )

            formatted: Dict[str, List[str]] = {table: [] for table in tables}
            columns_by_table: Dict[str, set[str]] = {table: set() for table in tables}
            for table, column, dtype in rows:
                simple_type = (
                    dtype.replace("character varying", "text")
                         .replace("timestamp without time zone", "timestamp")
                         .replace("time without time zone", "time")
                         .replace("double precision", "float")
                         .replace("boolean", "bool")
                )
                formatted[table].append(f"{column}:{simple_type}")
                columns_by_table[table].add(column)

            neighbors: Dict[str, set[str]] = {table: set() for table in tables}
            for source, target in foreign_keys:
                neighbors[source].add(target)
                neighbors[target].add(source)

            _SCHEMA_CACHE = "\n".join(
                f"{table}({', '.join(formatted[table])})" for table in tables
            ) or "NO BUSINESS TABLES ARE AVAILABLE"
            _SCHEMA_TABLES = frozenset(tables)
            _RESTRICTED_NAMES = frozenset(restricted)
            _SCHEMA_COLUMNS = {
                table: frozenset(columns)
                for table, columns in columns_by_table.items()
            }
            _SCHEMA_NEIGHBORS = {
                table: frozenset(related)
                for table, related in neighbors.items()
            }
            _SCHEMA_LAST_REFRESH = time.monotonic()
            logger.info(
                "Live schema cached: {} guest tables ({} other names excluded).",
                len(_SCHEMA_TABLES),
                len(_RESTRICTED_NAMES),
            )
            return _SCHEMA_CACHE

    @staticmethod
    def _search_tokens(value: str) -> set[str]:
        normalized = unicodedata.normalize("NFKD", (value or "").casefold())
        plain = "".join(ch for ch in normalized if not unicodedata.combining(ch))
        return {token for token in re.findall(r"[a-z0-9]+", plain) if len(token) >= 3}


    def _get_needed_tables(self, user_message: str, intent: Optional[str] = None) -> set[str]:
        """
        Determine which tables are needed for the query based on intent and keywords.
        """
        # The catalog is the stable, schema-aware primary route.
        intent_tables = INTENT_TABLES
        needed = set()
        if intent and intent in intent_tables:
            needed.update(intent_tables[intent])
            
        # Keyword-based table matching for extra robustness
        msg_lower = user_message.lower()
        
        # NOTE: Only GENERIC category words here — never specific dish/brand/guest
        # names. Specific item lookups are covered by the intent→table map above,
        # and if nothing matches we fall back to the full schema below.
        food_words = [
            "restaurant", "restoran", "menu", "menü", "yemek", "food", "eat",
            "açık büfe", "a-la-carte", "alacarte", "a la carte", "snack",
            "kahvaltı", "breakfast", "öğle", "lunch", "akşam yemeği", "dinner",
            "içecek", "drink", "tatlı", "dessert", "çorba", "soup", "salata", "salad",
            "meze", "başlangıç", "appetizer", "vejetaryen", "vegetarian", "fiyat", "price",
        ]
        reservation_words = [
            "reservation", "rezervasyon", "surname", "soyad",
            "giriş", "çıkış", "check-in", "check_in", "check-out", "check_out", "stay",
        ]
        kids_words = [
            "kids", "çocuk", "club", "kulüp", "aquapark", "play", "oyun",
            "spray", "gaming", "game",
        ]
        bar_words = [
            "bar", "pub", "kokteyl", "cocktail", "mocktail", "bira", "beer",
            "şarap", "wine", "viski", "whisk", "votka", "vodka", "alkol", "alcohol",
            "milkshake", "frozen", "limonata", "lemonade", "kahve", "coffee",
            "çay", "tea", "dondurma", "ice cream", "içki", "içecek", "drink",
        ]
        nearby_words = [
            "eczane", "pharmacy", "market", "taksi", "taxi", "atm", "otobüs",
            "bus", "hastane", "hospital", "sağlık", "health center", "yakın",
            "nearby", "gezilecek", "attraction", "marina", "phaselis",
        ]
        room_service_words = [
            "laundry", "çamaşır", "iron", "ütü", "shoe", "ayakkabı", "crib",
            "bebek yatağı", "pillow", "yastık", "towel", "havlu", "order", "sipariş",
            "oda servisi", "room service", "kahve", "coffee", "tea", "çay",
        ]

        keyword_maps = [
            # Spa services
            (["spa", "massage", "masaj", "sauna", "hamam", "bath", "buhar", "aromatherapy", "aroma", "tuz odası", "salt room"], "spa_services"),
            # Wellness services
            (["fitness", "gym", "spor", "yoga", "volleyball", "voleybol", "gymnastics", "spinning", "trampoline", "trambolin", "water polo", "su topu", "dart", "kangoo", "aktivite", "etkinlik"], "wellness_services"),
            # Reservations
            (reservation_words, "reservations"),
            # Restaurants & Menus — food questions may hit both restaurant menus and room service
            (food_words, "restaurants"),
            (food_words, "menu_items"),
            (food_words, "menu_categories"),
            (food_words, "room_service_items"),
            # Bars & bar menus
            (bar_words, "bars"),
            (bar_words, "bar_menu_items"),
            (bar_words, "bar_menu_categories"),
            # Nearby guide (pharmacy, market, taxi, attractions...)
            (nearby_words, "nearby_guide_items"),
            # Kids activities
            (kids_words, "kids_activities"),
            (kids_words, "kids_services"),
            (kids_words, "kids_service_items"),
            # Events
            (["event", "etkinlik", "show", "canlı", "music", "müzik", "konser"], "events"),
            # Room service & in-room requests
            (room_service_words, "room_service_items"),
            # Hotel Info
            (["wifi", "şifre", "password", "phone", "telefon", "mail", "email", "cancellation", "iptal", "check-in", "check_in", "check-out", "check_out", "geç çıkış", "late check-out"], "hotel_info"),
            # Beach & Pool
            (["pool", "havuz", "beach", "plaj", "towel", "havlu", "water sports", "su sporları", "aquapark"], "beach_pools_info"),
        ]
        
        for keywords, table in keyword_maps:
            if any(k in msg_lower for k in keywords):
                needed.add(table)

        # If needed is still empty (e.g. no intent and no keywords matched), default to all allowed tables
        if not needed:
            needed = set(ALLOWED_TABLES)
            
        return needed
    def _select_relevant_tables(
        self, user_message: str, intent: Optional[str] = None
    ) -> set[str]:
        """Select useful live tables locally, without another model call."""
        accessible = set(_SCHEMA_TABLES or ALLOWED_TABLES) - set(BLOCKED_TABLES)
        if intent == "catalog_query":
            selected = set(CATALOG_TABLES) & accessible
            logger.info(
                "Catalog query selected {}/{} content tables: {}",
                len(selected), len(accessible), sorted(selected),
            )
            return selected

        known_candidates = self._get_needed_tables(user_message, intent) & accessible
        query_tokens = self._search_tokens(user_message)
        scored = []

        for table in accessible:
            schema_tokens = self._search_tokens(
                table + " " + " ".join(_SCHEMA_COLUMNS.get(table, ()))
            )
            overlap = query_tokens & schema_tokens
            if not overlap:
                continue
            table_tokens = self._search_tokens(table)
            score = (3 * len(overlap & table_tokens)) + len(overlap)
            scored.append((score, table))

        scored.sort(key=lambda item: (-item[0], item[1]))
        dynamic_candidates = [table for _, table in scored]
        newly_discovered = sorted(accessible - set(GUEST_TABLES))

        # Prefer live lexical matches, preserve the fast intent map, then add
        # direct FK neighbors so joins remain possible.
        ordered = []
        for table in dynamic_candidates:
            if table not in ordered:
                ordered.append(table)
        for table in newly_discovered:
            if table not in ordered:
                ordered.append(table)
        for table in INTENT_TABLES.get(intent, ()) if intent else ():
            if table in known_candidates and table not in ordered:
                ordered.append(table)
        for table in sorted(known_candidates):
            if table not in ordered:
                ordered.append(table)

        if not ordered:
            ordered.extend(sorted(accessible))

        related = []
        for table in ordered:
            for neighbor in sorted(_SCHEMA_NEIGHBORS.get(table, ())):
                if neighbor in accessible and neighbor not in ordered and neighbor not in related:
                    related.append(neighbor)
        ordered.extend(related)

        selected = set(ordered[:settings.DB_SCHEMA_MAX_TABLES_PER_QUERY])
        logger.info(
            "Schema selector chose {}/{} tables: {}",
            len(selected),
            len(accessible),
            sorted(selected),
        )
        return selected

    async def _get_filtered_schema_string(self, needed_tables: set[str]) -> str:
        """
        Returns a compact human-readable DB schema string containing only the tables in needed_tables.
        """
        full_schema = await self._get_schema_string()
        if not needed_tables:
            return full_schema
            
        schema_lines = full_schema.split("\n")
        filtered_lines = [
            line for line in schema_lines
            if line.split("(")[0].strip() in needed_tables
        ]
        
        if not filtered_lines:
            return "NO GUEST-FACING TABLE IS AVAILABLE FOR THIS DOMAIN"
            
        return "\n".join(filtered_lines)

    def _create_system_prompt(self, schema_str: str, needed_tables: set[str], today: str, day_name: str) -> str:
        """
        Dynamically construct system prompt containing only rules relevant to the needed tables.
        """
        base_prompt = f"""Sen bir otel veritabanı için PostgreSQL sorgusu yazan uzmansın.

VERİTABANI ŞEMASI (yalnızca bu tablolar mevcuttur):
{schema_str}

KURALLAR:
1. YALNIZCA SELECT komutu yaz. INSERT, UPDATE, DELETE, DROP, ALTER yasak.
2. Yalnızca şemada listelenen tablo ve kolonları kullan.
3. Her zaman LIMIT 100 ekle (veri taşmasını önler).
4. Bugünün tarihi: {today} (gün adı: {day_name})
5. Tarih karşılaştırmalarında events.date gibi TEXT kolonlar için string karşılaştırması kullan.
6. JOIN kullanabilirsin (örn: menu_items JOIN restaurants ON menu_items.restaurant_id = restaurants.id).
7. Yanıtında YALNIZCA SQL yaz, başka açıklama ekleme.
8. SQL'i ```sql blok içine alma, düz metin olarak yaz.
9. BÜYÜK/KÜÇÜK HARF DUYARLILIĞI (CASE-SENSITIVITY) KURALI: PostgreSQL metin karşılaştırmalarında case-sensitive'dir. Metin filtreleme yaparken (LIKE, =, vb. yerine) HER ZAMAN ILIKE veya LOWER() fonksiyonunu kullan. Örneğin: `WHERE name ILIKE '%filet mignon%'` veya `WHERE LOWER(surname) = LOWER('chen')`.
10. POSTGRESQL UNION LİMİT SÖZDİZİMİ (SYNTAX) KURALI: Eğer sorgunda `UNION` veya `UNION ALL` kullanıyorsan, alt sorguların (subqueries) içine `LIMIT 100` ekleme. `LIMIT 100` ifadesini sadece tüm birleştirilmiş sorgunun en sonuna koy. Aksi takdirde PostgreSQL sözdizimi hatası verir. Örneğin: `SELECT ... UNION ALL SELECT ... LIMIT 100;` (Doğru).
11. BİRDEN FAZLA SORGULAMA YASAKTIR: Tek seferde sadece TEK BİR SELECT sorgusu üret. Noktalı virgülle ayrılmış veya peş peşe yazılmış birden fazla SELECT sorgusu yazma.
12. BOŞLUK VE TİRE (HYPHEN) ARAMA KURALI: Veritabanındaki ürün adlarında tire veya farklı boşluklar bulunabilir (örn: "Pan-Seared Scallops", "Margherita Pizza"). Metin aramalarında kelimelerin yerini veya aradaki tireyi kaçırmamak için kelimelerin yerini ayırıp `AND` ile bağla. Örneğin "pan seared scallops" araması için: `WHERE name ILIKE '%pan%' AND name ILIKE '%seared%' AND name ILIKE '%scallop%'`. "pizza margherita" araması için: `WHERE name ILIKE '%pizza%' AND name ILIKE '%margherita%'`.
13. TARİH BİÇİMLENDİRME KURALI: Rezervasyon sorgularında giriş ve çıkış tarihlerini olduğu gibi (`YYYY-MM-DD` formatında) seç.

14. TAM MENÜ / GENİŞ LİSTE KURALI: Misafir bir restoranın veya barın TÜM menüsünü ya da "neler var?" gibi geniş bir listeyi sorarsa, yüzlerce satır çekme. Bunun yerine kategori bazlı ÖZET sorgusu yaz: `SELECT category, COUNT(*) AS item_count, (ARRAY_AGG(name))[1:4] AS examples FROM menu_items WHERE restaurant_id = '...' GROUP BY category ORDER BY category LIMIT 100;`. Spesifik bir yemek/kategori sorulursa normal detay sorgusu yaz.
15. FİYAT=0 KURALI: menu_items tablosunda price=0 olan ürünler konaklama ücretine DAHİLDİR (all-inclusive); 0 değeri "bedava/0 dolar" değil "dahil" anlamına gelir.
16. Never use SELECT *; select only the columns required to answer the guest.
17. Read reservations only when BOTH reservation_code and surname filters are present. NEVER select email, phone or notes.
18. For recommendation_query, strictly use the guest's party, child ages, time and interests as filters. Do not add irrelevant results just to fill the answer.
19. Never access operational data belonging to other guests, support tickets, feedback or orders.
20. The live schema above is authoritative. Venue/table examples below are non-exhaustive; never exclude a new record merely because it is not listed in an example.
21. DISCOVERY/RECOMMENDATION: A missing venue or item name is an OUTPUT, not required input. Search all relevant records and return verified options. Apply only preferences the guest actually supplied; do not require party/time/interests.
22. COCKTAIL RECOMMENDATIONS: Query bar_menu_items and JOIN bars on bar_id. Return cocktail name, description/category, price_text and bar name. Never query only bars and never recommend a cocktail that was not returned by bar_menu_items.
23. FOOD VENUE DISCOVERY: Search menu_items and room_service_items as relevant, JOIN restaurants for venue facts, and return all concise matching venue options so the guest can choose.
24. GENERIC CATALOG LOOKUP: Search every plausible name/title AND description/content/note field in the supplied catalog tables. The unfamiliar phrase may be a product name, brand, ingredient, service feature or activity description. Use UNION ALL when more than one table is plausible; return source/venue, name, description/category and price when available.

🇹🇷 DİL VE EŞLEME KURALLARI:
Veritabanı kayıtları KARIŞIK dildedir: a-la-carte, snack, oda servisi ve bar menüleri çoğunlukla İNGİLİZCE; ana restoran (açık büfe) menü kayıtları çoğunlukla TÜRKÇE BÜYÜK HARF ("DANA BLANKET", "YAYLA ÇORBASI" gibi). Spesifik ürün ararken HEM Türkçe HEM İngilizce karşılığını OR ile ara (örn. çorba: `name ILIKE '%çorba%' OR name ILIKE '%soup%' OR category ILIKE '%corba%'`). Diğer eşlemeler:
  - "meyve tabağı" -> name ILIKE '%fruit%'
  - "çikolata / çikolatalı" -> name ILIKE '%chocolate%' veya description ILIKE '%chocolate%'
  - "portakal suyu" -> name ILIKE '%orange%'
  - "türk kahvesi" -> name ILIKE '%turkish coffee%' veya name ILIKE '%coffee%'
  - "vejetaryen" -> is_vegetarian = true
  - "başlangıç / meze" -> category IN ('appetizers','mezeler-ve-salatalar') (veya room_service_items için 'food')
  - "çorba" -> category IN ('soups-salads','corbalar') veya name ILIKE '%çorba%' veya name ILIKE '%soup%'
  - "çamaşır" / "çamaşır yıkama" -> name ILIKE '%laundry%'
  - "ütü" -> name ILIKE '%iron%'
  - "ayakkabı boyama" -> name ILIKE '%shoe%' veya name ILIKE '%shine%'
  - "bebek yatağı" -> name ILIKE '%baby%' veya name ILIKE '%crib%'
  - "ekstra yastık" -> name ILIKE '%pillow%'
  - "havlu" -> name ILIKE '%towel%'
  - "soft drink / alkolsüz içecek" -> name ILIKE '%soft%' veya description ILIKE '%coca-cola%' veya name = 'Soft Drinks'
  - "smoothie" -> name ILIKE '%smoothie%'
  - "sandviç" -> name ILIKE '%sandwich%'
  - "makarna / spagetti" -> name ILIKE '%pasta%' veya name ILIKE '%spaghetti%'
  - "pizza" -> name ILIKE '%pizza%'
  - "köfte / burger" -> name ILIKE '%burger%'
  - "tatlı / çikolatalı lava kek" -> category = 'desserts' veya name ILIKE '%cake%' veya name ILIKE '%fondant%' veya name ILIKE '%tiramisu%'
  - GENEL KURAL: Spesifik bir ürün adı aramasının boş dönme ihtimali yüksekse, aramayı daraltmak yerine ilgili kategorinin tamamını getir (örn. başlangıçlar için `category = 'appetizers'`)."""

        # Map tables to their specific instructions
        sections = {
            "reservations": """• SECURE RESERVATION LOOKUP (reservations):
  - Query only when BOTH reservation_code and surname are supplied. Filter both exactly/case-insensitively.
  - Guest-safe output columns: reservation_code, guest_name, room_number, room_type, board_type, status, check_in, check_out, adults, children, floor, view, bed_type.
  - NEVER select email, phone or notes. Never search by room number alone and never expose another guest's record.
  - Example: `SELECT reservation_code, guest_name, room_number, room_type, board_type, status, check_in, check_out FROM reservations WHERE reservation_code = 'ABC123' AND LOWER(surname) = LOWER('smith') LIMIT 10;`.""",
            "restaurants": """• RESTORANLAR (restaurants) VE MENÜLER (menu_items):
  - `menu_items` tablosundaki geçerli `restaurant_id` değerleri:
    * Ana Restoran öğünleri: 'main-restaurant-breakfast' (kahvaltı), 'main-restaurant-lunch' (öğle), 'main-restaurant-dinner' (akşam yemeği). DİKKAT: üst kayıt `'main-restaurant'` altında doğrudan `menu_items` satırı YOKTUR; ana restoran ürünleri yalnızca `'main-restaurant-%'` alt id'lerindedir.
    * 'snack-restaurant' (Snack Restaurant / havuz kenarı)
    * A-La-Carte restoranlar: 'a-la-carte-fish-a-la-carte' (Balık A-La-Carte), 'a-la-carte-steak-a-la-carte' (Steak A-La-Carte). DİKKAT: üst kayıt `'a-la-carte'` altında doğrudan `menu_items` satırı YOKTUR; ürünler `'a-la-carte-%'` alt id'lerindedir.
  - Misafir öğün belirtirse ilgili id'yi kullan: "kahvaltıda ne var" -> restaurant_id = 'main-restaurant-breakfast'; "öğle yemeğinde" -> 'main-restaurant-lunch'; "akşam yemeğinde" -> 'main-restaurant-dinner'.
  - Misafir öğün belirtmeden "ana restoran" menüsünü sorarsa: genel menü özeti için temporal bağlamdaki aktif/yaklaşan öğünün id'sini ('main-restaurant-breakfast', 'main-restaurant-lunch' veya 'main-restaurant-dinner'), ana restoranda belirli bir ürün/kategori aramak için ise `restaurant_id LIKE 'main-restaurant-%'` (restaurants tablosuyla JOIN edip `r.name` göstererek) kullan. `menu_items` sorgularında ASLA tek başına `restaurant_id = 'main-restaurant'` veya `restaurant_id = 'a-la-carte'` yazma.
  - "Ana restoranda ne tür yemekler var?" gibi geniş sorularda KURAL 14'teki kategori özet sorgusunu kullan (restoran kapalı olsa bile menü içeriği sorgulanabilir ve cevaplanmalıdır).
  - Restoran saat/rezervasyon bilgisi için `restaurants` tablosundaki `open_time, close_time, reservation, cuisine, description` kolonlarını seç (saat ve rezervasyon için `'main-restaurant'` ve `'a-la-carte'` üst kayıtları `restaurants` tablosunda mevcuttur).""",

            "menu_items": """• RESTORAN + MENU birleştirme ve yemek/içecek aramaları:
  - menu_items.restaurant_id = restaurants.id ile JOIN yapabilirsin.
  - menu_items kolonları: name, description, price, is_vegetarian, category, restaurant_id, allergens.
  - Kategoriler karışıktır: İngilizce ('appetizers','main-courses','soups-salads','sides','desserts','kids-menu','pizza','night-snack' vb.) ve Türkçe slug'lar ('corbalar','kebaplar','mezeler-ve-salatalar','peynirler','bufe' vb.). Emin değilsen category yerine `name`/`description` üzerinde ILIKE ara.
  - Yiyecek ve içecek fiyatı/bilgisi sorulduğunda, arama kelimesini hem `menu_items` hem de `room_service_items` tablolarında arayıp tüm eşleşmeleri getirmeye çalış (çünkü bir ürün oda servisinde veya restoranda ya da her ikisinde birden farklı fiyatlarla bulunabilir). Kesinlikle tek bir tabloyla yetinme! (Örn: "caesar salatası" hem menu_items hem de room_service_items tablosunda yer alır).
  - ⚠️ YEMEK VE MENÜ SORULARINDA: Yiyecek veya içecek sorulduğunda (içeriği, tarifi vb. sorulsa dahi) HER ZAMAN `name, description, price, category, allergens` kolonlarının tamamını seçerek sorgulayın. Böylece misafire fiyat bilgisi de sunulabilir.""",

            "bars": """• BARLAR (bars) VE BAR MENÜLERİ (bar_menu_items):
  - bars kolonları: id, name, description, open_time, close_time, highlights. Geçerli bar id'leri: 'beach-bar' (Beach Bar), 'd-bar' (D Bar), 'flamingo-bar' (Flamingo Bar | Kids Corner), 'marin-bar' (Marin Bar), 'irish-pub' (Irish Pub, gece geç saate kadar), 'whippet-inn' (The Whippet Inn), 'coffee-house' (Coffee House).
  - bar_menu_items kolonları: bar_id, name, description, category, price_text. Fiyat `price_text` kolonundadır ve METİN'dir (örn: '8€'); boş/null ise ürün konseptte dahildir.
  - bar_menu_items.category değerleri: 'paid-menu' (ücretli), 'included-drinks' (dahil), 'cocktails', 'mocktails', 'haribo-mocktails', 'ice-cream', 'lemonade', 'milkshake', 'frozen', 'soft-drinks', 'traditional', 'herbal-teas', 'black-coffee', 'speciality-coffee', 'iced-coffee'.
  - Bir barın tüm menüsü sorulursa KURAL 14'teki gibi kategori özeti çek: `SELECT category, COUNT(*) AS item_count, (ARRAY_AGG(name))[1:4] AS examples FROM bar_menu_items WHERE bar_id = '...' GROUP BY category LIMIT 100;`
  - "Kahve" soruları için 'coffee-house' barını ve 'black-coffee'/'speciality-coffee'/'iced-coffee' kategorilerini dikkate al.""",

            "nearby_guide_items": """• YAKIN ÇEVRE REHBERİ (nearby_guide_items):
  - Eczane, market, otobüs durağı, taksi, ATM, sağlık merkezi ve turistik yerler (Moonlight Park, Kemer Marina, Phaselis) bu tablodadır.
  - Kolonlar: name, distance (örn '280 m'), eta (örn '4 min walk'), note, phone, section ('Nearby Essentials' | 'Tourist Attractions').
  - Örnek: "en yakın eczane" -> `SELECT name, distance, eta, note, phone FROM nearby_guide_items WHERE name ILIKE '%pharmacy%' LIMIT 100;`""",

            "room_service_items": """• ODAYA İSTENEN EKSTRA HİZMETLER VE TALEPLER (room_service_items):
  - Bebek yatağı (baby crib), ekstra havlu (extra towels), ekstra yastık (extra pillows), çamaşır yıkama (laundry), ütü (ironing), ayakkabı boyama (shoe shine), uyandırma servisi (wake-up call) gibi hizmetler `room_service_items` tablosundadır (category = 'other-services').
  - Örneğin: "bebek yatağı ücretli mi" sorusu için: `SELECT name, price FROM room_service_items WHERE name ILIKE '%baby%' OR name ILIKE '%crib%' LIMIT 100;`
 
• ODA SERVİSİ yemek/içecek:
  - room_service_items tablosu: name, description, price, category
  - ⚠️ ODA SERVİSİ YEMEK SORULARINDA: Oda servisi yiyecek veya içecekleri sorulduğunda HER ZAMAN `name, description, price, category` kolonlarının tamamını seçerek sorgulayın.
  - ÖNEMLİ: room_service_items.category kolonu şu değerleri alabilir: 'food', 'beverages', 'other-services', 'cocktails', 'salads', 'coffee', 'desserts', 'alcohols'.""",

            "kids_activities": """• ÇOCUK KULÜBÜ / KİDS CLUB vs. ÇOCUK HAVUZU:
  - "Çocuk havuzu" (kids pool) saatleri için: beach_pools_info tablosundaki `kids_pool_open_time` ve `kids_pool_close_time` kolonlarını sorgula.
  - Günlük çocuk aktivite programı `kids_activities` tablosundadır: day ('Monday'...'Sunday' İngilizce gün adı), time ('10:30' metin), event, service_id. Örn. "bugün çocuklar için ne var": `SELECT time, event FROM kids_activities WHERE day = 'Saturday' ORDER BY time LIMIT 100;` (bugünün gün adını temporal bağlamdan al).
  - "Çocuk aquaparkı", "kids club", "gaming room", "spray action" saatleri/yaş sınırları için `kids_services` ve `kids_service_items` tablolarını kullan:
    * Kids Club: ks.id = 'kids-club' (Yaş grubu için trigger = 'Age Groups', saatler için trigger = 'Operating Hours & Location')
    * Gaming Room: ks.id = 'gaming-room'
    * Kids Aquapark: ks.id = 'kids-aquapark'
    * Spray Action: ks.id = 'spray-action'
    Örnek JOIN: SELECT ks.title, ksi.trigger, ksi.content FROM kids_services ks JOIN kids_service_items ksi ON ksi.service_id = ks.id WHERE ks.title ILIKE '%aquapark%';""",

            "spa_services": """• SAUNA / BUHAR ODASI / TÜRK HAMAMI / TUZ ODASI (spa_services):
  - spa_services tablosunu kullan. spa_services kolonları: name, description, open_time, close_time, requires_reservation, is_free, price, tags.
  - ⚠️ KRİTİK KOLON BİLGİSİ: `spa_services` tablosunda `is_paid` kolonu yoktur, `is_free` (boolean) ve `price` (TEXT tipte, örnek: 'Starting from $60') kolonları vardır! Ücretsiz spa hizmetleri için `is_free = true`, ücretliler için `is_free = false` ve `price` kolonlarını sorgula. Kesinlikle `is_paid` kolonu arama!
  - ⚠️ MASAJ FİYATI SORULARINDA: Masaj fiyatı sorulduğunda her zaman `name, price, requires_reservation, open_time, close_time` kolonlarını seç. Örnek: `SELECT name, price, requires_reservation, open_time, close_time FROM spa_services WHERE name ILIKE '%massage%' LIMIT 100;`. Sadece `tags` seçip bırakma!
  - Misafir "buhar odası" sorduğunda, `Sauna & Steam Room` kaydını bulmak için `name ILIKE '%sauna%'` veya `description ILIKE '%steam%'` araması yap.
  - Misafir "masaj türleri / çeşitleri" sorduğunda, `name ILIKE '%massage%'` veya `name ILIKE '%masaj%'` olan kaydın `tags` kolonunu sorgula (burada 'Classic Massage, Aroma Therapy...' yazar).
  - Misafir "tuz odası" (salt room) sorduğunda, `Salt Room Therapy` kaydını bulmak için `name ILIKE '%salt%'` veya `name ILIKE '%tuz%'` araması yap ve `name, price, requires_reservation, open_time, close_time` kolonlarının tamamını seç.""",

            "wellness_services": """• WELLNESS AKTİVİTELERİ (wellness_services):
  - Wellness aktiviteleri (Fitness, Yoga, Morning Gymnastics, Pool Gymnastics, Aqua Spinning, Aqua Trampoline, Beach Volleyball, Kangoo Jump, Water Polo, Dart Games) ve saatleri/ücretleri için KESİNLİKLE `wellness_services` tablosunu sorgula.
  - ⚠️ KRİTİK KOLON BİLGİSİ: `wellness_services` tablosunda `price` veya `is_free` kolonları YOKTUR. Ücret/ödeme bilgisi için YALNIZCA `is_paid` (boolean) kolonunu sorgula. Fiyatı doğrudan DB'den çekmeye çalışma.
  - ⚠️ WELLNESS SAAT/ÜCRET/REZERVASYON SORULARINDA: Wellness aktivitelerinde saat, ücret veya rezervasyon sorulduğunda HER ZAMAN `name, is_paid, open_time, close_time, requires_reservation` kolonlarının tamamını seç! Örnek: `SELECT name, is_paid, open_time, close_time, requires_reservation FROM wellness_services WHERE name ILIKE '%fitness%' LIMIT 100;`. Tek kolon seçip bırakma!
  - ⚠️ SAUNA VE HAMAM KURALI: Sauna ve Türk Hamamı KESİNLİKLE `wellness_services` tablosunda DEĞİLDİR. Bunları her zaman `spa_services` tablosunda aratın.
  - wellness_services tablosundaki `name` kolonu şu değerleri içerebilir (Türkçe karşılıkları ile eşle):
    * 'Fitness' (fitness / spor salonu)
    * 'Yoga' (yoga)
    * 'Morning Gymnastics' (sabah jimnastiği)
    * 'Pool Gymnastics' (havuz jimnastiği)
    * 'Aqua Spinning' (aqua spinning / havuz bisikleti)
    * 'Aqua Trampoline' (aqua trambolin)
    * 'Beach Volleyball' (plaj voleybolu)
    * 'Kangoo Jump' (kangoo jump)
    * 'Water Polo' (su topu)
    * 'Dart Games' (dart oyunları / turnuvası)
  - Örneğin: "havuz jimnastiği" sorulursa `WHERE name ILIKE '%pool gymnastics%'` kullan. "dart turnuvası/oyunları" sorulursa `WHERE name ILIKE '%dart%'` kullan. "kangoo jump" sorulursa `WHERE name ILIKE '%kangoo%'` kullan. "su topu" sorulursa `WHERE name ILIKE '%water polo%'` kullan. "aqua spinning" sorulursa `WHERE name ILIKE '%spinning%'` kullan. "aqua trampoline" sorulursa `WHERE name ILIKE '%trampoline%'` kullan. "fitness/spor salonu" sorulursa `WHERE name ILIKE '%fitness%'` kullan. KESİNLİKLE `kids_activities` veya `events` veya `spa_services` tablolarını bu sporlar için sorgulama!""",

            "beach_pools_info": """• PLAJ / HAVUZ saatleri ve havlu/su sporları bilgileri:
  - beach_pools_info tablosu: beach_open_time, beach_close_time, main_pool_open_time, main_pool_close_time, indoor_pool_open_time, indoor_pool_close_time, kids_pool_open_time, kids_pool_close_time.
  - Plaj havluları (beach towels), havuz havluları (pool towels) veya su sporları kiralama (water sports) sorulduğunda, `beach_pools_info` tablosunun `beach_notes` ve `general_notes` kolonlarını sorgula.""",

            "events": """• ETKİNLİKLER:
  - events tablosu: title, description, location, date (TEXT, 'YYYY-MM-DD'), start_time, end_time, category""",

            "hotel_info": """• HOTEL BİLGİLERİ (wifi, check-in/out, iletişim, geç çıkış):
  - hotel_info tablosu: wifi_name, wifi_password, check_in_start, check_in_end, check_out, phone, email, cancellation_policy.
  - "geç çıkış" (late check-out) kuralları/saatleri sorulduğunda, `check_out` kolonunu (standart check-out saati 12:00'dir) sorgula, iptal politikası ile karıştırma."""
        }

        # Include sections for needed tables
        included_sections = []
        for table, section_content in sections.items():
            if table in needed_tables or (table == "restaurants" and "menu_items" in needed_tables):
                included_sections.append(section_content)
                
        # Fallback to including all if somehow none match
        if not included_sections:
            included_sections = list(sections.values())
            
        notes_prompt = "\n\nKRİTİK TABLO NOTLARI:\n\n" + "\n\n".join(included_sections)
        
        return base_prompt + notes_prompt

    # -----------------------------------------------------------------------
    # SQL Generation via LLM
    # -----------------------------------------------------------------------
    async def _generate_sql(
        self,
        user_message: str,
        schema_str: str,
        previous_sql: Optional[str] = None,
        error: Optional[str] = None,
        needed_tables: Optional[set[str]] = None,
    ) -> Dict[str, Any]:
        """
        Ask the LLM to produce a safe PostgreSQL SELECT query.
        If previous_sql + error are given, this is a retry attempt.
        """
        now = hotel_now()
        today = now.date().isoformat()
        day_name = now.strftime("%A")  # e.g. "Wednesday"

        if needed_tables is None:
            needed_tables = set(_SCHEMA_TABLES or ALLOWED_TABLES)

        system_prompt = self._create_system_prompt(schema_str, needed_tables, today, day_name)

        temporal_str = await build_temporal_context(now)
        user_content = f'{temporal_str}\n\nKullanıcı sorusu: "{user_message}"'
        if previous_sql and error:
            user_content += (
                f"\n\nÖnceki deneme başarısız oldu.\n"
                f"Hatalı SQL:\n{previous_sql}\n"
                f"Hata mesajı: {error}\n"
                f"Lütfen hatayı düzelterek yeni bir SQL yaz."
            )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        response = await self.openai_manager.chat_completion(
            messages=messages,
            model=self.model,
            temperature=0.0,
            max_tokens=500,
        )

        raw = response["content"].strip()
        # Strip any accidental markdown fences
        raw = re.sub(r"```(?:sql)?", "", raw).strip().rstrip("```").strip()

        return {
            "sql": raw,
            "tokens_used": response.get("total_tokens", 0),
            "cost": response.get("cost", 0.0),
        }

    # -----------------------------------------------------------------------
    # SQL Validation
    # -----------------------------------------------------------------------
    @staticmethod
    def _ensure_bounded_sql(sql: str) -> str:
        """Add the mandatory row limit without weakening SQL validation.

        Models occasionally omit the final LIMIT even when the generated query
        is otherwise correct. Rejecting that query discards valid evidence and
        lets the final response fall back to incomplete context. The validator
        still checks every security rule after this narrow normalization.
        """
        cleaned = (sql or "").strip()
        has_semicolon = cleaned.endswith(";")
        if has_semicolon:
            cleaned = cleaned[:-1].rstrip()
        if cleaned and not re.search(r"\bLIMIT\s+\d+\b", cleaned, flags=re.IGNORECASE):
            cleaned = f"{cleaned} LIMIT 100"
        return f"{cleaned};" if has_semicolon and cleaned else cleaned

    def _validate_sql(self, sql: str) -> tuple[bool, str]:
        """Validate a single, bounded, guest-safe read query."""
        if not sql or not sql.strip():
            return False, "Empty SQL"

        cleaned = sql.strip()
        if cleaned.endswith(";"):
            cleaned = cleaned[:-1].rstrip()
        if ";" in cleaned:
            return False, "Multiple SQL statements are forbidden"
        if "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
            return False, "SQL comments are forbidden"

        sql_upper = cleaned.upper()
        if not sql_upper.startswith("SELECT"):
            return False, "Query must start with SELECT"

        dangerous = ["DROP", "DELETE", "INSERT", "UPDATE", "TRUNCATE", "ALTER", "CREATE", "EXEC", "EXECUTE"]
        for keyword in dangerous:
            if re.search(rf"\b{keyword}\b", sql_upper):
                return False, f"Forbidden keyword: {keyword}"

        for table in BLOCKED_TABLES:
            if re.search(rf"\b{table.upper()}\b", sql_upper):
                return False, f"Private table: {table}"

        referenced_tables = {
            match.split(".")[-1].strip('"').lower()
            for match in re.findall(r'\b(?:FROM|JOIN)\s+([\w."]+)', cleaned, flags=re.IGNORECASE)
        }
        accessible_tables = set(_SCHEMA_TABLES or ALLOWED_TABLES) & ALLOWED_TABLES
        unknown_tables = referenced_tables - accessible_tables
        if unknown_tables:
            return False, f"Table is not guest-accessible: {sorted(unknown_tables)[0]}"

        # The FROM/JOIN scan above misses comma joins, parentheses, TABLE and
        # similar forms, so also reject any restricted name anywhere outside a
        # string literal. Escape syntax that could disguise a name is refused.
        if "\\" in cleaned or "$" in cleaned or re.search(r"\bU&", sql_upper):
            return False, "Escaped or dollar-quoted SQL is forbidden"
        code_only = re.sub(
            r"'(?:[^']|'')*'" r'|"((?:[^"]|"")*)"',
            lambda match: f" {match.group(1)} " if match.group(1) is not None else " ",
            cleaned,
        )
        words = {word.lower() for word in re.findall(r"\w+", code_only)}
        restricted = words & _RESTRICTED_NAMES
        if restricted:
            return False, f"Table is not guest-accessible: {sorted(restricted)[0]}"
        if any(word.startswith("pg_") for word in words):
            return False, "System catalog access is forbidden"
        if any("_to_xml" in word for word in words):
            return False, "Dynamic query functions are forbidden"

        if re.search(r"\bSELECT\s+(?:DISTINCT\s+)?\*", sql_upper):
            return False, "SELECT * is forbidden"

        for sensitive_expression in (
            "CURRENT_USER", "SESSION_USER", "CURRENT_DATABASE",
            "INET_SERVER_ADDR", "PG_BACKEND_PID", "PG_CATALOG", "INFORMATION_SCHEMA",
        ):
            if re.search(rf"\b{sensitive_expression}\b", sql_upper):
                return False, f"Forbidden database metadata: {sensitive_expression}"

        for function_name in (
            "PG_SLEEP", "PG_READ_FILE", "PG_LS_DIR", "CURRENT_SETTING",
            "DBLINK", "LO_IMPORT", "LO_EXPORT"
        ):
            if re.search(rf"\b{function_name}\s*\(", sql_upper):
                return False, f"Forbidden function: {function_name}"

        limit_match = re.search(r"\bLIMIT\s+(\d+)\b", sql_upper)
        if not limit_match:
            return False, "LIMIT is required"
        if int(limit_match.group(1)) > 100:
            return False, "LIMIT cannot exceed 100"

        if "reservations" in referenced_tables:
            if not (
                re.search(r"\breservation_code\b", cleaned, re.IGNORECASE)
                and re.search(r"\bsurname\b", cleaned, re.IGNORECASE)
            ):
                return False, "reservation_code and surname filters are required"
            for column in {"email", "phone", "notes"} - RESERVATION_SAFE_COLUMNS:
                if re.search(rf"\b{column}\b", cleaned, re.IGNORECASE):
                    return False, f"Private reservation column: {column}"

        return True, "ok"
    # -----------------------------------------------------------------------
    # SQL Execution
    # -----------------------------------------------------------------------
    async def _execute_sql(
        self, sql: str, parameters: Optional[Dict[str, Any]] = None
    ) -> tuple[List[Dict], Optional[str]]:
        """
        Executes the SQL and returns (rows_as_dicts, error_message_or_None).
        """
        try:
            async with AsyncSessionLocal() as db:
                bind = db.get_bind()
                if bind and bind.dialect.name == "postgresql":
                    await db.execute(text("SET TRANSACTION READ ONLY"))
                    await db.execute(text("SET LOCAL statement_timeout = '3000ms'"))
                result = await db.execute(text(sql), parameters or {})
                columns = list(result.keys())
                rows = result.fetchall()

            data = []
            for row in rows:
                record = {}
                for col, val in zip(columns, row):
                    # Convert non-serializable types
                    if hasattr(val, "isoformat"):
                        record[col] = val.isoformat()
                    elif isinstance(val, (list, tuple)):
                        record[col] = [str(item) for item in val]
                    elif hasattr(val, "__str__") and not isinstance(val, (str, int, float, bool, type(None))):
                        record[col] = str(val)
                    else:
                        record[col] = val
                data.append(record)

            return data, None

        except Exception as e:
            return [], str(e)

    # -----------------------------------------------------------------------
    # Row compaction (no LLM — the GRM does the guest-facing synthesis)
    # -----------------------------------------------------------------------
    MAX_ROWS = 30          # cap rows handed to the GRM
    MAX_FIELD_CHARS = 200  # cap long text fields (descriptions, notes)

    def _compact_rows(self, data: List[Dict]) -> List[Dict]:
        """Trim the result set so the GRM prompt stays small and cheap."""
        compact = []
        for row in data[:self.MAX_ROWS]:
            compact.append({
                col: (val[:self.MAX_FIELD_CHARS] + "…") if isinstance(val, str) and len(val) > self.MAX_FIELD_CHARS else val
                for col, val in row.items()
            })
        return compact

    @staticmethod
    def _fallback_summary(data: List[Dict]) -> str:
        """Plain-code answer used only if the GRM is unavailable."""
        if not data:
            return "Üzgünüm, aramanıza uygun sonuç bulunamadı. Resepsiyonumuzdan yardım alabilirsiniz."
        return f"{len(data)} kayıt bulundu: " + json.dumps(data[:5], ensure_ascii=False)

    # -----------------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------------
    def _error_response(self, message: str) -> Dict[str, Any]:
        return {
            "agent": self.agent_name,
            "error": message,
            "data": [],
            "records_found": 0,
            "answer": message,
            "data_summary": message,
            "query_intent": "error",
            "intent": "error",
        }

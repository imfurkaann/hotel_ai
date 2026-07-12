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
from datetime import datetime
import json
import re

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.agents.base_agent import BaseAgent
from backend.models.database import AsyncSessionLocal
from backend.utils.temporal_context import hotel_now, build_temporal_context
from backend.config.logging import logger


# ---------------------------------------------------------------------------
# Security: Tables that the guest AI must never access
# ---------------------------------------------------------------------------
BLOCKED_TABLES = {
    "semantic_cache",
    "messages",
    "sessions",
    "chat_sessions",
    "permissions",
    "roles",
    "role_permissions",
    "admin_users",
    "admin_roles",
    "admin_role_pages",
    "admin_sessions",
    "admin_audit_logs",
    "agent_logs",
    "push_subscriptions",
    "drizzle_migrations",
    "menu_item_images",   # binary/image data, not useful for guests
}

# Tables the guest AI IS allowed to read.
# NOTE: menu_templates / menu_template_items / bar_menu_templates /
#       bar_menu_template_items are admin-side draft copies of the live menus
#       (contain test/garbage rows) — the live data is menu_items / bar_menu_items.
#       content_translations is UI-translation metadata; the GRM already answers
#       in the guest's language, so it is intentionally excluded.
ALLOWED_TABLES = {
    "restaurants",
    "menu_items",
    "menu_categories",
    "bars",
    "bar_menu_items",
    "bar_menu_categories",
    "kids_activities",
    "kids_services",
    "kids_service_items",
    "reservations",
    "events",
    "hotel_info",
    "beach_pools_info",
    "wellness_services",
    "spa_services",
    "room_service_items",
    "room_service_categories",
    "room_service_orders",
    "nearby_guide_items",
    "allergens",
    "guest_feedbacks",
    "guest_support_requests",
}

# ---------------------------------------------------------------------------
# Schema Cache (loaded once, refreshed if empty)
# ---------------------------------------------------------------------------
_SCHEMA_CACHE: Optional[str] = None   # Human-readable schema string for LLM prompt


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
        self, user_message: str, conversation_history: List[Dict] = None, intent: Optional[str] = None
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

            # 1. Determine needed tables and get (or build) the filtered schema string
            needed_tables = self._get_needed_tables(user_message, intent)
            schema_str = await self._get_filtered_schema_string(needed_tables)
            logger.info(f"Filtered DB schema tables: {needed_tables}")

            # 2. LLM generates SQL
            sql_result = await self._generate_sql(user_message, schema_str, needed_tables=needed_tables)
            sql = sql_result["sql"]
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
                # Retry: tell LLM about the error
                retry_result = await self._generate_sql(
                    user_message, schema_str, previous_sql=sql, error=exec_error, needed_tables=needed_tables
                )
                sql = retry_result["sql"]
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

    # -----------------------------------------------------------------------
    # Schema discovery (cached)
    # -----------------------------------------------------------------------
    async def _get_schema_string(self) -> str:
        """
        Returns a compact human-readable DB schema string for the LLM prompt.
        Result is cached for the lifetime of the process.
        """
        global _SCHEMA_CACHE
        if _SCHEMA_CACHE:
            return _SCHEMA_CACHE

        logger.info("Loading DB schema for NL-to-SQL cache...")
        async with AsyncSessionLocal() as db:
            result = await db.execute(text("""
                SELECT c.table_name, c.column_name, c.data_type
                FROM information_schema.columns c
                JOIN information_schema.tables t
                  ON t.table_name = c.table_name AND t.table_schema = 'public'
                WHERE t.table_type = 'BASE TABLE'
                  AND t.table_schema = 'public'
                ORDER BY c.table_name, c.ordinal_position
            """))
            rows = result.fetchall()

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

        _SCHEMA_CACHE = "\n".join(schema_lines)
        logger.info(f"Schema loaded: {len(schema_lines)} tables cached.")
        return _SCHEMA_CACHE

    def _get_needed_tables(self, user_message: str, intent: Optional[str] = None) -> set[str]:
        """
        Determine which tables are needed for the query based on intent and keywords.
        """
        # Map intents to the base set of tables they typically need
        intent_tables = {
            "restaurant_query": {
                "restaurants", "menu_items", "menu_categories"
            },
            "bar_query": {
                "bars", "bar_menu_items", "bar_menu_categories"
            },
            "room_query": {
                "reservations"
            },
            "facility_query": {
                "beach_pools_info", "wellness_services", "spa_services", "hotel_info", "nearby_guide_items"
            },
            "kids_club_query": {
                "kids_activities", "kids_services", "kids_service_items", "beach_pools_info"
            },
            "event_query": {
                "events"
            },
            "service_query": {
                "room_service_items", "room_service_orders", "guest_support_requests"
            },
            "reservation_query": {
                "reservations", "guest_feedbacks"
            },
            "contact_info": {
                "hotel_info"
            },
            "policy_question": {
                "hotel_info", "beach_pools_info"
            },
            "hybrid_query": {
                "hotel_info", "beach_pools_info", "restaurants", "bars", "spa_services", "wellness_services", "reservations"
            },
            "general_question": {
                "hotel_info", "beach_pools_info", "restaurants", "bars", "spa_services", "wellness_services", "nearby_guide_items"
            }
        }
        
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
            "reservation", "rezervasyon", "room", "oda", "surname", "soyad",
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
            (reservation_words, "guest_feedbacks"),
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
            (room_service_words, "room_service_orders"),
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
            return full_schema
            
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
            "reservations": """• REZERVASYONLAR (reservations):
  - Misafirin soyadı sorulduğunda veya filtrelerken HER ZAMAN `surname` kolonunu kullan. `guest_surname` diye bir kolon YOKTUR.
  - Örneğin: `WHERE LOWER(surname) = LOWER('chen')` or `WHERE room_number = '204' AND LOWER(surname) = LOWER('johnson')`.
  - PANSİYON TİPİ (Board Type): Misafir "pansiyon tipi" veya "konaklama tipi" sorduğunda HER ZAMAN `board_type` kolonunu sorgula (bu kolondaki değerler `all-inclusive`, `full-board` vb. şeklindedir). `room_type` kolonu ile karıştırma!
  - ⚠️ GİRİŞ/ÇIKIŞ TARİH KOLONLARI: Rezervasyon tablosunda giriş tarihi `check_in` kolonu, çıkış tarihi ise `check_out` kolonudur. KESİNLİKLE `stay_from` veya `stay_to` kolonlarını `reservations` tablosu üzerinde sorgulama (bu kolonlar sadece `guest_feedbacks` tablosundadır!). Misafir giriş tarihi sorduğunda HER ZAMAN `reservations` tablosunu kullan: `SELECT check_in, status FROM reservations WHERE LOWER(surname) = LOWER('mueller') LIMIT 100;` şeklinde. `guest_feedbacks` tablosunda misafir rezervasyon giriş tarihi YOKTUR — bu tabloyu giriş tarihi için KESİNLİKLE sorgulama!
  - ⚠️ REZERVASYON DETAY FAZLALIĞI KISITI: Misafir genel rezervasyon bilgisi sorduğunda (oda numarası ve soyadı vererek): Kesinlikle Kat (floor), Manzara (view), Yatak Tipi (bed type) or Notlar (notes) alanlarını listeleme. Bunlar veritabanında olsa dahi misafir özellikle sormadıkça kesinlikle yazma.
  - ⚠️ GENEL REZERVASYON DETAYI SORULARINDA (oda no ve soyad verilerek sorulan): Her zaman `reservation_code, guest_name, surname, room_number, room_type, board_type, status, check_in, check_out, adults, children` kolonlarının tamamını seçerek sorgulayın. Misafir özellikle sormadıkça `floor`, `view`, `bed_type` veya `notes` kolonlarını seçmeyin.
  - ⚠️ REZERVASYON NOTU VEYA ÖZEL TALEP SORULARINDA (notlar, özel talepler, alerjiler vb.): Her zaman `notes` kolonunu seçerek sorgulayın (Örn: `SELECT notes FROM reservations WHERE room_number = '315' AND LOWER(surname) = LOWER('mueller') LIMIT 100;`).""",

            "restaurants": """• RESTORANLAR (restaurants) VE MENÜLER (menu_items):
  - `menu_items` tablosu TÜM restoranlar için doludur. Geçerli `restaurant_id` değerleri ve kayıt sayıları:
    * 'main-restaurant' (Main Restaurant / Ana Restoran, açık büfe — genel menü)
    * 'main-restaurant-breakfast' (kahvaltı menüsü), 'main-restaurant-lunch' (öğle menüsü), 'main-restaurant-dinner' (akşam yemeği menüsü)
    * 'snack-restaurant' (Snack Restaurant / havuz kenarı)
    * 'a-la-carte' (A-La-Carte Restaurant), 'a-la-carte-fish-a-la-carte' (Balık A-La-Carte), 'a-la-carte-steak-a-la-carte' (Steak A-La-Carte)
  - Misafir öğün belirtirse ilgili id'yi kullan: "kahvaltıda ne var" -> restaurant_id = 'main-restaurant-breakfast'; "akşam yemeğinde" -> 'main-restaurant-dinner'. Öğün belirtmezse ve "ana restoran" derse temporal bağlamdaki aktif/yaklaşan öğüne göre seç, emin değilsen 'main-restaurant' kullan.
  - "Ana restoranda ne tür yemekler var?" gibi geniş sorularda KURAL 14'teki kategori özet sorgusunu kullan (restoran kapalı olsa bile menü içeriği sorgulanabilir ve cevaplanmalıdır).
  - Restoran saat/rezervasyon bilgisi için `restaurants` tablosundaki `open_time, close_time, reservation, cuisine, description` kolonlarını seç.""",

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
  - Bunlar için KESİNLİKLE `guest_support_requests` tablosunu sorgulama. HER ZAMAN `room_service_items` tablosunu sorgula!
  - Örneğin: "bebek yatağı ücretli mi" sorusu için: `SELECT name, price FROM room_service_items WHERE name ILIKE '%baby%' OR name ILIKE '%crib%' LIMIT 100;`
 
• ODA SERVİSİ yemek/içecek:
  - room_service_items tablosu: name, description, price, category, allergens
  - ⚠️ ODA SERVİSİ YEMEK SORULARINDA: Oda servisi yiyecek veya içecekleri sorulduğunda HER ZAMAN `name, description, price, category, allergens` kolonlarının tamamını seçerek sorgulayın.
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
            needed_tables = set(ALLOWED_TABLES)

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
            model="gpt-4o-mini",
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
    def _validate_sql(self, sql: str) -> tuple[bool, str]:
        """
        Returns (is_safe, reason).
        Checks:
          - Must start with SELECT
          - No dangerous keywords (DDL/DML)
          - No blocked tables
        """
        if not sql or not sql.strip():
            return False, "Boş SQL"

        sql_upper = sql.upper().strip()

        if not sql_upper.startswith("SELECT"):
            return False, "SELECT ile başlamıyor"

        dangerous = ["DROP", "DELETE", "INSERT", "UPDATE", "TRUNCATE", "ALTER", "CREATE", "EXEC", "EXECUTE"]
        for kw in dangerous:
            # Match whole word to avoid false positives (e.g. 'selected')
            if re.search(rf"\b{kw}\b", sql_upper):
                return False, f"Yasak anahtar kelime: {kw}"

        for table in BLOCKED_TABLES:
            if re.search(rf"\b{table.upper()}\b", sql_upper):
                return False, f"Erişim yasak tablo: {table}"

        return True, "ok"

    # -----------------------------------------------------------------------
    # SQL Execution
    # -----------------------------------------------------------------------
    async def _execute_sql(self, sql: str) -> tuple[List[Dict], Optional[str]]:
        """
        Executes the SQL and returns (rows_as_dicts, error_message_or_None).
        """
        try:
            async with AsyncSessionLocal() as db:
                result = await db.execute(text(sql))
                columns = list(result.keys())
                rows = result.fetchall()

            data = []
            for row in rows:
                record = {}
                for col, val in zip(columns, row):
                    # Convert non-serializable types
                    if hasattr(val, "isoformat"):
                        record[col] = val.isoformat()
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

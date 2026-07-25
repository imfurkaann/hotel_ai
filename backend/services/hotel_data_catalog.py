"""Authoritative guest-facing map of the hotel database.

This module is deliberately code, not prompt text.  The router and database
agent can therefore go straight to the correct domain without rediscovering
the whole schema on every turn.  The live column list is still introspected
once at runtime so schema changes are picked up without exposing operational
or private tables to the model.
"""
from types import MappingProxyType


# Known guest-facing tables used as fast routing seeds. DatabaseAgent also
# discovers new live business tables automatically.
GUEST_TABLES = frozenset({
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
    "nearby_guide_items",
    "allergens",
})

# Tables whose rows describe guest-visible products, venues, services or
# activities. A generic product/feature lookup searches this catalog instead
# of relying on the router to guess one domain from an unfamiliar proper name.
CATALOG_TABLES = frozenset({
    "restaurants",
    "menu_items",
    "bars",
    "bar_menu_items",
    "room_service_items",
    "spa_services",
    "wellness_services",
    "kids_services",
    "kids_service_items",
    "kids_activities",
    "nearby_guide_items",
    "events",
    "hotel_info",
    "beach_pools_info",
})


# Operational/security tables are never exposed to a guest conversation.
# Other live application tables are auto-discovered as read-only candidates.
PRIVATE_TABLES = frozenset({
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
    "menu_item_images",
    "menu_templates",
    "menu_template_items",
    "bar_menu_templates",
    "bar_menu_template_items",
    "content_translations",
    "guest_feedbacks",
    "guest_support_requests",
    "room_service_orders",
})


# Stable intent-to-domain routing.  The keyword matcher in DatabaseAgent only
# augments this map; it is no longer the primary way to find the right tables.
INTENT_TABLES = MappingProxyType({
    "catalog_query": CATALOG_TABLES,
    "restaurant_query": frozenset({
        "restaurants", "menu_items", "menu_categories", "room_service_items"
    }),
    "bar_query": frozenset({"bars", "bar_menu_items", "bar_menu_categories"}),
    # The live schema currently has no guest-facing room inventory/type table.
    # Keep this empty so the DB agent never invents a table; room policy/details
    # must come from verified documents until such a table is added.
    "room_query": frozenset(),
    "facility_query": frozenset({
        "beach_pools_info", "wellness_services", "spa_services",
        "hotel_info", "nearby_guide_items"
    }),
    "kids_club_query": frozenset({
        "kids_activities", "kids_services", "kids_service_items", "beach_pools_info"
    }),
    "event_query": frozenset({"events"}),
    "recommendation_query": frozenset({
        "events", "wellness_services", "spa_services", "kids_activities",
        "kids_services", "restaurants", "nearby_guide_items"
    }),
    "service_query": frozenset({"room_service_items", "room_service_categories"}),
    "reservation_query": frozenset({"reservations"}),
    "contact_info": frozenset({"hotel_info"}),
    "policy_question": frozenset({"hotel_info", "beach_pools_info"}),
    "hybrid_query": frozenset({
        "hotel_info", "beach_pools_info", "restaurants", "bars",
        "spa_services", "wellness_services", "reservations"
    }),
    "general_question": frozenset({
        "hotel_info", "beach_pools_info", "restaurants", "bars",
        "spa_services", "wellness_services", "nearby_guide_items"
    }),
})


# A verified reservation lookup may return only these guest-safe fields.
# Contact details and free-text notes can contain sensitive information.
RESERVATION_SAFE_COLUMNS = frozenset({
    "reservation_code", "room_number", "surname", "guest_name", "room_type",
    "board_type", "status", "check_in", "check_out", "adults", "children",
    "floor", "view", "bed_type",
})


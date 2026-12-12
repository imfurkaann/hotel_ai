-- Faz 0.1: kaynak otel veritabanı için salt okunur kullanıcı.
-- Aktarım hattı (Faz 1) kaynağa yalnız bu kullanıcıyla bağlanır.
--
-- Veritabanı sahibi olarak bir kez çalıştırılır; parola komut satırından verilir,
-- dosyaya yazılmaz:
--   psql "<sahip bağlantı adresi>" -v password="<yeni parola>" -f scripts/create_source_readonly_role.sql
--
-- Yalnız public şemasındaki misafire açık tablolar okunabilir. Liste
-- backend/services/hotel_data_catalog.py içindeki GUEST_TABLES ile aynıdır;
-- reservations bilinçli olarak dışarıdadır (kişisel veri, aktarılmaz).

\set ON_ERROR_STOP on

BEGIN;

CREATE ROLE hotel_source_reader LOGIN PASSWORD :'password';
ALTER ROLE hotel_source_reader SET default_transaction_read_only = on;
ALTER ROLE hotel_source_reader SET statement_timeout = '30s';

GRANT USAGE ON SCHEMA public TO hotel_source_reader;

GRANT SELECT ON
    public.allergens,
    public.bar_menu_categories,
    public.bar_menu_items,
    public.bars,
    public.beach_pools_info,
    public.events,
    public.hotel_info,
    public.kids_activities,
    public.kids_service_items,
    public.kids_services,
    public.menu_categories,
    public.menu_items,
    public.nearby_guide_items,
    public.restaurants,
    public.room_service_categories,
    public.room_service_items,
    public.spa_services,
    public.wellness_services
TO hotel_source_reader;

COMMIT;

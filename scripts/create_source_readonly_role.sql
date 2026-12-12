-- Read-only user for the hotel source database: it can read exactly what the
-- assistant reads and nothing else.
--
-- Table list = SOURCE_TABLES in backend/core/knowledge.py (tests/test_readonly_role.py
-- keeps them equal). Reservations are readable only through the columns that
-- find_reservation in backend/core/service.py selects: no phone, email or payment.
--
-- Run once as the database owner; the password is given on the command line,
-- never written to a file:
--   psql "<owner connection url>" -v password="<new password>" -f scripts/create_source_readonly_role.sql
--
-- The app still writes chat sessions and messages through DATABASE_URL, so this
-- user is for a separate read connection, not a replacement for the app's user.

\set ON_ERROR_STOP on

BEGIN;

CREATE ROLE hotel_source_reader LOGIN PASSWORD :'password';
ALTER ROLE hotel_source_reader SET default_transaction_read_only = on;
ALTER ROLE hotel_source_reader SET statement_timeout = '30s';

GRANT USAGE ON SCHEMA public TO hotel_source_reader;

GRANT SELECT ON
    public.hotel_info,
    public.beach_pools_info,
    public.restaurants,
    public.menu_items,
    public.bars,
    public.bar_menu_items,
    public.room_service_items,
    public.spa_services,
    public.wellness_services,
    public.kids_services,
    public.kids_service_items,
    public.kids_activities,
    public.nearby_guide_items,
    public.events,
    public.documents
TO hotel_source_reader;

GRANT SELECT (reservation_code, surname, guest_name, room_number, room_type, board_type,
              status, check_in, check_out, adults, children, floor, view, bed_type)
    ON public.reservations TO hotel_source_reader;

COMMIT;

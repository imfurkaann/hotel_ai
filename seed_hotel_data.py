"""
Seed database with sample hotel data.
Run this script to populate the hotel database with realistic data.
"""
import asyncio
import sys
from pathlib import Path
from datetime import datetime, time, date, timedelta

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from sqlalchemy.ext.asyncio import AsyncSession
from backend.models.database import AsyncSessionLocal, init_db
from backend.models.hotel_schema import (
    Restaurant, MenuItem, Bar, Beverage,
    KidsClub, KidsActivity, Facility, Location,
    RoomType, Reservation, Service, Event
)


async def seed_restaurants(db: AsyncSession):
    """Seed restaurants."""
    restaurants = [
        Restaurant(
            name="Ana Restoran",
            cuisine_type="Buffet",
            location="Ana Bina Zemin Kat",
            description="Zengin açık büfe ile kahvaltı, öğle ve akşam yemekleri. Canlı pişirme istasyonları ve uluslararası mutfak.",
            dress_code="Casual",
            opening_time=time(7, 0),
            closing_time=time(22, 0),
            reservation_required=False,
            capacity=500
        ),
        Restaurant(
            name="Akdeniz A La Carte",
            cuisine_type="Turkish",
            location="Beach Front",
            description="Deniz manzaralı özel Türk mutfağı restoranı. Rezervasyon gereklidir.",
            dress_code="Smart Casual",
            opening_time=time(19, 0),
            closing_time=time(23, 0),
            reservation_required=True,
            capacity=80
        ),
        Restaurant(
            name="Bella Italia",
            cuisine_type="Italian",
            location="Ana Bina 1. Kat",
            description="Otantik İtalyan mutfağı. Pizza fırını ve taze makarna.",
            dress_code="Smart Casual",
            opening_time=time(18, 30),
            closing_time=time(23, 0),
            reservation_required=True,
            capacity=60
        ),
        Restaurant(
            name="Asian Fusion",
            cuisine_type="Asian",
            location="Bahçe Alanı",
            description="Çin, Japon ve Tayland mutfağı özel lezzetleri.",
            dress_code="Smart Casual",
            opening_time=time(19, 0),
            closing_time=time(23, 0),
            reservation_required=True,
            capacity=70
        ),
    ]
    
    for restaurant in restaurants:
        db.add(restaurant)
    
    await db.commit()
    print(f"✅ {len(restaurants)} restoran eklendi")
    return restaurants


async def seed_menu_items(db: AsyncSession, restaurants):
    """Seed menu items."""
    # Ana Restoran - Buffet items
    buffet_items = [
        MenuItem(
            restaurant_id=restaurants[0].id,
            name="Kahvaltı Tabağı",
            category="Breakfast",
            description="Peynir, zeytin, domates, salatalık, reçel, bal, tereyağı",
            price=0,
            calories=450,
            is_vegetarian=True
        ),
        MenuItem(
            restaurant_id=restaurants[0].id,
            name="Izgara Köfte",
            category="Main Course",
            description="Dana kıymasından hazırlanan közlenmiş köfte, pilav ve salata ile",
            price=0,
            calories=580
        ),
        MenuItem(
            restaurant_id=restaurants[0].id,
            name="Tavuk Şiş",
            category="Main Course",
            description="Marine edilmiş tavuk göğsü şiş, sebzeler ile",
            price=0,
            calories=420
        ),
    ]
    
    # Akdeniz A La Carte
    turkish_items = [
        MenuItem(
            restaurant_id=restaurants[1].id,
            name="Karışık Meze Tabağı",
            name_en="Mixed Appetizer Platter",
            category="Appetizer",
            description="Humus, babaganuş, haydari, patlıcan salatası, acılı ezme",
            price=0,
            calories=350,
            is_vegetarian=True
        ),
        MenuItem(
            restaurant_id=restaurants[1].id,
            name="Kuzu Tandır",
            name_en="Lamb Tandoori",
            category="Main Course",
            description="Fırında pişirilmiş kuzu but, patates ve sebzeler ile",
            price=0,
            calories=720
        ),
        MenuItem(
            restaurant_id=restaurants[1].id,
            name="Levrek Izgara",
            name_en="Grilled Sea Bass",
            category="Main Course",
            description="Taze deniz levreği, zeytinyağı ve limon ile",
            price=0,
            calories=380
        ),
        MenuItem(
            restaurant_id=restaurants[1].id,
            name="Künefe",
            name_en="Kunefe",
            category="Dessert",
            description="Tel kadayıf, peynir ve fıstık ile geleneksel tatlı",
            price=0,
            calories=520,
            is_vegetarian=True
        ),
    ]
    
    # Italian Restaurant
    italian_items = [
        MenuItem(
            restaurant_id=restaurants[2].id,
            name="Margherita Pizza",
            category="Main Course",
            description="Domates sosu, mozzarella, fesleğen",
            price=0,
            calories=650,
            is_vegetarian=True
        ),
        MenuItem(
            restaurant_id=restaurants[2].id,
            name="Fettuccine Alfredo",
            category="Main Course",
            description="Taze fettuccine, krema sosu, parmesan",
            price=0,
            calories=720,
            is_vegetarian=True
        ),
        MenuItem(
            restaurant_id=restaurants[2].id,
            name="Tiramisu",
            category="Dessert",
            description="Klasik İtalyan tatlısı, espresso ve mascarpone ile",
            price=0,
            calories=450,
            is_vegetarian=True
        ),
    ]
    
    all_items = buffet_items + turkish_items + italian_items
    for item in all_items:
        db.add(item)
    
    await db.commit()
    print(f"✅ {len(all_items)} menü öğesi eklendi")


async def seed_bars(db: AsyncSession):
    """Seed bars."""
    bars = [
        Bar(
            name="Havuz Barı",
            bar_type="Pool Bar",
            location="Ana Havuz Kenarı",
            description="Havuz başında serinletici içecekler ve koktelyller",
            opening_time=time(10, 0),
            closing_time=time(18, 0),
            age_restriction=0
        ),
        Bar(
            name="Plaj Barı",
            bar_type="Beach Bar",
            location="Özel Plaj Alanı",
            description="Plajda soğuk içecekler ve tropik koktelyller",
            opening_time=time(10, 0),
            closing_time=time(19, 0),
            age_restriction=0
        ),
        Bar(
            name="Lobby Bar",
            bar_type="Lobby Bar",
            location="Ana Bina Lobi",
            description="Özel kokteyl ve premium içkiler. Canlı piyano müzik",
            opening_time=time(10, 0),
            closing_time=time(2, 0),
            age_restriction=18
        ),
        Bar(
            name="Disco Bar",
            bar_type="Night Club",
            location="Eğlence Merkezi",
            description="Gece kulübü ve disco bar, DJ performansları",
            opening_time=time(23, 0),
            closing_time=time(4, 0),
            age_restriction=18
        ),
    ]
    
    for bar in bars:
        db.add(bar)
    
    await db.commit()
    print(f"✅ {len(bars)} bar eklendi")
    return bars


async def seed_beverages(db: AsyncSession, bars):
    """Seed beverages."""
    beverages = [
        # Havuz Barı
        Beverage(bar_id=bars[0].id, name="Buz Gibi Bira", beverage_type="Alcoholic", category="Beer", brand="Efes Pilsen", size_ml=330, alcohol_content=5.0, is_included_in_package=True),
        Beverage(bar_id=bars[0].id, name="Frozen Margarita", beverage_type="Alcoholic", category="Cocktail", description="Tequila, lime, triple sec", size_ml=250, alcohol_content=15.0, is_included_in_package=True),
        Beverage(bar_id=bars[0].id, name="Taze Sıkılmış Portakal Suyu", beverage_type="Non-Alcoholic", category="Juice", size_ml=300, is_included_in_package=True),
        Beverage(bar_id=bars[0].id, name="Coca Cola", beverage_type="Non-Alcoholic", category="Soft Drink", brand="Coca Cola", size_ml=330, is_included_in_package=True),
        
        # Plaj Barı
        Beverage(bar_id=bars[1].id, name="Mojito", beverage_type="Alcoholic", category="Cocktail", description="Beyaz rom, nane, lime, soda", size_ml=300, alcohol_content=12.0, is_included_in_package=True),
        Beverage(bar_id=bars[1].id, name="Piña Colada", beverage_type="Alcoholic", category="Cocktail", description="Rom, hindistan cevizi krema, ananas", size_ml=300, alcohol_content=10.0, is_included_in_package=True),
        Beverage(bar_id=bars[1].id, name="Soğuk Çay", beverage_type="Non-Alcoholic", category="Tea", brand="Lipton Ice Tea", size_ml=330, is_included_in_package=True),
        
        # Lobby Bar
        Beverage(bar_id=bars[2].id, name="Whiskey", beverage_type="Alcoholic", category="Spirits", brand="Johnnie Walker Red Label", size_ml=50, alcohol_content=40.0, is_included_in_package=True),
        Beverage(bar_id=bars[2].id, name="Votka", beverage_type="Alcoholic", category="Spirits", brand="Absolut", size_ml=50, alcohol_content=40.0, is_included_in_package=True),
        Beverage(bar_id=bars[2].id, name="Cin", beverage_type="Alcoholic", category="Spirits", brand="Gordons", size_ml=50, alcohol_content=37.5, is_included_in_package=True),
        Beverage(bar_id=bars[2].id, name="Türk Kahvesi", beverage_type="Hot", category="Coffee", size_ml=80, is_included_in_package=True),
        Beverage(bar_id=bars[2].id, name="Espresso", beverage_type="Hot", category="Coffee", size_ml=30, is_included_in_package=True),
        
        # Premium (ekstra ücretli)
        Beverage(bar_id=bars[2].id, name="Chivas Regal 12", beverage_type="Alcoholic", category="Premium Spirits", brand="Chivas Regal", size_ml=50, alcohol_content=40.0, price=150, is_included_in_package=False),
        Beverage(bar_id=bars[2].id, name="Grey Goose Vodka", beverage_type="Alcoholic", category="Premium Spirits", brand="Grey Goose", size_ml=50, alcohol_content=40.0, price=180, is_included_in_package=False),
    ]
    
    for beverage in beverages:
        db.add(beverage)
    
    await db.commit()
    print(f"✅ {len(beverages)} içecek eklendi")


async def seed_kids_club(db: AsyncSession):
    """Seed kids club and activities."""
    kids_clubs = [
        KidsClub(
            name="Mini Club",
            age_range_min=4,
            age_range_max=12,
            location="Çocuk Kulübü Binası",
            description="4-12 yaş arası çocuklar için gözetimli aktiviteler ve eğlence",
            opening_time=time(10, 0),
            closing_time=time(17, 0),
            capacity=50,
            supervision_ratio="1:10"
        ),
        KidsClub(
            name="Teen Club",
            age_range_min=13,
            age_range_max=17,
            location="Gençlik Merkezi",
            description="13-17 yaş arası gençler için aktiviteler",
            opening_time=time(10, 0),
            closing_time=time(22, 0),
            capacity=30,
            supervision_ratio="1:15"
        ),
    ]
    
    for club in kids_clubs:
        db.add(club)
    
    await db.commit()
    
    # Activities for Mini Club
    activities = [
        KidsActivity(
            kids_club_id=kids_clubs[0].id,
            name="Boyama Atölyesi",
            activity_type="Arts & Crafts",
            description="Çocuklar için eğlenceli boyama ve el işi aktiviteleri",
            age_range_min=4,
            age_range_max=12,
            duration_minutes=90,
            days_of_week=["Monday", "Wednesday", "Friday"],
            start_time=time(10, 30),
            max_participants=20
        ),
        KidsActivity(
            kids_club_id=kids_clubs[0].id,
            name="Havuz Oyunları",
            activity_type="Sports",
            description="Havuzda eğlenceli su oyunları ve yarışmalar",
            age_range_min=6,
            age_range_max=12,
            duration_minutes=60,
            days_of_week=["Tuesday", "Thursday", "Saturday"],
            start_time=time(11, 0),
            max_participants=15,
            is_outdoor=True
        ),
        KidsActivity(
            kids_club_id=kids_clubs[0].id,
            name="Mini Disco",
            activity_type="Entertainment",
            description="Çocuklar için eğlenceli dans ve müzik aktivitesi",
            age_range_min=4,
            age_range_max=12,
            duration_minutes=60,
            days_of_week=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
            start_time=time(20, 30),
            max_participants=50
        ),
        KidsActivity(
            kids_club_id=kids_clubs[0].id,
            name="Hazine Avı",
            activity_type="Games",
            description="Bahçede heyecan dolu hazine avı oyunu",
            age_range_min=6,
            age_range_max=12,
            duration_minutes=90,
            days_of_week=["Wednesday", "Sunday"],
            start_time=time(15, 0),
            max_participants=25,
            is_outdoor=True
        ),
        # Teen Club activities
        KidsActivity(
            kids_club_id=kids_clubs[1].id,
            name="Plaj Voleybolu",
            activity_type="Sports",
            description="Kumda voleybol turnuvası",
            age_range_min=13,
            age_range_max=17,
            duration_minutes=120,
            days_of_week=["Monday", "Wednesday", "Friday"],
            start_time=time(15, 0),
            max_participants=20,
            is_outdoor=True
        ),
        KidsActivity(
            kids_club_id=kids_clubs[1].id,
            name="Video Oyunları Turnuvası",
            activity_type="Games",
            description="PlayStation ve Xbox turnuvaları",
            age_range_min=13,
            age_range_max=17,
            duration_minutes=120,
            days_of_week=["Tuesday", "Thursday", "Saturday"],
            start_time=time(16, 0),
            max_participants=16
        ),
    ]
    
    for activity in activities:
        db.add(activity)
    
    await db.commit()
    print(f"✅ {len(kids_clubs)} kids club ve {len(activities)} aktivite eklendi")


async def seed_facilities(db: AsyncSession):
    """Seed hotel facilities."""
    facilities = [
        Facility(
            name="Ana Havuz",
            facility_type="Pool",
            location="Ana Bina Önü",
            description="Olimpik boyutlarda ana havuz, aqua park kaydırakları ile",
            opening_time=time(8, 0),
            closing_time=time(19, 0),
            capacity=200,
            is_free=True
        ),
        Facility(
            name="Kapalı Havuz",
            facility_type="Indoor Pool",
            location="Spa Merkezi İçi",
            description="Isıtmalı kapalı havuz, kış aylarında kullanıma açık",
            opening_time=time(8, 0),
            closing_time=time(20, 0),
            is_24_hours=False,
            capacity=50,
            is_free=True
        ),
        Facility(
            name="Spa & Wellness Merkezi",
            facility_type="Spa",
            location="Ana Bina Alt Kat",
            description="Türk hamamı, sauna, buhar odası, masaj odaları",
            opening_time=time(10, 0),
            closing_time=time(20, 0),
            requires_booking=True,
            is_free=False,
            price=100,
            age_restriction=16
        ),
        Facility(
            name="Fitness Center",
            facility_type="Gym",
            location="Spa Merkezi İçi",
            description="Modern fitness ekipmanları, kişisel antrenör hizmeti",
            opening_time=time(6, 0),
            closing_time=time(23, 0),
            capacity=30,
            is_free=True,
            age_restriction=16
        ),
        Facility(
            name="Tenis Kortları",
            facility_type="Sports",
            location="Spor Alanı",
            description="2 adet açık tenis kortu, ekipman kiralama mevcut",
            opening_time=time(8, 0),
            closing_time=time(20, 0),
            requires_booking=True,
            is_free=True
        ),
        Facility(
            name="Özel Plaj",
            facility_type="Beach",
            location="Otel Önü Deniz Kenarı",
            description="Kumlu özel plaj, şezlong ve şemsiye servisi",
            opening_time=time(8, 0),
            closing_time=time(19, 0),
            capacity=300,
            is_free=True
        ),
    ]
    
    for facility in facilities:
        db.add(facility)
    
    await db.commit()
    print(f"✅ {len(facilities)} tesis eklendi")


async def seed_room_types(db: AsyncSession):
    """Seed room types."""
    room_types = [
        RoomType(
            name="Standart Oda",
            description="Konforlu standart oda, bahçe manzaralı",
            size_sqm=28,
            max_occupancy=3,
            bed_type="1 Çift Kişilik + 1 Tek Kişilik",
            view_type="Bahçe Manzaralı",
            base_price=150,
            amenities=["WiFi", "Minibar", "Klima", "TV", "Kasa", "Saç Kurutma Makinesi"]
        ),
        RoomType(
            name="Deniz Manzaralı Oda",
            description="Balkonlu deniz manzaralı oda",
            size_sqm=32,
            max_occupancy=3,
            bed_type="1 Çift Kişilik + 1 Tek Kişilik",
            view_type="Deniz Manzaralı",
            base_price=200,
            amenities=["WiFi", "Minibar", "Klima", "TV", "Kasa", "Saç Kurutma Makinesi", "Balkon", "Deniz Manzarası"]
        ),
        RoomType(
            name="Aile Odası",
            description="Geniş aile odası, 2 yatak odası",
            size_sqm=45,
            max_occupancy=5,
            bed_type="2 Oda: 1 Çift + 2 Tek",
            view_type="Havuz Manzaralı",
            base_price=300,
            amenities=["WiFi", "Minibar", "Klima", "TV", "Kasa", "Saç Kurutma Makinesi", "Balkon", "Oturma Alanı"]
        ),
        RoomType(
            name="Suit Oda",
            description="Lüks suit oda, jakuzi ve deniz manzarası",
            size_sqm=55,
            max_occupancy=4,
            bed_type="1 King Size Yatak",
            view_type="Panoramik Deniz Manzarası",
            base_price=500,
            amenities=["WiFi", "Minibar", "Klima", "TV", "Kasa", "Saç Kurutma Makinesi", "Jakuzi", "Balkon", "Oturma Alanı", "VIP Amenities"]
        ),
    ]
    
    for room_type in room_types:
        db.add(room_type)
    
    await db.commit()
    print(f"✅ {len(room_types)} oda tipi eklendi")
    return room_types


async def seed_reservations(db: AsyncSession, room_types):
    """Seed sample reservations."""
    today = date.today()
    
    reservations = [
        Reservation(
            guest_name="Ahmet Yılmaz",
            guest_email="ahmet.yilmaz@example.com",
            guest_phone="+90 555 123 4567",
            room_type_id=room_types[1].id,
            room_number="305",
            check_in_date=today + timedelta(days=5),
            check_out_date=today + timedelta(days=12),
            number_of_adults=2,
            number_of_children=1,
            package_type="Her Şey Dahil",
            total_price=1400,
            status="confirmed",
            special_requests="Çocuk için bebek yatağı lütfen"
        ),
        Reservation(
            guest_name="Zeynep Kaya",
            guest_email="zeynep.kaya@example.com",
            guest_phone="+90 555 987 6543",
            room_type_id=room_types[3].id,
            room_number="501",
            check_in_date=today - timedelta(days=2),
            check_out_date=today + timedelta(days=5),
            number_of_adults=2,
            number_of_children=0,
            package_type="Her Şey Dahil Plus",
            total_price=3500,
            status="checked_in",
            special_requests="Balayı paketi, romantik süsleme"
        ),
        Reservation(
            guest_name="Mehmet Demir",
            guest_email="mehmet.demir@example.com",
            guest_phone="+90 555 111 2233",
            room_type_id=room_types[2].id,
            room_number="212",
            check_in_date=today + timedelta(days=15),
            check_out_date=today + timedelta(days=22),
            number_of_adults=2,
            number_of_children=2,
            package_type="Her Şey Dahil",
            total_price=2100,
            status="confirmed"
        ),
    ]
    
    for reservation in reservations:
        db.add(reservation)
    
    await db.commit()
    print(f"✅ {len(reservations)} rezervasyon eklendi")


async def seed_services(db: AsyncSession):
    """Seed additional services."""
    services = [
        Service(
            name="Aromatik Masaj",
            service_type="Spa",
            description="Rahatlatıcı aromaterapi masajı, 60 dakika",
            price=200,
            duration_minutes=60,
            requires_booking=True,
            advance_booking_hours=24
        ),
        Service(
            name="Havaalanı Transferi (Gidiş)",
            service_type="Transportation",
            description="Otelden Antalya Havaalanı'na özel transfer",
            price=150,
            requires_booking=True,
            advance_booking_hours=48
        ),
        Service(
            name="Çamaşır Yıkama",
            service_type="Laundry",
            description="Kg başına çamaşır yıkama ve ütüleme hizmeti",
            price=50,
            requires_booking=False
        ),
        Service(
            name="Oda Servisi (24 Saat)",
            service_type="Room Service",
            description="7/24 oda servisi, ekstra menü",
            price=0,
            requires_booking=False
        ),
    ]
    
    for service in services:
        db.add(service)
    
    await db.commit()
    print(f"✅ {len(services)} hizmet eklendi")


async def seed_events(db: AsyncSession):
    """Seed hotel events."""
    today = date.today()
    
    events = [
        Event(
            name="Canlı Türk Müziği",
            event_type="Live Music",
            description="Geleneksel Türk müziği konseri",
            location="Açık Hava Tiyatrosu",
            event_date=today,
            start_time=time(21, 0),
            end_time=time(23, 0),
            is_recurring=True,
            recurrence_pattern="Tuesday,Friday",
            is_free=True
        ),
        Event(
            name="Akşam Animasyon Gösterisi",
            event_type="Show",
            description="Eğlenceli animasyon ekibi gösterisi",
            location="Ana Sahne",
            event_date=today,
            start_time=time(21, 30),
            end_time=time(22, 30),
            is_recurring=True,
            recurrence_pattern="Daily",
            is_free=True
        ),
        Event(
            name="Su Topu Turnuvası",
            event_type="Sports",
            description="Havuzda su topu maçı ve turnuvası",
            location="Ana Havuz",
            event_date=today + timedelta(days=2),
            start_time=time(15, 0),
            end_time=time(17, 0),
            is_recurring=True,
            recurrence_pattern="Wednesday,Sunday",
            is_free=True,
            max_participants=20
        ),
        Event(
            name="Türk Gecesi",
            event_type="Theme Night",
            description="Özel Türk mutfağı ve kültür gecesi",
            location="Ana Restoran",
            event_date=today + timedelta(days=4),
            start_time=time(19, 0),
            end_time=time(23, 0),
            is_recurring=True,
            recurrence_pattern="Thursday",
            is_free=True
        ),
    ]
    
    for event in events:
        db.add(event)
    
    await db.commit()
    print(f"✅ {len(events)} etkinlik eklendi")


async def main():
    """Main seed function."""
    print("🌱 Database seeding başlıyor...")
    print("="*60)
    
    # Initialize database
    await init_db()
    
    async with AsyncSessionLocal() as db:
        # Seed all data
        restaurants = await seed_restaurants(db)
        await seed_menu_items(db, restaurants)
        
        bars = await seed_bars(db)
        await seed_beverages(db, bars)
        
        await seed_kids_club(db)
        await seed_facilities(db)
        
        room_types = await seed_room_types(db)
        await seed_reservations(db, room_types)
        
        await seed_services(db)
        await seed_events(db)
    
    print("="*60)
    print("✅ Database seeding tamamlandı!")
    print("\n📊 Eklenen Veriler:")
    print("  - 4 Restoran + Menü öğeleri")
    print("  - 4 Bar + İçecekler")
    print("  - 2 Kids Club + Aktiviteler")
    print("  - 6 Tesis")
    print("  - 4 Oda Tipi")
    print("  - 3 Örnek Rezervasyon")
    print("  - 4 Ek Hizmet")
    print("  - 4 Etkinlik")


if __name__ == "__main__":
    asyncio.run(main())

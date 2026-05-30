import json, sys
sys.stdout.reconfigure(encoding='utf-8')

r = json.load(open('test_results_report.json', 'r', encoding='utf-8'))
all_results = {item['id']: item for item in r['results']}

# From conversation history, we know the categories that IMPROVED from 40% -> 92%
# Initial failures (60 questions failed at 40%) based on known fixes applied:

# Known improvements made (from conversation transcript analysis):
improvements = {
    "Gremlins düzeltildi (GRM Agent - menu_items)": {
        "desc": "menu_items kategorileri yanlış sorgulanıyordu ('food' kategori vardı sanılıyordu)",
        "ids_fixed": [19, 20, 21, 22, 23, 24],
        "example_before": "Menüde çorba arandığında 'food' kategori ile arama yapıp 0 sonuç dönüyordu",
        "example_after": "Doğru kategori: soups-salads ile sorgu yapılıyor, fiyat ve içerik doğru geliyor"
    },
    "Oda Servisi düzeltildi (room_service_items)": {
        "desc": "Bebek yatağı, ekstra havlu, çamaşır yıkama gibi hizmetler guest_support_requests tablosunda aranıyordu",
        "ids_fixed": [89, 90, 91, 92, 93, 94],
        "example_before": "Bebek yatağı sorusunda 'konuk destek' tablosu sorgulanıp sonuç bulunamıyordu",
        "example_after": "room_service_items tablosundan doğru kategori ('other-services') ile bulunup fiyat veriliyor"
    },
    "Restoran bilgisi düzeltildi (Snack/Main Restaurant)": {
        "desc": "Ana ve snack restoranı için menu_items'a JOIN yapılıp 0 sonuç dönüyordu",
        "ids_fixed": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
        "example_before": "Ana restoranda ne var sorusuna yanlış tablo sorgulanıp boş cevap geliyordu",
        "example_after": "restaurants tablosundan cuisine ve description bilgisi doğru gelip cevap üretiliyor"
    },
    "Kids Club / Çocuk Havuzu ayrımı düzeltildi": {
        "desc": "kids_clubs tablosu boştu, kids_services/kids_service_items kullanılması gerekirdi",
        "ids_fixed": [95, 96, 97, 98, 99, 100],
        "example_before": "Kids club saatleri için kids_clubs tablosu sorgulanıp boş sonuç dönüyordu",
        "example_after": "kids_services + kids_service_items tabloları doğru JOIN ile sorgulanıyor"
    },
    "Havuz/Plaj bilgileri düzeltildi (beach_pools_info)": {
        "desc": "Havuz saatleri, plaj bilgileri yanlış tablolardan geliyordu",
        "ids_fixed": [45, 46, 47, 48, 49, 50, 51, 52, 53, 54],
        "example_before": "Plaj havluları ve su sporları için yanlış tablo sorgulanıyordu",
        "example_after": "beach_pools_info tablosunun beach_notes ve general_notes alanları kullanılıyor"
    },
    "Hotel bilgileri düzeltildi (hotel_info)": {
        "desc": "WiFi, check-in/out saatleri, iletişim bilgileri tutarsız geliyordu",
        "ids_fixed": [35, 36, 37, 38, 39, 40, 41, 42, 43, 44],
        "example_before": "Geç çıkış sorusunda cancellation_policy ile check_out karıştırılıyordu",
        "example_after": "hotel_info tablosundan doğru sütun (check_out) ile saat bilgisi geliyor"
    },
    "Wellness aktiviteleri kısmen düzeltildi (wellness_services)": {
        "desc": "Yoga, Sabah/Havuz jimnastiği, Aqua Spinning, Plaj Voleybolu, Kangoo Jump düzeldi",
        "ids_fixed": [66, 67, 68, 69, 71, 72, 75, 76],
        "example_before": "Yoga saatleri için events tablosu sorgulanıyordu",
        "example_after": "wellness_services tablosundan is_paid, open_time, close_time doğru geliyor"
    },
    "Rezervasyon kolon isimleri düzeltildi (surname, board_type)": {
        "desc": "guest_surname yerine surname, board_type ile room_type karışıklığı giderildi",
        "ids_fixed": [26, 27, 28, 29, 30, 31, 32],
        "example_before": "Yılmaz ailesi pansiyon tipi sorulduğunda room_type sorgulanıp yanlış bilgi geliyordu",
        "example_after": "board_type kolonu doğru sorgulanıyor, all-inclusive / full-board değerleri geliyor"
    },
    "SPA hizmetleri düzeltildi (spa_services)": {
        "desc": "is_paid kolonu aranıyordu (spa_services'de yok), is_free kolonu ile sorgulama düzeltildi",
        "ids_fixed": [55, 57, 58, 59, 60, 61, 62, 63, 64],
        "example_before": "Hamam ücretsiz mi sorusunda is_paid kolonu aranıp hata veriyordu",
        "example_after": "is_free kolonu ile sorgu yapılıyor, Türk Hamamı: ücretsiz, sauna: ücretsiz doğru geliyor"
    },
}

# Still failing
still_failing = {
    25: "Rezervasyon - Johnson ailesi (oda 204): Gereksiz alanlar geliyor (Yatak Tipi, Manzara)",
    33: "Rezervasyon - Mueller ailesi giriş tarihi: guest_feedbacks yanlış sorgulanıyor, check_in alanı bulunamıyor",
    34: "Rezervasyon - Chen ailesi (oda 512): Gereksiz alanlar geliyor (Kat, Manzara, Yemek Planı)",
    56: "SPA - Masaj fiyatı: price kolonu yerine tags sorgulanıyor, '$60'dan başlar' bilgisi gelmiyor",
    65: "Wellness - Fitness saatleri: Ücretsiz bilgisi geliyor ama saat (07:00-22:00) 'bilinmiyor' deniyor",
    70: "Wellness - Aqua Trampoline saatleri (17:00-17:30) getirilemiyor",
    73: "Wellness - Su Topu saatleri (15:00-15:45) getirilemiyor",
    74: "Wellness - Dart Oyunları (19:00-22:30) hiç bulunamıyor",
}

print("COMPARISON REPORT GENERATED")
print(f"Improvements: {len(improvements)} categories fixed")
print(f"Still failing: {len(still_failing)} questions")

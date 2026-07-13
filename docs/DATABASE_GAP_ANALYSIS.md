# Hotel AI — Veritabanı Boşluk Analizi

Tarih: 13 Temmuz 2026

## Yönetici özeti

Veritabanı restoran ve menü içeriği bakımından zengin; fakat bilgilerin anlamını açıklayan alanlar eksik. En büyük doğruluk riski veri yokluğu değil; fiyat 0 değerinin dahil mi bilinmiyor mu olduğu, tek çalışma saatinin hangi gün/sezona ait olduğu ve doküman ile DB politikasından hangisinin güncel olduğu gibi belirsizliklerdir.

Satış testi öncesi öncelikler:

1. Oda tipi, politika, paket kapsamı ve tesis/hizmet tablolarını ekleyin.
2. Fiyatı price + currency + is_included olarak yapılandırın.
3. Saatleri gün, sezon ve istisna destekleyen ortak tablolara taşıyın.
4. Arapça ve Fransızca dahil altı dilde çevirileri tamamlayın.
5. Foreign key ve indexleri ekleyin.
6. Her misafir bilgisinde updated_at, verified_at, valid_from, valid_to, status ve source tutun.

## Canlı durum

| Alan | Canlı durum | Ana risk |
|---|---:|---|
| Restoran | 8 | Öğün menüleri ayrı restoran gibi modellenmiş |
| Menü ürünü | 1.110 | Tamamında fiyat 0; para birimi ve kapsam ayrışmıyor |
| Bar | 7 | Flamingo Bar’da ürün yok; birçok fiyat boş |
| Bar ürünü | 413 | Fiyat price_text; filtreleme güvenilmez |
| Etkinlik | 200 | Tarih/saat TEXT; yalnızca 12–31 Temmuz 2026 |
| Çocuk servisi | 4 servis, 6 bilgi | Yaş ve saat serbest metin |
| Wellness / SPA | 10 / 4 | SPA fiyatları metin |
| Oda servisi | 91 | Para birimi ve dahil alanı yok |
| Yakın çevre | 9 | Mesafe/süre metin; koordinat yok |
| Çeviri | 522 alan | Sadece TR/DE/RU; AR/FR ve menüler eksik |
| Doküman chunk | 22 | Hash, aktif sürüm ve kaynak kolonları yok |
| Oda tipi kataloğu | Yok | Oda soruları güvenilir cevaplanamaz |
| Paket kapsamı | Yok | “Dahil mi?” sorusu dokümana bağımlı |
| Politika tablosu | Yok | Check-in, iptal, depozito çelişkisi riski |

## P0 — Yeni tablolar

### 1. room_types

Rezervasyonlarda standard, deluxe, suite, villa var; bunları açıklayan tablo yok.

Alanlar:

- id, name, description, size_m2
- max_adults, max_children, max_infants
- bed_options JSONB, view_options JSONB, amenities JSONB
- accessible, connecting_room_available
- image_url, active, updated_at, verified_at

Kapasite ve özellikleri rezervasyonlardan tahmin etmeyin; otel tarafından doğrulanmış kayıt girin.

### 2. hotel_policies

Alanlar:

- policy_key UNIQUE, title, summary, details
- requires_staff_confirmation
- effective_from, effective_to
- status: draft / active / expired
- source, updated_at, verified_at

İlk anahtarlar: check_in_standard, early_check_in, late_check_in, check_out_standard, late_check_out, cancellation_standard, no_show, deposit, payment_methods, child_policy, pet_policy, visitor_policy, smoking_policy, dress_code, lost_key, towel_policy, wifi_access.

DB’de bugün doğrulanmış temel değerler: check-in 12:00–18:00, check-out 12:00, ücretsiz iptal girişten 24 saat öncesine kadar; sonrası bir gecelik ücret. Depozito tutarı doğrulanmış DB verisi değildir.

### 3. board_packages ve package_entitlements

board_packages alanları:

- id, name, description
- valid_from, valid_to, active

package_entitlements alanları:

- package_id
- domain: restaurant / bar / room_service / spa / activity / service
- entity_id veya category_id
- is_included
- allowance_text
- surcharge_amount, currency
- reservation_required, notes
- valid_from, valid_to

İlk veriler: all-inclusive ve full-board için yerli/ithal içecek, a-la-carte hakkı, oda servisi, mini bar, motorlu su sporları, SPA, bebek yatağı ve ekstra havlu.

### 4. operating_schedules ve schedule_exceptions

operating_schedules:

- entity_type, entity_id
- service_period: breakfast / lunch / dinner / general
- day_of_week, open_time, close_time
- valid_from, valid_to, timezone, is_active

schedule_exceptions:

- entity_type, entity_id, date
- is_closed, open_time, close_time, reason, updated_at

Tüm restoran, bar, havuz, SPA, wellness, kids club, aquapark ve oda servisi saatlerini girin. 21:00–05:00 gibi gece yarısını aşan aralıkları test edin.

### 5. facilities ve guest_services

facilities:

- id, name, facility_type, description, location
- floor, map_x, map_y
- is_paid, price_from, currency
- reservation_required, age_min, age_max
- accessible, active, updated_at, verified_at

İlk kayıtlar: ana/kapalı/çocuk havuzu, plaj, aquapark, fitness, sauna, hamam, SPA, oyun odası, kids club, amfitiyatro ve tenis alanı.

guest_services:

- id, name, category, description
- is_available, is_paid, price, currency
- lead_time_minutes, request_channel
- requires_room_number, requires_identity_verification
- fulfillment_capability: info_only / staff_handoff / api_action
- updated_at, verified_at

İlk kayıtlar: transfer, çamaşır, ütü, housekeeping, havlu/yastık, bebek yatağı, uyandırma, bagaj, kayıp eşya, doktor/eczane ve taksi.

## P0 — Mevcut tablolar

### restaurants

Ekleyin: location, dress_code, reservation_method, reservation_deadline, accessible, active, updated_at, verified_at.

Breakfast/Lunch/Dinner kayıtlarını ayrı restoran olmaktan çıkarıp main-restaurant altında service_period yapın. Main Restaurant ve Breakfast Menu’de 292’şer ürün olması muhtemel kopya göstergesidir.

### menu_items

Ekleyin: currency, is_included, is_available, valid_from, valid_to, is_vegan, is_gluten_free, is_halal, updated_at, verified_at.

1.110 ürünün tamamında price=0. Bu değer paket-dahil, girilmemiş fiyat ve gerçek sıfırı ayıramaz. Main Restaurant ve Breakfast Menu’deki 292’şer boş açıklamayı da düzeltin.

### bar_menu_items

price_text yanında yapılandırılmış price, currency, is_included, is_available, valid_from ve valid_to ekleyin.

Boş fiyat: Beach Bar 39/39, Coffee House 25/25, D Bar 32/32, Marin Bar 43/43. Irish Pub ve Whippet Inn’de de kısmi boşluk var. Flamingo Bar’da ürün yok; eksik aktarımı doğrulayın.

### room_service_items

Ekleyin: currency, is_included, prep_time_minutes, updated_at, verified_at. Saatler ortak schedule tablosundan gelmeli. Bebek yatağı ve ekstra havlu/yastık gibi price=0 hizmetlerde kapsam açık olmalı.

### spa_services ve wellness_services

Ekleyin: price_from, price_to, currency, duration_minutes, age_min, contraindications, capacity, updated_at, verified_at.

### kids_services

Ekleyin: age_min, age_max, supervision_required, guardian_required, capacity, schedule ilişkisi, updated_at, verified_at. Yaş ve saat serbest metinden çıkarılmalı.

### events

TEXT alanları DATE/TIME yapın. Ekleyin: status, is_cancelled, recurrence_rule, min_age, max_age, capacity, reservation_required, is_paid, price, currency, audience_tags JSONB, language_codes JSONB, weather_dependent, updated_at, verified_at.

Canlı veri yalnızca 12–31 Temmuz 2026. Her gün en az 30 günlük ileri pencere üretin.

### nearby_guide_items

Ekleyin: latitude, longitude, distance_meters, duration_minutes, travel_mode, open_hours_source, last_verified_at.

### documents

Ekleyin: source_id, source_path, document_version, content_sha256, chunk_index, is_current, effective_from, effective_to, verified_at.

Unique kural: source_id + document_version + chunk_index. Yeni sürüm tam yüklenmeden eskiyi pasif etmeyin.

## Çok dillilik

Base içerik İngilizce; çeviriler yalnızca TR/DE/RU. AR ve FR yok. Menu item, bar menu item ve event çevirileri yok; restoran çevirisi 8 restoranın yalnızca 3’ünde.

content_translations içine en az en, tr, de, ru, ar, fr ekleyin:

- restaurant/bar: name, description, cuisine, highlights, location
- menu/bar/room-service item: name, description
- category: label
- facility/service/spa/wellness/kids: name/title, description, notes
- event: title, description, location
- policy/package: title, summary, details

Fallback: istenen dil → İngilizce → güvenli “bilgi yok”. Model çeviriyi doğrulanmış kalıcı veri gibi yazmamalı.

## Güvenlik

- Rezervasyon araması yalnızca parametreli reservation_code + normalized_surname sorgusu olmalı.
- LLM’ye email, phone ve notes göndermeyin.
- reservation_access_audit ekleyin: session, reservation_id, lookup zamanı, sonuç, rate-limit.
- İptal/sipariş/talep için gerçek entegrasyon yoksa fulfillment_capability bunu info_only/staff_handoff olarak göstermeli.

## Index ve foreign key

Indexler:

- menu_items(restaurant_id, category, is_available)
- bar_menu_items(bar_id, category, is_available)
- room_service_items(category, is_available)
- events(event_date, start_time, status)
- operating_schedules(entity_type, entity_id, day_of_week, valid_from, valid_to)
- schedule_exceptions(entity_type, entity_id, date)
- reservations(reservation_code, lower(surname))

Foreign keyler:

- menu_items.restaurant_id → restaurants.id
- menu_items.category → menu_categories.id
- room_service_items.category → room_service_categories.id
- template/item ilişkileri

## Otomatik kalite kuralları

- Aktif venue için schedule var mı?
- Fiyatlı kayıtta currency var mı?
- price=0 ise is_included açık mı?
- Menü ürünü mevcut restoran ve kategoriye bağlı mı?
- Altı dilde kritik çeviriler var mı?
- verified_at 30 günden eski mi?
- Aynı venue/öğünde kopya ürün var mı?
- Etkinlikler ileri 30 günü kapsıyor mu?
- Bir politika/paket için birden fazla aktif sürüm var mı?
- Aktif doküman hash’i ile DB politika sürümü çelişiyor mu?

## Uygulama sırası

1. Bugün: currency/is_included, hotel_policies, room_types, AR/FR çeviri, indexler.
2. Sonraki 1–2 gün: schedule/exception, package_entitlements, facilities/guest_services.
3. Satış testinden önce: kopya menü, boş bar fiyatları, Flamingo menüsü, 30 günlük etkinlik.
4. Canlı sonrası: işlem entegrasyonları, audit/RLS ve çok otelli hotel_id mimarisi.
# Hotel AI — Veritabanı İyileştirme Uygulama Planı

Tarih: 14 Temmuz 2026
Dayanak: 14 Temmuz canlı Neon DB denetimi. [DATABASE_GAP_ANALYSIS.md](DATABASE_GAP_ANALYSIS.md) geniş kapsamlı hedef durumu anlatır; bu doküman ise **cevap kalitesini en hızlı yükselten, dar kapsamlı ve sıralı uygulama planıdır**. Motor değişikliği yok (Neon Postgres kalıyor), yeni LLM çağrısı eklenmiyor.

## İlke

Önce **veri girişi**, sonra **kolon ekleme**, en son **tablo/şema değişikliği**. Her faz kendi başına değer üretir; bir faz bitmeden diğerine geçmek zorunlu değildir.

## Öncelik özeti

| Faz | İş | Tür | Kazanım |
|---|---|---|---|
| 1.1 | `restaurants`'a `location`, `dress_code` kolonları | DDL + veri | "Nerede?" / "kıyafet kuralı" soruları cevaplanır; SQL retry maliyeti biter |
| 1.2 | `restaurants`'a `venue_type` + `parent_id` | DDL + veri | Mekân/menü ayrımı; sayım ve saat soruları netleşir |
| 1.3 | `bar_menu_items`'a sayısal `price` + `currency` | DDL + veri | Fiyat karşılaştırmalı sorular |
| 2.1 | `menu_items.allergens` doldurma | veri girişi | Alerji soruları (güvenlik açısından kritik) açılır |
| 2.2 | Çöp `description` temizliği | veri temizliği | Cevap gürültüsü azalır |
| 2.3 | `spa_services.price` eksiklerini doldurma | veri girişi | Ücretli spa sorularında "bilinmiyor" cevabı biter |
| 3.1 | `events` başlık/açıklama dillerini ayırma | DDL + veri | Çeviri yükü GRM'den DB'ye iner → token tasarrufu |
| 3.2 | `menu_items`'a `name_en` | DDL + veri | İngilizce menü cevapları deterministik yoldan çıkar |
| 4.1 | Eski `hotel_ai` / `backup_pre_migration` şema kopyalarını düşürme | temizlik | Gelecekteki karışıklık riski gider |

## Genel hazırlık (her DDL öncesi)

1. **Neon branch al** (ücretsiz, anlık geri dönüş noktası):
   Neon konsolundan veya CLI ile `main` branch'ten `pre-<faz-adi>` branch'i oluştur. Bir şey ters giderse connection string'i branch'e çevirmek yeterli.
2. DDL'ler canlıda `psql` veya tek seferlik Python script ile çalıştırılır; proje migration aracı kullanmıyor.
3. **Admin paneli koordinasyonu:** tablolar Drizzle şemalı ayrı bir admin uygulaması tarafından da kullanılıyor. Yeni kolonlar nullable + default'lu eklendiği için admin tarafı kırılmaz; ancak yeni kolonların admin panelinden düzenlenebilmesi için Drizzle şemasına da eklenmesi gerekir (ayrı iş).
4. Her DDL sonrası **backend'i yeniden başlat**: `db_agent` şemayı açılışta bir kez önbellekler (`_SCHEMA_CACHE`, `backend/agents/db_agent.py:42`); restart edilmezse LLM yeni kolonları görmez.

---

## Faz 1 — Şema düzeltmeleri

### 1.1 `restaurants.location` ve `restaurants.dress_code`

SQLAlchemy modelinde (`backend/models/hotel_schema.py`) bu kolonlar tanımlı ama canlı tabloda **yok**. NL-to-SQL ajanı modele değil canlı şemaya baktığı için bu soruları cevaplayamıyor; retry mekanizması boşa LLM çağrısı yakıyor.

```sql
ALTER TABLE restaurants ADD COLUMN location text;
ALTER TABLE restaurants ADD COLUMN dress_code text;
```

Veri girişi (8 satır, elle):

```sql
UPDATE restaurants SET location = 'Ana Bina - Zemin Kat', dress_code = 'Casual' WHERE id = 'main-restaurant';
UPDATE restaurants SET location = 'Havuz Başı', dress_code = 'Casual' WHERE id = 'snack-restaurant';
UPDATE restaurants SET location = 'Ana Bina - Teras', dress_code = 'Smart Casual' WHERE id = 'a-la-carte';
-- Menü satırları (breakfast/lunch/dinner/steak/fish) üst mekânın değerini alır veya NULL kalır.
```

> Gerçek konum/kıyafet bilgisi otelden teyit edilmeli; yukarıdakiler yer tutucudur.

Kod tarafı: model zaten uyumlu, değişiklik gerekmez. Restart yeterli.

Doğrulama: chat endpoint'ine "A la carte restoran nerede?" ve "Ana restoranın kıyafet kuralı ne?" sorulur; cevap DB verisiyle eşleşmeli, log'da SQL retry görünmemeli.

### 1.2 Mekân / menü ayrımı: `venue_type` + `parent_id`

Bugün `restaurants` tablosundaki 8 satırın yalnızca 3'ü gerçek mekân; "Breakfast Menu", "Steak A-La-Carte" gibi satırlar öğün/menü. "Kaç restoran var?" → 8 gibi yanlış cevaplar üretiliyor.

```sql
ALTER TABLE restaurants ADD COLUMN venue_type text NOT NULL DEFAULT 'venue';
ALTER TABLE restaurants ADD COLUMN parent_id text REFERENCES restaurants(id);

UPDATE restaurants SET venue_type = 'menu', parent_id = 'main-restaurant'
WHERE id IN ('main-restaurant-breakfast', 'main-restaurant-lunch', 'main-restaurant-dinner');

UPDATE restaurants SET venue_type = 'menu', parent_id = 'a-la-carte'
WHERE id IN ('a-la-carte-steak-a-la-carte', 'a-la-carte-fish-a-la-carte');
```

Kod tarafı (küçük):

- `backend/models/hotel_schema.py` → `Restaurant` modeline `venue_type`, `parent_id` kolonları eklenir.
- `backend/agents/db_agent.py` → `_create_system_prompt` içine tek satır kural: *"Restoran sayısı/listesi sorulduğunda `venue_type = 'venue'` filtrele; öğün saatleri için `venue_type = 'menu'` satırlarını kullan."* (`_deterministic_sql` içinde restoran listesi planı varsa aynı filtre oraya da eklenir.)
- `backend/services/evidence_response_formatter.py` → restoran listesi formatlıyorsa `venue_type` alanını dikkate alması kontrol edilir.

Doğrulama: "Otelde kaç restoran var?" → 3; "Ana restoranda akşam yemeği kaçta?" → Dinner Menu satırının saatleri (19:00–21:30).

### 1.3 `bar_menu_items` sayısal fiyat

`price_text` ('8€' gibi) serbest metin; "10 eurodan ucuz kokteyller" tipi sorular çalışmıyor.

```sql
ALTER TABLE bar_menu_items ADD COLUMN price numeric;
ALTER TABLE bar_menu_items ADD COLUMN currency varchar(3);

-- İlk doldurma: basit desenleri otomatik ayrıştır ('8€', '12 €', '€10' vb.)
UPDATE bar_menu_items
SET price = NULLIF(regexp_replace(price_text, '[^0-9.,]', '', 'g'), '')::numeric,
    currency = CASE WHEN price_text ~ '€' THEN 'EUR'
                    WHEN price_text ~* 'tl|₺' THEN 'TRY'
                    WHEN price_text ~ '\$' THEN 'USD' END
WHERE price_text IS NOT NULL AND TRIM(price_text) <> '';
```

Ayrıştırılamayan satırlar raporlanıp elle düzeltilir:

```sql
SELECT id, name, price_text FROM bar_menu_items
WHERE TRIM(COALESCE(price_text, '')) <> '' AND price IS NULL;
```

`price_text` **silinmez** (admin paneli gösterimi için kalır). `price IS NULL` + `price_text` boş = pakete dahil demektir; "fiyat 0/NULL = konaklamaya dahil" kuralı geçerli (asla "ücretsiz" denmez).

---

## Faz 2 — Veri temizliği ve girişi (teknik iş değil, içerik işi)

### 2.1 Alerjen doldurma (en yüksek değerli tek iş)

`allergens` katalog tablosu hazır (9 alerjen: nuts, peanut, gluten, dairy, shellfish, soy, egg, sesame, fish) ama 790 `menu_items` kaydının 788'i boş. Alerji soruları misafir güvenliği açısından kritik ve şu an cevaplanamıyor.

Yöntem:

1. Script ile kategori bazlı CSV çıkar: `SELECT id, name, category, restaurant_id FROM menu_items ORDER BY restaurant_id, category`.
2. Mutfak/F&B ekibi her ürüne katalog `id`'lerinden oluşan liste işaretler (örn. `["gluten","dairy"]`).
3. Toplu güncelleme script'i CSV'yi okuyup `UPDATE menu_items SET allergens = :json WHERE id = :id` çalıştırır.
4. `room_service_items.allergens` için aynı süreç (91 satır).

Ara dönem kuralı (veri girilene kadar): boş `[]` "alerjen yok" DEĞİL "veri girilmedi" demektir. `db_agent`/GRM cevabında bu ayrım korunmalı; gerekirse system prompt'a tek satır eklenir: *"allergens '[]' ise 'alerjen bilgisi girilmemiş, personele danışın' de; 'alerjen içermez' deme."* Bu kural veri tamamlanana kadar kalır.

### 2.2 Çöp `description` temizliği

292 kayıtta description boş, kalanların çoğu "YAYLA ÇORBASI - Sıcak Büfe" gibi adın büyük harfli tekrarı. Bunlar cevaplara gürültü olarak sızıyor.

```sql
-- Adın tekrarından ibaret açıklamaları NULL'a çek
UPDATE menu_items
SET description = NULL
WHERE description IS NOT NULL
  AND UPPER(TRIM(SPLIT_PART(description, ' - ', 1))) = UPPER(TRIM(name));
```

Önce `SELECT COUNT(*)` ile aynı koşulda kaç satırın etkileneceği raporlanır; Türkçe İ/I büyük-küçük dönüşümü nedeniyle eşleşmeyenler örneklem kontrolüyle doğrulanır. Gerçek açıklama yazmak isteğe bağlı ve sonraya bırakılabilir — NULL, yanlış/gürültülü metinden iyidir.

### 2.3 `spa_services.price` eksikleri

4 kayıttan 2'sinde fiyat boş. SPA ekibinden tutarlar alınıp elle girilir. `price` kolonu metin (`varchar(50)`); tutar + para birimi tek alanda tutuluyorsa "450 TRY" formatında standartlaştırılır.

---

## Faz 3 — Çok dillilik (maliyet düşürücü)

Ürün tr/en/de/ru; ama menü adları yalnızca Türkçe, bar açıklamaları yalnızca İngilizce, event'ler "Sabah Yogası / Sunrise Yoga" biçiminde iki dili tek string'de taşıyor. Çeviri her cevapta GRM'e (LLM'e) yıkılıyor.

### 3.1 `events` dil ayrımı

```sql
ALTER TABLE events ADD COLUMN title_tr text, ADD COLUMN title_en text,
                   ADD COLUMN description_tr text, ADD COLUMN description_en text;

-- Mevcut "TR / EN" desenini bir kez ayrıştır
UPDATE events SET
  title_tr = TRIM(SPLIT_PART(title, ' / ', 1)),
  title_en = NULLIF(TRIM(SPLIT_PART(title, ' / ', 2)), ''),
  description_tr = TRIM(SPLIT_PART(description, ' / ', 1)),
  description_en = NULLIF(TRIM(SPLIT_PART(description, ' / ', 2)), '');
```

`title` kolonu geriye dönük uyumluluk için kalır (admin/eski kod). Ayrıştırma sonrası `SPLIT_PART`'ın yanlış böldüğü kayıtlar (başlıkta ' / ' geçen) elle kontrol edilir. de/ru çevirileri sonradan, event üretim sürecine eklenerek doldurulur — mevcut 200 event 12–31 Temmuz aralığında olduğundan geçmişe dönük çeviri gerekmez.

Kod tarafı: `evidence_response_formatter.py` event formatlarken misafir diline göre `title_tr`/`title_en` seçer; kolon boşsa mevcut `title`'a düşer.

### 3.2 `menu_items.name_en`

```sql
ALTER TABLE menu_items ADD COLUMN name_en text;
```

Doldurma tek seferlik toplu iştir (790 ad). İki seçenek:

- **Elle/CSV:** alerjen CSV'sine (2.1) bir kolon daha eklenir; F&B ekibi İngilizce adları da girer. Tercih edilen yol — sıfır LLM maliyeti, tek süreç.
- **Tek seferlik LLM batch:** tüm adlar tek çağrıda çevrilip insan kontrolünden geçirilir. Tek seferlik maliyet, çalışma zamanı maliyeti yerine geçer.

de/ru adları bilinçli olarak kapsam dışı: en yaygın ikinci dil İngilizce; de/ru cevaplarda GRM çeviriye devam eder. Talep artarsa aynı desenle `name_de`/`name_ru` eklenir.

Not: `MenuItem.name_en` şu an modelde `name`'i döndüren sahte property (`hotel_schema.py:56`); gerçek kolona çevrilir.

---

## Faz 4 — Şema temizliği

`hotel_ai` şemasında eski `bars`/`documents`, `backup_pre_migration` şemasında eski `documents` kopyaları var. Uygulama `search_path=public` kullandığı için şu an zararsızlar; ama gelecekte introspection/migration karışıklığı riski taşıyorlar.

1. Önce içerik son kez gözden geçirilir: `SELECT COUNT(*) FROM hotel_ai.bars;` vb.
2. Neon branch alınır (geri dönüş garantisi).
3. `DROP SCHEMA hotel_ai CASCADE; DROP SCHEMA backup_pre_migration CASCADE;`

> Dikkat: `vector` extension'ı `hotel_ai` şemasında kurulu. DROP öncesi extension'ın taşınması gerekir:
> `ALTER EXTENSION vector SET SCHEMA public;` — aksi hâlde CASCADE extension'ı da siler ve `public.documents.embedding` kolonu kırılır.

Bu faz kullanıcı onayı olmadan **uygulanmaz** (geri dönüşü branch'e bağlı yıkıcı işlem).

---

## Her faz sonu doğrulama

1. Backend restart (`venv/bin/python run.py`) — şema önbelleği yenilensin.
2. Chat endpoint'inden faz kapsamındaki örnek sorular (tr + en) sorulur, cevaplar DB verisiyle karşılaştırılır.
3. `venv/bin/python -m pytest test_*.py -q` (bilinen kırık `test_database_agent.py` hariç) — regresyon kontrolü.
4. Log'da SQL retry oranına bakılır; Faz 1 sonrası restoran sorularında retry sıfıra inmeli.

## Yapılmayacaklar

- Veritabanı motoru/sağlayıcı değişikliği — Postgres/Neon sorun değil.
- Model (LLM) yükseltme — maliyet önceliğine aykırı, kök neden veri.
- Alerjeni ayrı join tablosuna normalize etme — mevcut JSON metin alanını doldurmak aynı soruları cevaplar, admin uyumluluğunu bozmaz.
- Çalışma zamanına yeni LLM çağrısı ekleyen herhangi bir çözüm.
- `menu_templates` / `bar_menu_template*` tablolarına dokunmak — admin taslakları, bilinçli kapsam dışı.

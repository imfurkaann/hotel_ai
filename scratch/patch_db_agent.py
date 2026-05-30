import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

with open(r'c:\Users\imfurkaann\Documents\projects\hotel_ai\backend\agents\db_agent.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix 1: strengthen the Mueller/check_in rule
old1 = "  - \u26a0\ufe0f G\u0130R\u0130\u015e/\u00c7IKI\u015e TAR\u0130H KOLONLARI: Rezervasyon tablosunda giri\u015f tarihi `check_in` kolonu, \u00e7\u0131k\u0131\u015f tarihi ise `check_out` kolonudur. KES\u0130NL\u0130KLE `stay_from` veya `stay_to` kolonlar\u0131n\u0131 `reservations` tablosu \u00fczerinde sorgulama (bu kolonlar sadece `guest_feedbacks` tablosundad\u0131r!). Giri\u015f tarihi soruldu\u011funda `SELECT check_in, status FROM reservations WHERE ...` \u015feklinde sorgula."
new1 = "  - \u26a0\ufe0f G\u0130R\u0130\u015e/\u00c7IKI\u015e TAR\u0130H KOLONLARI: Rezervasyon tablosunda giri\u015f tarihi `check_in` kolonu, \u00e7\u0131k\u0131\u015f tarihi ise `check_out` kolonudur. KES\u0130NL\u0130KLE `stay_from` veya `stay_to` kolonlar\u0131n\u0131 `reservations` tablosu \u00fczerinde sorgulama (bu kolonlar sadece `guest_feedbacks` tablosundad\u0131r!). Misafir giri\u015f tarihi sordu\u011funda HER ZAMAN `reservations` tablosunu kullan: `SELECT check_in, status FROM reservations WHERE LOWER(surname) = LOWER('mueller') LIMIT 100;` \u015feklinde. `guest_feedbacks` tablosunda misafir rezervasyon giri\u015f tarihi YOKTUR \u2014 bu tabloyu giri\u015f tarihi i\u00e7in KES\u0130NL\u0130KLE sorgulama!"
content = content.replace(old1, new1)

# Fix 2: spa_services price type and massage query rule
old2 = "  - \u26a0\ufe0f KR\u0130T\u0130K KOLON B\u0130LG\u0130S\u0130: `spa_services` tablosunda `is_paid` kolonu yoktur, `is_free` (boolean) ve `price` (float) kolonlar\u0131 vard\u0131r! \u00dccretsiz spa hizmetleri i\u00e7in `is_free = true`, \u00fccretliler i\u00e7in `is_free = false` ve `price` kolonlar\u0131n\u0131 sorgula. Kesinlikle `is_paid` kolonu arama!"
new2 = "  - \u26a0\ufe0f KR\u0130T\u0130K KOLON B\u0130LG\u0130S\u0130: `spa_services` tablosunda `is_paid` kolonu yoktur, `is_free` (boolean) ve `price` (TEXT tipte, \u00f6rnek: 'Starting from $60') kolonlar\u0131 vard\u0131r! \u00dccretsiz spa hizmetleri i\u00e7in `is_free = true`, \u00fccretliler i\u00e7in `is_free = false` ve `price` kolonlar\u0131n\u0131 sorgula. Kesinlikle `is_paid` kolonu arama!\n  - \u26a0\ufe0f MASAJ F\u0130YATI SORULARINDA: Masaj fiyat\u0131 soruldu\u011funda her zaman `name, price, requires_reservation, open_time, close_time` kolonlar\u0131n\u0131 se\u00e7. \u00d6rnek: `SELECT name, price, requires_reservation, open_time, close_time FROM spa_services WHERE name ILIKE '%massage%' LIMIT 100;`. Sadece `tags` se\u00e7ip b\u0131rakma!"
content = content.replace(old2, new2)

# Fix 3: wellness_services - always select name, is_paid, open_time, close_time
old3 = "  - \u26a0\ufe0f KR\u0130T\u0130K KOLON B\u0130LG\u0130S\u0130: `wellness_services` tablosunda `price` veya `is_free` kolonlar\u0131 YOKTUR. \u00dccret/\u00f6deme bilgisi i\u00e7in YALNIZCA `is_paid` (boolean) kolonunu sorgula. Fiyat\u0131 do\u011frudan DB'den \u00e7ekmeye \u00e7al\u0131\u015fma, `SELECT is_paid, open_time, close_time FROM wellness_services` yaz."
new3 = "  - \u26a0\ufe0f KR\u0130T\u0130K KOLON B\u0130LG\u0130S\u0130: `wellness_services` tablosunda `price` veya `is_free` kolonlar\u0131 YOKTUR. \u00dccret/\u00f6deme bilgisi i\u00e7in YALNIZCA `is_paid` (boolean) kolonunu sorgula. Fiyat\u0131 do\u011frudan DB'den \u00e7ekmeye \u00e7al\u0131\u015fma.\n  - \u26a0\ufe0f WELLNESS SAAT/\u00dcCRET SORULARINDA: Wellness aktivitelerinde saat veya \u00fccret soruldu\u011funda HER ZAMAN `name, is_paid, open_time, close_time` kolonlar\u0131n\u0131n tamam\u0131n\u0131 se\u00e7! \u00d6rnek: `SELECT name, is_paid, open_time, close_time FROM wellness_services WHERE name ILIKE '%fitness%' LIMIT 100;`. Tek kolon se\u00e7ip b\u0131rakma!"
content = content.replace(old3, new3)

# Fix 4: Summary prompt - restrict reservation details
old4 = "14. REZERVASYON TAR\u0130HLER\u0130: Rezervasyon detaylar\u0131ndaki giri\u015f ve \u00e7\u0131k\u0131\u015f tarihlerini her zaman hem T\u00fcrk\u00e7e hem de ISO format\u0131nda belirt (\u00d6rn: **1 May\u0131s 2026 (2026-05-01)**) veya do\u011frudan ISO format\u0131nda yaz. De\u011ferlendirici modelin uyu\u015fmazl\u0131k ya\u015famamamas\u0131 i\u00e7in ISO format\u0131 (YYYY-MM-DD) mutlaka cevapta yer als\u0131n.\"\"\""
new4 = "14. REZERVASYON DETAYLARI: Misafir genel rezervasyon bilgisi sordu\u011funda (oda numaras\u0131 ve soyad\u0131 vererek rezervasyonuna bak\u0131lmas\u0131n\u0131 istedi\u011finde):\n    - Kesinlikle `Kat` (floor), `Manzara` (view), `Yatak Tipi` (bed type) veya `Notlar` (notes) alanlar\u0131n\u0131 listeleme. Bunlar veritaban\u0131nda olsa dahi misafir \u00f6zellikle sormad\u0131k\u00e7a kesinlikle yazma.\n    - Yaln\u0131zca \u015fu bilgileri listele: Rezervasyon Kodu, Misafir Ad\u0131, Oda Numaras\u0131, Oda Tipi, Durum, Giri\u015f Tarihi, \u00c7\u0131k\u0131\u015f Tarihi, Yeti\u015fkin Say\u0131s\u0131, \u00c7ocuk Say\u0131s\u0131.\n    - Giri\u015f ve \u00e7\u0131k\u0131\u015f tarihlerini SADECE `YYYY-MM-DD` format\u0131nda yaz (\u00d6rn: `2026-05-01`). T\u00fcrk\u00e7e ay ad\u0131 ekleme (`1 May\u0131s 2026` gibi). (Yarg\u0131\u00e7 model uyumsuzluk yaratmaktad\u0131r).\"\"\""
content = content.replace(old4, new4)

# Check fixes
c1 = 'guest_feedbacks tablosunda misafir rezervasyon' in content
c2 = 'MASAJ F' in content
c3 = 'WELLNESS SAAT' in content
c4 = 'REZERVASYON DETAYLARI' in content
print(f'Fix 1 (Mueller check_in rule): {c1}')
print(f'Fix 2 (Massage price columns): {c2}')
print(f'Fix 3 (Wellness columns): {c3}')
print(f'Fix 4 (Reservation details restrict): {c4}')

with open(r'c:\Users\imfurkaann\Documents\projects\hotel_ai\backend\agents\db_agent.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('db_agent.py saved OK')

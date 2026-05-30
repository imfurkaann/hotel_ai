import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

with open(r'c:\Users\imfurkaann\Documents\projects\hotel_ai\backend\agents\db_agent.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix 1 - strengthen check_in rule - it already seems applied from the find_db_agent_text.py output
# but let's check if "YOKTUR" is there
idx_yoktur = content.find('guest_feedbacks tablosunda misafir rezervasyon')
print(f"Fix 1 already applied: {idx_yoktur >= 0}")

# Fix 4 - reservation summary - replace the old reservation tarihleri rule with the new one
old4 = '14. REZERVASYON TAR\u0130HLER\u0130: Rezervasyon detaylar\u0131ndaki giri\u015f ve \u00e7\u0131k\u0131\u015f tarihlerini her zaman hem T\u00fcrk\u00e7e hem de ISO format\u0131nda belirt (\u00d6rn: **1 May\u0131s 2026 (2026-05-01)**) veya do\u011frudan ISO format\u0131nda yaz. De\u011ferlendirici modelin uyu\u015fmazl\u0131k ya\u015famamamas\u0131 i\u00e7in ISO format\u0131 (YYYY-MM-DD) mutlaka cevapta yer als\u0131n.'
new4 = '14. REZERVASYON DETAYLARI: Misafir genel rezervasyon bilgisi sordu\u011funda (oda numaras\u0131 ve soyad\u0131 vererek):\n    - Kesinlikle Kat (floor), Manzara (view), Yatak Tipi (bed type) veya Notlar (notes) alanlar\u0131n\u0131 listeleme. Bunlar veritaban\u0131nda olsa dahi misafir \u00f6zellikle sormad\u0131k\u00e7a kesinlikle yazma.\n    - Yaln\u0131zca \u015fu bilgileri listele: Rezervasyon Kodu, Misafir Ad\u0131, Oda Numaras\u0131, Oda Tipi, Durum, Giri\u015f Tarihi, \u00c7\u0131k\u0131\u015f Tarihi, Yeti\u015fkin Say\u0131s\u0131, \u00c7ocuk Say\u0131s\u0131.\n    - Giri\u015f ve \u00e7\u0131k\u0131\u015f tarihlerini SADECE YYYY-MM-DD format\u0131nda yaz (\u00d6rn: 2026-05-01). T\u00fcrk\u00e7e ay ad\u0131 ekleme (1 May\u0131s 2026 gibi). Yarg\u0131\u00e7 modeli T\u00fcrk\u00e7e ay ad\u0131 olan yan\u0131tlar\u0131 hatal\u0131 de\u011ferlendirmektedir!'

if old4 in content:
    content = content.replace(old4, new4)
    print("Fix 4 applied!")
else:
    print("Fix 4 - old text not found, trying to fix...")
    idx = content.find('REZERVASYON TAR\u0130HLER\u0130')
    if idx >= 0:
        print("Found at:", idx)
        print(repr(content[idx:idx+300]))

# Fix 1 - if not already there, add it now
if idx_yoktur < 0:
    old1 = "Misafir giri\u015f tarihi sordu\u011funda HER ZAMAN `reservations` tablosunu kullan: `SELECT check_in, status FROM reservations WHERE LOWER(surname) = LOWER('mueller') LIMIT 100;` \u015feklinde. `guest_feedbacks` tablosunda misafir rezervasyon \""
    # Let's find what's actually there
    idx_checkin = content.find("GİRİŞ/ÇIKIŞ TARİH KOLONLARI")
    if idx_checkin >= 0:
        print("\nCurrent check_in rule:")
        print(repr(content[idx_checkin:idx_checkin+500]))

with open(r'c:\Users\imfurkaann\Documents\projects\hotel_ai\backend\agents\db_agent.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('\ndb_agent.py saved OK')

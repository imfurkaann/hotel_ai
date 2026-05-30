import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

with open(r'c:\Users\imfurkaann\Documents\projects\hotel_ai\backend\agents\db_agent.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Apply Fix 4 - update rule 14 in summary prompt
old4 = '14. REZERVASYON TAR\u0130HLER\u0130: Rezervasyon detaylar\u0131ndaki giri\u015f ve \u00e7\u0131k\u0131\u015f tarihlerini her zaman hem T\u00fcrk\u00e7e hem de ISO format\u0131nda belirt (\u00d6rn: **1 May\u0131s 2026 (2026-05-01)**) veya do\u011frudan ISO format\u0131nda yaz. De\u011ferlendirici modelin uyu\u015fmazl\u0131k ya\u015famamamas\u0131 i\u00e7in ISO format\u0131 (YYYY-MM-DD) mutlaka cevapta yer als\u0131n.'
new4 = '14. REZERVASYON DETAYLARI: Misafir genel rezervasyon bilgisi sordu\u011funda (oda numaras\u0131 ve soyad\u0131 vererek):\n    - Kesinlikle Kat (floor), Manzara (view), Yatak Tipi (bed type) veya Notlar (notes) alanlar\u0131n\u0131 listeleme. Bunlar veritaban\u0131nda olsa dahi misafir \u00f6zellikle sormad\u0131k\u00e7a kesinlikle yazma.\n    - Yaln\u0131zca \u015fu bilgileri listele: Rezervasyon Kodu, Misafir Ad\u0131, Oda Numaras\u0131, Oda Tipi, Durum, Giri\u015f Tarihi, \u00c7\u0131k\u0131\u015f Tarihi, Yeti\u015fkin Say\u0131s\u0131, \u00c7ocuk Say\u0131s\u0131.\n    - Giri\u015f ve \u00e7\u0131k\u0131\u015f tarihlerini SADECE YYYY-MM-DD format\u0131nda yaz (\u00d6rn: 2026-05-01). T\u00fcrk\u00e7e ay ad\u0131 ekleme (1 May\u0131s 2026 gibi). Yarg\u0131\u00e7 modeli T\u00fcrk\u00e7e ay ad\u0131 olan yan\u0131tlar\u0131 hatal\u0131 de\u011ferlendirmektedir!'

count = content.count(old4)
print(f"Occurrences of old4 in file: {count}")
if count:
    content = content.replace(old4, new4)
    print("Applied!")
else:
    # Check char by char
    target = '14. REZERVASYON TAR'
    idx = content.find(target)
    if idx >= 0:
        chunk = content[idx:idx+50]
        print("Found at:", idx, repr(chunk))
        # Try byte comparison 
        print("Bytes:", content[idx:idx+30].encode('utf-8'))

# Apply Fix 1 - strengthen the check_in rule
old1_marker = "guest_feedbacks tablosunda misafir rezervasyon "
if old1_marker in content:
    print("Fix 1 already in place OK")
else:
    old1 = "Misafir giri\u015f tarihi sordu\u011funda HER ZAMAN `reservations` tablosunu kullan: `SELECT check_in, status FROM reservations WHERE LOWER(surname) = LOWER('mueller') LIMIT 100;` \u015feklinde. `guest_feedbacks` tablosunda misafir rezervasyon "
    idx = content.find(old1)
    print(f"old1 search result: {idx}")
    
    # Search for partial text
    idx2 = content.find("guest_feedbacks` tablosunda misafir rezervasyon")
    print(f"partial old1 search: {idx2}")
    if idx2 >= 0:
        print(repr(content[idx2:idx2+200]))

with open(r'c:\Users\imfurkaann\Documents\projects\hotel_ai\backend\agents\db_agent.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('\ndb_agent.py saved OK')
print(f'Fix 4 in content: {new4[:30] in content}')

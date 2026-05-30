import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

with open(r'c:\Users\imfurkaann\Documents\projects\hotel_ai\backend\agents\db_agent.py', 'r', encoding='utf-8') as f:
    content = f.read()

# The issue is that the text uses \u0130 (\u0130 = capital İ) but file has \xc4\xb0 which is UTF-8 for İ
# Let me use bytes approach to find/replace
b_content = content.encode('utf-8')

old4_b = b'14. REZERVASYON TAR\xc4\xb0HLER\xc4\xb0: Rezervasyon detaylar\xc4\xb1ndaki giri\xc5\x9f ve \xc3\xa7\xc4\xb1k\xc4\xb1\xc5\x9f tarihlerini her zaman hem T\xc3\xbcrk\xc3\xa7e hem de ISO format\xc4\xb1nda belirt (\xc3\x96rn: **1 May\xc4\xb1s 2026 (2026-05-01)**) veya do\xc4\x9frudan ISO format\xc4\xb1nda yaz. De\xc4\x9ferlendirici modelin uyu\xc5\x9fmazl\xc4\xb1k ya\xc5\x9famamamas\xc4\xb1 i\xc3\xa7in ISO format\xc4\xb1 (YYYY-MM-DD) mutlaka cevapta yer als\xc4\xb1n.'

new4_b = b'14. REZERVASYON DETAYLARI: Misafir genel rezervasyon bilgisi sordu\xc4\x9funda (oda numaras\xc4\xb1 ve soyad\xc4\xb1 vererek):\n    - Kesinlikle Kat (floor), Manzara (view), Yatak Tipi (bed type) veya Notlar (notes) alanlar\xc4\xb1n\xc4\xb1 listeleme. Bunlar veritaban\xc4\xb1nda olsa dahi misafir \xc3\xb6zellikle sormad\xc4\xb1k\xc3\xa7a kesinlikle yazma.\n    - Yaln\xc4\xb1zca \xc5\x9fu bilgileri listele: Rezervasyon Kodu, Misafir Ad\xc4\xb1, Oda Numaras\xc4\xb1, Oda Tipi, Durum, Giri\xc5\x9f Tarihi, \xc3\x87\xc4\xb1k\xc4\xb1\xc5\x9f Tarihi, Yeti\xc5\x9fkin Say\xc4\xb1s\xc4\xb1, \xc3\x87ocuk Say\xc4\xb1s\xc4\xb1.\n    - Giri\xc5\x9f ve \xc3\xa7\xc4\xb1k\xc4\xb1\xc5\x9f tarihlerini SADECE YYYY-MM-DD format\xc4\xb1nda yaz (\xc3\x96rn: 2026-05-01). T\xc3\xbcrk\xc3\xa7e ay ad\xc4\xb1 ekleme (1 May\xc4\xb1s 2026 gibi). Yarg\xc4\xb1\xc3\xa7 modeli T\xc3\xbcrk\xc3\xa7e ay ad\xc4\xb1 olan yan\xc4\xb1tlar\xc4\xb1 hatal\xc4\xb1 de\xc4\x9ferlendirmektedir!'

count = b_content.count(old4_b)
print(f"Found old4_b: {count} times")

if count:
    b_content = b_content.replace(old4_b, new4_b)
    content = b_content.decode('utf-8')
    with open(r'c:\Users\imfurkaann\Documents\projects\hotel_ai\backend\agents\db_agent.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print("Fix 4 applied and saved!")
else:
    # Print what's actually there so we can match it
    idx = b_content.find(b'14. REZERVASYON TAR')
    if idx >= 0:
        print("Found at:", idx)
        print("Bytes:", b_content[idx:idx+100])

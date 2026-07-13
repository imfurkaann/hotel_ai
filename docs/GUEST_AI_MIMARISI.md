# Hotel Guest AI — çalışma mimarisi

## Temel sözleşme

AI, bir guest-relations çalışanı gibi sıcak ve çözüm odaklı konuşur; ancak otel hakkındaki hiçbir olguyu model hafızasından üretmez. Fiyat, saat, konum, müsaitlik, içerik, alerjen, politika ve rezervasyon bilgileri yalnızca veritabanı veya otel dokümanlarından gelir. Kaynakta bulunmayan bilgi “yok” değil, “mevcut kaynakta doğrulanamadı” olarak ele alınır.

Cevap her zaman misafirin son mesajının dilindedir. Desteklenen dil sabit bir listeyle sınırlı değildir; dil algılama ISO 639-1 kodu üretir ve yanıt modeli o dilde cevap verir.

## İstek akışı

1. Oturum geçmişi alınır; bağlama bağlı kısa takip sorusu bağımsız sorguya dönüştürülür.
2. Dil algılanır.
3. Belirsizlik kapısı çalışır:
   - “Menüde ne var?” için restoran/bar/oda servisi ve gerekiyorsa öğün sorulur.
   - Kişisel öneri için grup, çocuk yaşları, zaman ve ilgi alanı toplanır.
   - Kişisel rezervasyon sorgusu için rezervasyon kodu + soyadı istenir.
4. Belirsizlik yoksa router tek ve yapılandırılmış JSON çağrısıyla intent'i ve gerekli ajanları seçer. Router da her dilde hedefli netleştirme isteyebilir.
5. Yalnızca statik intent'ler semantik önbelleğe bakar. Menü, etkinlik, tesis, rezervasyon, öneri ve web verileri önbellekten cevaplanmaz.
6. Veritabanı/doküman ajanları doğrulanmış ham kaynak parçalarını döndürür.
7. GRM tek bir model çağrısıyla kaynakları misafir dilinde kısa, doğal ve kanıta bağlı cevaba dönüştürür.

## Veritabanı kataloğu

`backend/services/hotel_data_catalog.py` otel veri alanlarının tek kaynağıdır. Intent doğrudan doğru tablo kümesine gider; model her istekte bütün veritabanını yeniden keşfetmez. Canlı kolonlar uygulama açılışında bir kez introspection ile okunup süreç ömrü boyunca önbelleğe alınır.

Erişim “varsayılan olarak kapalı”dır. Katalogda olmayan yeni tablolar otomatik olarak reddedilir. Admin, sohbet/log, taslak menü, destek talebi, geri bildirim, push aboneliği ve sipariş operasyon tabloları misafir AI'ına kapalıdır.

SQL güvenlik sınırları:

- yalnızca tek `SELECT`;
- yalnızca izinli tablolar ve gerekli kolonlar (`SELECT *` yasak);
- en fazla 100 satır;
- PostgreSQL işleminde salt-okunur mod ve 3 saniye sorgu zaman aşımı;
- dosya/sistem erişimi ve geciktirme fonksiyonları yasak;
- rezervasyonda kod + soyadı zorunlu; e-posta, telefon ve serbest notlar yasak.

## Maliyet ve hız

- Yaygın belirsiz istekler sıfır model çağrısıyla durdurulur.
- Diğer dillerde netleştirme router'ın zaten yapılan tek çağrısında üretilir.
- Dinamik istekler gereksiz semantik-cache embedding çağrısı yapmaz.
- Doküman ajanındaki ikinci cevap üretimi kaldırılmıştır; embedding + retrieval sonucu doğrudan GRM'e gider.
- DB ajanı cevap özeti üretmez; sınırlandırılmış ham satırlar doğrudan GRM'e gider.
- Şema yalnızca açılışta okunur ve intent başına ilgili tablo alt kümesi prompta eklenir.
- Router ve preprocess JSON modu kullanır; parse hatası/retry ihtimali azalır.

## Operasyon notları

Kod doğrulanmamış veriyi uydurmaz; bu nedenle veri kalitesi cevap kalitesinin üst sınırıdır. Özellikle alerjenler, eksik fiyatlar, tesis konumları ve ileri tarihli etkinlik takvimi düzenli olarak yönetim panelinden beslenmelidir. Dokümanlar değiştiğinde yeniden ingest edilmelidir.

Hızlı çevrimdışı doğrulama:

```powershell
.\venv\Scripts\python.exe -m pytest -q -p no:cacheprovider test_guest_intelligence.py test_cost_and_router_policy.py
```


# Faz Raporu — 12.12.2026

Plan: [DONUSUM_PLANI.md](DONUSUM_PLANI.md). Her faz ayrı commit; hepsi `main`'de ve push'landı. CI yeşil.

**En önemli engel:** OpenAI hesabında kredi bitti (`429 insufficient_quota`). Bu yüzden:
- Eval çalıştırılamadı. Faz 2 ve 4'ün doğruluk, maliyet ve hız etkisi **ölçülmedi**.
- **Canlı asistan da şu an cevap veremiyor.** Misafir yedek mesajı görüyor.

Kredi yüklenince ilk iş:

```
python run_evals.py live --failed-from evals/results/baseline-20261212-193745.graded.json --grade
python run_evals.py live --grade
```

## Özet

| | Önce | Sonra |
|---|---|---|
| Backend Python | ~13.000 satır | 4.176 satır (çekirdek 893) |
| Kökteki eski test/betik | 38 dosya | 0 (testler `tests/` altında, 50 test, ~2 sn) |
| Bilgi metni | 22.443 token | 19.821 token (−%12) |
| CI | kırık | yeşil (veri seti + birim testleri) |
| Doğruluk | %87,7 | ölçülmedi (kredi yok) |

---

## Faz 1 — Ölçüm aracı · `c61ea89`

**Yapılan**
- **Puanlama:** eski mimariye ait kontroller silindi: `intent`, `source`, referans sayılar, `clarification`, `missing_information`. Doğruluğu artık yargıç ölçüyor.
- **`run_evals.py`:** 322 satırdan 180 satıra indi. Eski yargıç ve ajan profilleri silindi. Yeni seçenekler eklendi:
  - `--failed-from`: yalnız son başarısız vakaları koşar.
  - `--grade`: koşu bitince puanlar.
  - `--model`: başka bir modeli dener.
- **`grade.py`:** `--against` ile iki koşuyu karşılaştırır, yeni bozulan ve yeni düzelen vakaları yazar.

**Zorluk ve çözüm**
- İlk gerçek koşuda kredi bitti. Bu sırada bir hata ortaya çıktı: sağlayıcının hata metnindeki `{ }`, günlük kaydını (loguru) çökertiyordu. Misafir yedek mesaj yerine **500 hatası** alıyordu.
  - Önce hatayı yakalayan test yazıldı.
  - Sonra hata metni biçim dizgisinden argümana taşındı.
  - Uçtan uca doğrulandı: kredi yokken sohbet artık 200 ve Türkçe yedek mesaj dönüyor.

**Daha iyi olabilir**
- `--against` karşılaştırması ekrana yazılıyor, `.graded.json` dosyasına kaydedilmiyor.

## Faz 2 — Doğruluk · `b14976a`

**Yapılan**
- **Bilgi metni (testli):**
  - Öğün menüleri artık "Main Restaurant — Lunch Menu (12:30-14:30)" başlığıyla geçiyor. Önceden "Lunch Menu" yazıyordu, hangi restorana ait belli değildi. Öğün karışmasının kökü buydu.
  - Politika belgesinin `##` başlıkları ana bölümlerle aynı düzeydeydi. Lobby Bar 02:00 ve kaydırak saatleri bu "kayıp" bölümlerdeydi. Başlıklar alt düzeye indirildi.
- **İstem:**
  - "Listede olmayan mekan için en yakın mekanları say" kuralı kaldırıldı. Uydurma konum (3 vaka) doğrudan bu kuraldan çıkıyordu.
  - Konum, sipariş kanalı ve birim (kişi başı vb.) uydurma yasağı eklendi.
  - Yemek hem menüde hem oda servisindeyse ikisi de söylenecek.
  - Genel bakışta somut örnekler verilecek.
  - Öneri isteğinde soru sormak yerine öneri yapılacak. Bu kural "tercih sor" kuralıyla çelişiyordu.

**Zorluk ve çözüm**
- Kredi olmadığı için istem değişiklikleri ölçülemedi.
  - Bilgi metni değişiklikleri birim testleriyle ve gerçek veritabanından üretilen metinle doğrulandı.
  - İstem değişiklikleri yalnız hata analizine dayanıyor.

**Risk**
- İstem kuralı bir vakayı düzeltirken başka birini bozabilir. Kredi gelince ilk koşu `--against` ile yapılmalı.

## Faz 3 — Eski sistemi silmek · `9fec24d`

**Yapılan**
- **Silinenler (~16.400 satır):**
  - 8 ajan ve kullanılmayan 9 servis
  - kökteki 33 eski test ve tanı betiği
  - kullanılmayan 20 ayar
  - `tavily-python` ve `tiktoken` paketleri
- **Taşınan:** ses servisi `backend/services/voice_service.py`'ye geçti. Arayüz kullanıyor, eski sohbet akışına bağlı değil.
- **Belge yükleme:** `ingest_documents.py` ajansız yazıldı, her belge tek satır olarak yükleniyor.
- **Belgeler:** README yeni mimariye göre yazıldı, eski raporlar `docs/archive/`'a taşındı.

**Zorluk ve çözüm**
- **Ayarlar:** ayar sınıfı tanımadığı anahtarı reddediyor. `.env`'de silinen 20 ayarın çoğu vardı, uygulama açılmazdı. `extra="ignore"` eklendi; eski `.env` ve Cloud Run değişkenleri bozulmuyor.
- **Neyin silineceği:** tahmin edilmedi, ölçüldü. Uygulama import edildi ve yüklenen modüller listelendi.
- **Doğrulama:** uygulama veritabanıyla açıldı. Sağlık kontrolü, sohbet ve ses uçları gerçek istekle denendi.

**Daha iyi olabilir**
- `openai_service.py`'de artık kullanılmayan metotlar var (vision, moderation, batch embedding).
- Redis yalnız oturum önbelleği için kullanılıyor; gerekip gerekmediği ölçülmedi.

## Faz 4 — Maliyet ve hız · `0087f89`, `fee8149`

**Yapılan**
- **İçecekler:** kategori ve bar grubu başına tek satıra indi (4.141'den 1.838 tokena).
- **Hata:** Türkçe büyük harfli ve adı tekrar eden açıklamalar ayıklanmıyordu ("ETLİ …"). `İ` küçültülünce `i̇` olduğu için karşılaştırma tutmuyordu. Aksanları yok sayan karşılaştırma eklendi.
- **Hız (kod incelemesinde bulundu):** bilgi önbelleği 5 dakikada bir doluyordu. O an gelen misafir 15 tablonun sırayla okunmasını (~1,7 sn) bekliyordu, aynı anda gelenler de ayrı ayrı yüklüyordu. Artık eski kopya hemen sunuluyor ve tek bir arka plan görevi yeniliyor. Yenileme hata verirse eski kopya kalıyor.

**Yapılamayan (kredi gerekiyor)**
- daha ucuz model karşılaştırması
- önbellek isabet oranı
- akışta ilk token süresi

## Faz 5 — Üretime hazırlık · `9cdbdaa`

**Yapılan**
- **Veri kontrolleri:** `data_issues` her bilgi yüklemesinde günlüğe yazıyor. Otel için liste: `python -m scripts.data_report`. Bugünkü sonuç: ileri tarihli etkinlik yok, 4 çöp ürün adı var.
- **CI:** düzeltildi. Bağımlılıklar kuruluyor, veri seti senkron mu bakılıyor, tüm `tests/` çalışıyor. GitHub'da yeşil.
- **Salt okunur rol betiği:** yeni çekirdeğe göre düzeltildi. `documents` eklendi; rezervasyonda yalnız sorgu kolonları açık, telefon ve e-posta kapalı. Bir test, betikteki tablolarla kodun okuduğu tabloları aynı tutuyor.

**Zorluk ve çözüm**
- CI adımı benim Faz 3 hatamı yakaladı. Silinen `scratch_test_questions.json`, değerlendirme setini üreten betiğin kaynağıymış. Dosya `evals/legacy_factual_questions.json` olarak geri geldi; set birebir aynı üretiliyor.
- Eski CI, Faz 1'de taşınan dosyayı çağırdığı için kırıktı. Son iki push'ta kırmızıydı.

**Yapılmayan**
- **Haftalık gerçek mesaj örneklemi:** kod değil, süreç.
- **Eval CI'da yok:** ücretli olduğu için. Önerim: elle ya da haftada bir.

---

## Mimari için öneriler (ölçüm sonrası)

1. **İki bağlantı:** okuma (bilgi + rezervasyon) salt okunur rolle, yazma (oturum) uygulama kullanıcısıyla. Betik hazır; ikinci bir `DATABASE_URL` ayarı gerekir.
2. **API hata bayrağı:** sohbet ucu hata olduğunu (`error`) yanıtta göstermiyor, çünkü `response_model` bu alanı atıyor. Arayüz hatayı normal cevaptan ayıramıyor.
3. **Tek sorguda yükleme:** 15 tablo şimdi 15 ayrı gidiş-dönüşle okunuyor. Arka plan yenilemesi bunu misafirden gizliyor; açılış süresi için yine de kısaltılabilir.
4. **Menü boyutu:** bilgi metninin yarısı (10.700 token) yemek menüleri. İstem sınırına yaklaşırsa kahvaltı menüsü özetlenebilir.

## Devam noktası (12.12.2026, tam ölçüm sonrası)

**Tam ölçüm (310 vaka, 23:29'da koşuldu):** **%88,1** (273/310). Önceki %87,7. Hedef %90.

| Grup | Önce | Sonra |
|---|---|---|
| Bilgi | %89,2 | %88,3 |
| Belirsiz | %86,7 | %73,3 |
| Çok turlu | %80,0 | %83,3 |
| Çok dilli | %78,0 | **%96,0** |
| Yetenek / güvenlik | %100 | %100 |

Tur maliyeti 0,00026 $, gecikme p50 2,2 sn / p95 3,3 sn.

**Bozulan 26 vakanın nedenleri**
- **Koşu saati:** bu koşu 23:29'da, önceki 19:37'de yapıldı. "Bu akşam", "nerede yiyelim", "aktivite öner" soruları (AMB) geceye göre puanlandı. İki koşu bu grupta birebir karşılaştırılamaz.
- **Kahvaltı saati çelişkisi:** politika belgesindeki 10:30, menüdeki 11:00 ile birlikte söylendi. Düzeltildi (5/5 doğru), tam ölçümde henüz görülmedi.
- **"Ücretsiz" uydurması:** ekstra yastık/havlu için fiyat yokken "ücretsiz" dendi (FACT-091, TURN-025). Açık.
- **Gece yemeği:** 23:00 sonrası gece çorbası ve hamburger atlanıyor (AMB-025, 026, 029). Açık.
- **Sona ermiş aktivite öneriliyor** (AMB-022, 023, 024). Açık.

**Harcama:** bugün eval ~2,1 $. Kalan kredi tahminen ~3 $; kesin rakam OpenAI panelinde.

**Sıradaki adımlar**
1. Eval'e sabit saat ekle (kredisiz). Saat sabit olmadan koşular karşılaştırılamıyor.
2. Üç açık hatayı düzelt, yalnız başarısızlarla ölç:
   `python run_evals.py live --grade --failed-from evals/results/run-20261212-232926.graded.json` (~0,25 $)
3. Kredisiz işler: belge yükleme (klasördeki her dosya, PDF/Word), hava durumu toplayıcısı, salt okunur bağlantı.

## Faz 6 sonrası ölçüm (13.12.2026)

Aynı 37 hatalı vaka, sabit saat (2026-12-12 23:29), web araması kapalı:

| Koşu | Doğru | Not |
|---|---|---|
| Yalnız terra | 27/37 | pahalı olduğu için kullanılmıyor |
| Luna + terra devri | 23/37 | 42 turda 27 devir |
| Yalnız luna | 18/37 ve 14/37 | iki koşu |
| Luna + `escalate` (düşünme) | 12/37 | hiç devir olmadı |

- Aynı yapının iki koşusu 18 ve 14 verdi: bu küçük kümede dalgalanma ±4. 12 ile 14 arasındaki fark anlamlı sayılmaz.
- Düşünme yolu bu vakalarda hiç çalışmadı; doğruluk katkısı **ölçülmedi**. Eval'de plan yapma türü soru yok.
- Terra bu vakalarda belirgin daha iyi; fiyat nedeniyle bırakıldı.
- Faz 6'dan sonra 310 vakalık tam ölçüm yapılmadı.

**Sıradaki:** eval'e plan/kısıt soruları eklemek; `.env`'ye `WEATHER_CONTACT`; güvenilir site listesi (`WEB_SEARCH_DOMAINS`); tam ölçüm (~1,85 $).

## Canlıya hazırlık (13.12.2026)

Yapılanlar: yarıda kesilen uzun cevap (sınır 900 → 4000 token), Faz 2'nin üç hatası, klasörden belge yükleme (txt, md, pdf, docx), isteğe bağlı salt okunur bağlantı, yönetici anahtarı, hız sınırı, hata detayının gizlenmesi. Canlı ayarları README "Canlıya alma" bölümünde.

Aynı 37 hatalı vaka: **19/37** (önceki koşular 12–18). Ölçümden sonra gece yemeği kuralı bir kez daha sıkılaştırıldı, yeniden ölçülmedi.

**Veri çelişkisi:** Snack Restaurant "gece" menüsünde cheeseburger ve köfte ekmek var; saat bilgisi yalnız hamburger, patates (23:00–24:00) ve çorba (23:00–01:00) diyor. Ayrıca Snack Restaurant saati 11:00–17:00 görünüyor.

**Canlıya çıkmadan:** 310 vakalık tam ölçüm (~1,85 $) yapılmadı.

## Otelden gerekenler (değişmedi)

- güncel etkinlik programı
- alerjen verisi
- Lobby Bar'ın `bars` tablosuna girilmesi
- **OpenAI kredisi**

# Hotel AI — Yanıt Kalitesi ve Agentic Yapı Geliştirme Raporu

*Tarih: 2026-07-12 · Kapsam: `backend/` altındaki orchestrator, router, DB/Doc/GRM agent'ları, semantik cache, dil algılama ve oturum servisleri*

---

## Özet

Sistem mimari olarak doğru bir fikre dayanıyor (router → uzman agent'lar → sentezleyici GRM), fakat yanıt kalitesini düşüren üç yapısal kök neden var:

1. **Bağlam (context) boru hattın en kritik noktalarına ulaşmıyor.** Router ve Database Agent, konuşma geçmişini hiç görmüyor. "Bu yemeklerden bana bir tabak hazırla" gibi takip soruları bu yüzden başarısız oluyor.
2. **Zaman farkındalığı yok.** Sistem "şu an saat kaç, hangi öğün aktif, hangi tesis açık" bilgisine sahip değil. Saat 11:00'de sorulan "yemek menüsü" sorusunun öğle menüsü anlamına geldiğini çıkaramıyor.
3. **Bilgi, veritabanı yerine prompt'lara gömülmüş.** Wi-Fi şifresi, spa saatleri, iptal politikası, hatta belirli misafirlere (Johnson/Chen) özel hazır cevaplar prompt içinde hardcoded. Bu, testleri geçirmek için eklenmiş yamalar; gerçek veride her değişiklikte yanlış cevap üretecek.

Aşağıda sorunlar önem sırasıyla, dosya/satır referanslı ve somut çözüm önerileriyle listelenmiştir.

---

## 1. KRİTİK: Bağlam takip sorularında kayboluyor

### 1.1 Router konuşma geçmişini görmüyor
`chat_orchestrator.py:153-156` — Router'a yalnızca `message` ve `has_image` gidiyor:

```python
router_task = self.router.run({
    "message": message,
    "has_image": has_image,
})
```

"Bu yemeklerden bana bir tabak hazırla" mesajı tek başına geldiğinde router bunun bir restoran/menü takip sorusu olduğunu bilemez; `general_question`'a düşer ve yanlış tablolara yönlenir.

### 1.2 Database Agent geçmişi alıyor ama HİÇ kullanmıyor
`db_agent.py:91-93` — `execute()` metodu `conversation_history` parametresini kabul ediyor, fakat gövdede bu değişkene hiçbir yerde başvurulmuyor. Ne SQL üretimine (`_generate_sql`) ne de özet üretimine (`_generate_summary`) geçmiş dahil ediliyor. Yani bir önceki turda gösterilen menü, SQL yazan LLM için tamamen görünmez.

### 1.3 Sorgu yeniden yazma (query rewriting) adımı yok
Endüstri standardı çözüm: agent'lara gitmeden önce, geçmişe bakarak takip sorusunu **bağımsız (standalone) bir soruya çevirmek**. Örnek:

> Geçmiş: "Öğle menüsünde neler var?" → (menü listelendi)
> Yeni mesaj: "Bunlardan bana bir tabak hazırla"
> Yeniden yazılmış: "Ana restoran öğle menüsündeki [çorba/salata/ana yemek/tatlı] seçeneklerinden dengeli bir tabak öner"

**Öneri (uygulama sırası):**
1. Router çağrısından **önce** ucuz bir "condense question" adımı ekleyin (gpt-4o-mini, ~50 token): girdi = son 4-6 mesaj + yeni mesaj, çıktı = bağımsız soru. Mesaj zaten bağımsızsa aynen geçsin (LLM'e "değiştirme gerekmiyorsa aynen döndür" talimatı verin).
2. Yeniden yazılmış soruyu router'a, DB agent'a, doc agent'a ve semantik cache aramasına verin; orijinal mesajı ise GRM'e verin (üslup için).
3. `db_agent._generate_sql`'e son 2-3 mesajlık geçmişi de ekleyin — özellikle bir önceki asistan cevabında geçen menü/ürün adları SQL filtresi kurmak için gerekli.

### 1.4 Bağlam penceresi çok dar
`settings.py:98` — `MAX_HISTORY_MESSAGES: int = 2`. Bu, yalnızca *tek bir* soru-cevap çifti demek. GRM zaten `context[-3:]` kullanıyor (`grm_agent.py:418`), yani ayar fiilen tek tura indirgenmiş. Menü listelendikten sonra araya bir "teşekkürler" girse bağlam tamamen kaybolur.

**Öneri:** `MAX_HISTORY_MESSAGES`'ı 8-10'a çıkarın. Token maliyeti endişesi varsa uzun geçmişi özetleyen bir "rolling summary" tutun (oturum metadata'sına yazılabilir). Ayrıca `grm_agent.py`'de geçmiş **iki kez** ekleniyor (hem `messages` dizisine hem `history_str` olarak user prompt'a — satır 417-419 ve 434-459); birini kaldırın.

### 1.5 Oturum kimliği ve misafir profili kullanılmıyor
`ChatSession.guest_id` var ama hiç doldurulmuyor. Misafir "odam 512" dediğinde bu bilgi bir sonraki soruda hatırlanmıyor.

**Öneri:** Oturum bazlı hafif bir "slot memory" tutun (Redis'te zaten oturum cache'i var): `room_number`, `surname`, `language`, `dietary_preferences` gibi alanlar. Her turda çıkarım yapan ayrı bir çağrıya gerek yok — router/condense adımına "mesajda oda no/soyadı geçiyorsa çıkar" görevi eklenebilir. Bu profil GRM ve DB agent prompt'larına enjekte edilir; "guest relation çalışanı" hissini asıl yaratan şey budur ("Sayın Mueller, 315 numaralı odanız için...").

---

## 2. KRİTİK: Zaman farkındalığı yok

Sizin verdiğiniz örnek tam bu eksikliği gösteriyor: saat 11:00'de "yemek menüsü" → öğle menüsü kastedilir.

- Orchestrator ve GRM prompt'larında **saat bilgisi hiç yok**.
- DB agent yalnızca `date.today()` alıyor (`db_agent.py:538-539`) — saat yok, üstelik `date.today()` sunucunun sistem saatini kullanıyor; Cloud Run'da bu UTC'dir, otel saat diliminden 3 saat geri kalır. **Tarih bile gece yarısı-03:00 arası yanlış olur.**

**Öneri:**
1. `settings.py`'a `HOTEL_TIMEZONE = "Europe/Istanbul"` ekleyin; her yerde `datetime.now(ZoneInfo(settings.HOTEL_TIMEZONE))` kullanın.
2. Orchestrator'da tek noktada bir `temporal_context` üretin ve router + DB agent + GRM'e geçirin:
   ```
   Şu an: 2026-07-12 Cumartesi 11:05 (otel yerel saati)
   Aktif/yaklaşan öğün: Öğle yemeği (12:00-14:30, Main Restaurant) — 55 dk sonra başlıyor
   Kahvaltı: sona erdi (07:00-10:30)
   ```
3. Öğün pencereleri, restoran/tesis çalışma saatleri zaten DB'de; uygulama açılışında (schema cache gibi) bir kez yükleyip bellekte tutun. Bu sayede GRM "yemek menüsü" sorusuna "Kahvaltı servisimiz sona erdi; öğle menümüz 12:00'de Ana Restoran'da başlıyor, işte menü…" diyebilir.
4. GRM kurallarına ekleyin: *"Misafir saat belirtmeden öğün/menü/tesis sorarsa, şu anki saate göre aktif veya en yakın seçeneği varsayılan al ve bunu belirt; kapanmış bir tesisi önerme, kapanış saatine az kaldıysa uyar."* Bu tek kural, "guest relation" kalitesini gözle görülür artırır (örn. 17:45'te spa soran misafire "18:00'de kapanıyor, yarın için rezervasyon alabilirim" demek).

---

## 3. YÜKSEK: Prompt'lara gömülü veriler ve test yamaları

### 3.1 Misafire özel hardcoded cevaplar
`grm_agent.py:280-294` — "Johnson/204" ve "Chen/512" için kelimesi kelimesine hazır cevaplar döndürülüyor (`Custom logic for ... IDs 25 & 34 to match expected formats exactly`). Bu, test setine aşırı uyum (overfitting); gerçek misafirlerde ölü kod, test verisi değişince yanlış cevap. **Kaldırılmalı**, yerine GRM formatting kuralı yeterli.

### 3.2 Prompt içinde tutulan operasyonel veriler
- Wi-Fi adı/şifresi: `grm_agent.py:74` ve `db_agent.py:664` (iki ayrı yerde!)
- Spa/hamam/sauna saat ve fiyatları "Sabit Bilgiler" olarak: `db_agent.py:470-474`
- İptal politikası çelişki çözümü ("dokümandaki 7 gün kuralını yok say"): `grm_agent.py:73`
- Çamaşırhane fiyat ifadesi, tatlı/içecek ayrımı vb. onlarca mikro kural

Bunlar DB'de güncellenen her değerde prompt'la çelişecek. İptal politikası maddesi asıl sorunu gizliyor: **DB ile doküman deposu birbiriyle çelişiyor.** Doğru çözüm prompt'ta "yok say" demek değil, eski dokümanı güncellemek/yeniden ingest etmek ve GRM'e genel bir öncelik kuralı vermek ("yapısal DB verisi ile doküman çelişirse DB esas alınır").

**Öneri:** Prompt'larda yalnızca *davranış* kuralları kalsın; *veri* (saatler, fiyatlar, Wi-Fi, politikalar) her zaman DB/dokümandan gelsin. Sık sorulan sabit bilgiler için `hotel_info` benzeri tek bir "facts" tablosu + açılışta belleğe yükleme yeterli.

### 3.3 Anahtar kelimeyle tablo seçimi ölçeklenmiyor
`db_agent.py:303-328` — tablo seçimi için yemek adlarına kadar inen dev keyword listeleri var ("burrata", "scallops", "tiramisu"…). Menüye yeni bir yemek eklendiğinde listede olmadığı için tablo seçilemeyebilir. Ayrıca `_create_system_prompt` neredeyse tüm intent'lerde 100+ satır kural içeriyor.

**Öneri (kademeli):**
- Kısa vade: intent → tablo eşlemesini koruyun, keyword listelerinden *ürün adlarını* çıkarın; menü sorularında ilgili tabloları her zaman dahil edin (şema zaten kompakt, birkaç tablo fazlası maliyeti çok az artırır).
- Orta vade: NL-to-SQL yerine **function calling ile parametrik sorgu araçları** tanımlayın: `search_menu(restaurant?, category?, query?, vegetarian?)`, `get_reservation(room, surname)`, `get_facility_hours(name)`, `list_events(date)` gibi 8-10 araç. LLM SQL yazmaz, parametre doldurur → güvenlik validasyonu, ILIKE/tire/case kuralları, kolon adı halüsinasyonları (bugünkü kuralların yarısı bunlara yama) tamamen ortadan kalkar.

---

## 4. YÜKSEK: Agentic yapının kendisi — tek atış, döngü yok, eylem yok

Mevcut akış: router bir kez karar verir → agent'lar bir kez paralel çalışır → GRM sentezler. Gerçek bir guest relation görevlisi gibi davranmak için eksik olanlar:

1. **Araç döngüsü (tool loop) yok.** DB'den boş sonuç dönerse sistem "bulunamadı, resepsiyona danışın" diyor (`db_agent.py:648`). Bir görevli önce farklı biçimde arar, sonra alternatif önerir. Function-calling mimarisine geçilirse model kendi kendine "sonuç boş → filtresiz kategori araması yap → yine yoksa en yakın alternatifi öner" döngüsünü kurabilir (2-3 iterasyon limiti ile).
2. **Eylem yeteneği yok.** `room_service_orders` ve `guest_support_requests` tabloları var ama yazma yolu yok. "Bana bir tabak hazırla", "odama 2 havlu gönderin", "masaj rezervasyonu yap" taleplerinde sistem yalnızca bilgi veriyor. Onay akışıyla (`"Siparişinizi onaylıyor musunuz?"` → `create_room_service_order(...)`) sipariş/talep oluşturma en yüksek değerli özellik. Şikayetler de (`complaint` intent'i) şu an sadece GRM'in tatlı diliyle karşılanıyor — `guest_support_requests`'e kayıt açılmalı ki personel görsün.
3. **İnsana devir (human handoff) yok.** İki SQL denemesi de başarısız olduğunda veya şikayet ciddi olduğunda kayıt açıp "Misafir ilişkileri ekibimize ilettim, X dakika içinde dönüş yapılacak" demek, "resepsiyona başvurun"dan çok daha iyi bir deneyim.

**Önerilen hedef mimari** (mevcut yapıdan evrimsel geçiş):

```
Mesaj → (condense + dil + cache paralel) → Tek "Concierge" agent (function calling)
         Araçlar: search_menu, get_hours, get_reservation, search_documents,
                  create_order, create_support_request, web_search, current_time
         → Döngü (max 3 tur) → Yanıt (GRM üslup kuralları system prompt'ta)
```

Router + GRM ikilisi tek bir tool-calling agent'ta birleşir; intent sınıflandırma LLM çağrısı ve DB özet çağrısı ortadan kalkar (aşağıdaki gecikme analizine bakın). Vision ve web ayrı araç olarak kalır.

---

## 5. ORTA: Gecikme ve maliyet — zincirde gereksiz LLM çağrıları

Tipik bir menü sorusu bugün şu zinciri yürütüyor:

| # | Çağrı | Nerede |
|---|-------|--------|
| 1 | Embedding (cache araması) | `cache_service.py:42` |
| 2 | Dil algılama (heuristik tutmazsa LLM) | `language_detector.py:140` |
| 3 | Router intent sınıflandırma | `router_agent.py:158` |
| 4 | SQL üretimi | `db_agent.py:560` |
| 5 | DB özeti (Türkçe) | `db_agent.py:685` |
| 6 | GRM sentezi | `grm_agent.py:470` |

- **5. çağrı gereksiz:** `needs_grm` koşulu (`chat_orchestrator.py:317-324`) `database` yanıtı varsa *her zaman* GRM'i çalıştırıyor; yani "GRM'i atla" optimizasyonu DB/doc sorguları için ölü kod. DB agent'ın kendi LLM özeti üretmesine gerek yok — GRM'e **ham satırları** verin (şu an GRM yalnızca `data_summary` görüyor, ham veri kaybolduğu için detay soruları cevaplanamıyor ve iki model art arda "yorum yorumu" yapıyor; halüsinasyon riskini artıran da bu).
- **DB özeti her zaman Türkçe** (`db_agent.py:653-672` sistem prompt'u Türkçe yanıt istiyor). GRM atlanırsa/bozulursa İngilizce konuşan misafire Türkçe cevap gider. Ham veri + tek GRM sentezi bu sorunu da çözer.
- Semantik cache araması tüm cache tablosunu Python'a çekip numpy ile tek tek kıyaslıyor (`cache_service.py:46-84`). Kayıt sayısı büyüyünce her istekte doğrusal maliyet. **pgvector** eklenip `ORDER BY embedding <=> query LIMIT 1` ile tek sorguda yapılmalı (Neon destekliyor). Doc agent'taki semantik arama için de aynısı geçerli.
- Cache, dil algılamadan **önce** kontrol ediliyor; embedding'ler diller arası benzerlik taşıyabildiği için nadir de olsa misafire yanlış dilde cache cevabı dönebilir. Cache anahtarına dil ekleyin. Ayrıca bağlama bağımlı mesajlar ("peki fiyatı?", "bunlardan bir tabak") cache'e takılmamalı — condense adımından çıkan *bağımsız* soru cache anahtarı olursa bu sorun da kendiliğinden çözülür.

---

## 6. ORTA: Tutarlılık ve küçük hatalar

1. **Almanca/Rusça selamlama fast path'i Türkçeye düşüyor** — `chat_orchestrator.py:201` `greetings.get(detected_language, greetings["tr"])`: "Hallo" diyen Alman misafir Türkçe karşılanır. Fast path sözlüğüne de/ru ekleyin (GRM'deki `greetings_map`'te zaten var).
2. **Öneriler (suggestions) her zaman Türkçe ve çoğu zaman alakasız** — `grm_agent.py:487-516` `_generate_suggestions` haritasındaki `hotel_policy`, `menu_food` anahtarları router'ın ürettiği intent adlarıyla (`policy_question`, `restaurant_query`) eşleşmiyor → neredeyse her zaman default üçlü dönüyor; üstelik dil parametresi yok. Intent adlarını eşitleyin ve dil bazlı sözlük kullanın. Daha iyisi: GRM yanıtının sonuna yapılandırılmış çıktıyla 2-3 bağlamsal öneri ürettirin (aynı çağrıda, JSON alanı olarak) — "öğle menüsü" cevabından sonra "Tatlılarımızı görmek ister misiniz?" gibi gerçek bağlamlı öneriler misafir deneyimini belirgin iyileştirir.
3. **Hata mesajları tek dil** — `chat_orchestrator.py:460-463` genel hata her zaman Türkçe. `language_detector.get_error_message()` zaten var, kullanılmıyor.
4. **Streaming ve normal yol ~300 satır kopya** — `process_message` ve `process_message_stream` neredeyse aynı; düzeltmeler hep tek tarafa yapılıp diğeri unutulma riski taşıyor (şimdiden ayrıştılar: stream tarafı her zaman GRM kullanıyor, cache suggestions'ları farklı). Ortak hazırlık aşamasını tek fonksiyona çıkarın.
5. **GRM temperature 0.8 + katı veri kuralları çelişkisi** — `grm_agent.py:472` yüksek sıcaklık, fiyat/saat gibi kesin bilgilerde sapma riskini artırıyor. 0.4-0.5 önerilir; sıcaklık üslup çeşitliliği için değil, halüsinasyon pahasına çalışıyor şu an.
6. **`_generate_suggestions`/karşılama metinlerinde `import random` fonksiyon içinde** ve tekrar tekrar — kozmetik ama derli toplu değil.
7. **Router hızlı-yol yanlış pozitifleri** — `router_agent.py:122-140`: "iyi akşamlar, restoran açık mı" gibi selamla başlayan kısa sorular soru kelimesi listesine takılmazsa greeting sayılabilir (örn. "menü?" içermiyor). Soru işareti kontrolü ekleyin (`"?" in message`).
8. **`hybrid_query` ve `policy_question` intent'leri `route_to=["db","doc"]` üretiyor ama `DYNAMIC_INTENTS`'te `policy_question` yok** — politika cevapları cache'leniyor, sorun değil; fakat `general_question` da `db`+`doc` çalıştırıyor ve cache'leniyor; DB'den gelen dinamik veri (etkinlik vb.) içerirse 1 saat bayat kalabilir. Cache kararını intent yerine "cevap dinamik veri içeriyor mu" (DB agent çalıştı mı) üzerinden verin.

---

## 7. Ölçüm ve sürekli iyileştirme (şu an kör uçuş)

"Yanıtlar bazen memnun etmiyor" şikayetini sistematik çözmek için:

1. **Golden test seti**: `scratch_test_questions.json` ve `test_full_simulation.py` zaten var — bunları çok turlu senaryolarla genişletin (özellikle takip soruları: menü → tabak hazırla, oda no ver → sonraki soruda hatırla, saat bazlı sorular). Her PR'da otomatik koşacak şekilde CI'a bağlayın.
2. **LLM-as-judge değerlendirme**: her golden cevap için "doğruluk / bağlam kullanımı / üslup / dil doğruluğu" puanlayan bir değerlendirici; iyileştirmelerin gerçekten iyileştirdiğini sayıyla görürsünüz.
3. **Üretimde geri bildirim**: mesaj metadata'sı zaten var; yanıt altına 👍/👎 ekleyip `messages.meta_data`'ya yazın. 👎 alan konuşmalar haftalık gözden geçirme listesine düşsün.
4. **İzleme (tracing)**: `agent_logs` tablosu iyi bir başlangıç; Langfuse/LangSmith gibi bir araçla tur bazında prompt+cevap+gecikme izlemek, "hangi adım kötü cevabın kaynağı" sorusunu dakikalar içinde cevaplatır.

---

## Önerilen yol haritası

| Faz | İş | Etki | Efor |
|-----|----|------|------|
| 1 | Condense/query-rewrite adımı + router ve DB agent'a bağlam | Takip soruları çalışır (ana şikayet) | 1-2 gün |
| 1 | Saat dilimli `temporal_context` (saat + öğün pencereleri) tüm prompt'lara | "Saat 11'de menü = öğle" senaryosu çalışır | 1 gün |
| 1 | Johnson/Chen hardcode'ları ve prompt'taki veri sabitlerinin temizliği | Yanlış cevap riskleri kalkar | 0.5 gün |
| 1 | `MAX_HISTORY_MESSAGES` 8-10, GRM'de çift geçmiş düzeltmesi, de/ru selamlama, dil bazlı hata/öneri metinleri | Tutarlılık | 0.5 gün |
| 2 | DB agent LLM özetini kaldırıp GRM'e ham veri verme | −1 LLM çağrısı, daha zengin cevap | 1 gün |
| 2 | pgvector'a geçiş (cache + doc arama), dil-farkındalıklı cache anahtarı | Ölçeklenebilir gecikme | 1-2 gün |
| 2 | Oturum bazlı misafir profili (oda no, soyad, dil, tercihler) | Kişiselleştirme | 1-2 gün |
| 3 | Function-calling "Concierge" mimarisine geçiş (NL-to-SQL yerine parametrik araçlar, araç döngüsü) | Kural yamalarının çoğu silinir, doğruluk artar | 1-2 hafta |
| 3 | Eylemler: oda servisi siparişi, destek talebi, insana devir (onay akışıyla) | Bilgi botundan gerçek görevliye | 1 hafta |
| 3 | Golden set + LLM-judge + 👍/👎 + tracing | Sürekli iyileştirme döngüsü | 3-4 gün |

Faz 1 tek başına, şikayet edilen iki senaryoyu (saat bağlamı ve takip soruları) çözer ve düşük risklidir; mevcut mimariye dokunmaz, yalnızca boru hattına bir adım ekler ve prompt'ları temizler.

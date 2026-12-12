# DB Erişim ve Entegrasyon Raporu

**Tarih:** 2026-07-12 · **Veritabanı:** Neon Postgres (canlı) · **Kapsam:** AI agent'larının DB entegrasyonu güncellemesi sonrası erişim durumu

---

## 1. Yapılan Güncellemeler (Özet)

| Alan | Önce | Sonra |
|---|---|---|
| `bars` + `bar_menu_items` (7 bar, 413 ürün) | Erişim yok, "boş tablo" sanılıyordu | Tam erişim; bar_query intent'i bar tablolarına gidiyor |
| `menu_items` (1.110 satır, TÜM restoranlar) | "Sadece a-la-carte dolu" varsayımı + ana/snack restoran sorgularında menü tabloları **bilinçli budanıyordu** (asıl şikâyetin kök nedeni) | Budama kaldırıldı; öğün bazlı restaurant_id eşlemesi eklendi (kahvaltı/öğle/akşam) |
| `nearby_guide_items` (eczane, market, taksi, ATM...) | Erişim yok; router web aramasına gönderiyordu | Tam erişim; router artık DB'ye yönlendiriyor |
| `allergens`, `room_service_categories` | Erişim yok | Erişilebilir |
| Tam menü soruları | Ham satır listesi (token israfı) | Kategori özeti sorgusu (`GROUP BY category` + 4 örnek) + uygulamadaki menü sayfasına yönlendirme |
| GRM davranışı | Kapalı tesiste soru cevapsız kalabiliyordu | "Önce soruya cevap" kuralı: kapalı olsa bile içerik verilir, kapalılık sonda kısa not; sorulmayana yorum eklenmez |
| Fiyat sunumu | Her şey "$", 0 fiyat riskli | Verideki para birimi aynen (bar: `8€`), price=0 → "konaklamanıza dahildir" |
| Saat farkındalığı | Sadece restoran saatleri; gece yarısını aşan pencereler yanlış | Barlar dahil 15 servis penceresi; 21:00–05:00 gibi gece pencereleri doğru hesaplanıyor |

Değişen dosyalar: `backend/agents/db_agent.py`, `backend/agents/grm_agent.py`, `backend/agents/router_agent.py`, `backend/utils/temporal_context.py`

Maliyet notu: Ek LLM çağrısı eklenmedi; tam menü sorularında kategori özeti sayesinde GRM'e giden token miktarı belirgin azaldı.

---

## 2. AI'ın ERİŞEMEDİĞİ Alanlar (bilinçli olarak kapalı)

| Tablo | Neden |
|---|---|
| `admin_users`, `admin_roles`, `admin_role_pages` | Yönetici hesap/yetki verisi — güvenlik |
| `chat_sessions`, `messages`, `semantic_cache`, `agent_logs` | Sistem içi sohbet/log verisi |
| `push_subscriptions` | Cihaz aboneliği (PII) |
| `menu_item_images` | Binary görsel verisi (zaten 0 satır) |
| `menu_templates`, `menu_template_items`, `bar_menu_templates`, `bar_menu_template_items` | Admin taslak kopyaları; test/çöp kayıt içeriyor ("gg", "test", "Men�"). Canlı menü `menu_items`/`bar_menu_items`'tadır |
| `content_translations` (522 satır, tr/de/ru) | UI çeviri metadatası; GRM cevabı zaten misafirin dilinde üretiyor. İleride DB içeriklerini kaynak dilden çevirmek yerine buradan okumak token tasarrufu sağlayabilir (opsiyonel iyileştirme) |

## 3. AI'ın Erişip de OKUYAMADIĞI / Eksik Kalan Durumlar (veri kaynaklı)

Bunlar kod değil **veri** sorunları — AI sorguyu doğru yazsa bile cevap üretilemez:

1. **`documents` tablosu BOŞ (0 satır).** `policy_question` ve özellikle `package_info` (all-inclusive kapsamı) intent'leri doküman agent'ına gidiyor ama okunacak doküman yok. Politika soruları şu an yalnızca `hotel_info.cancellation_policy` tek cümlesine dayanıyor. → Otel politika/paket dokümanlarının ingest edilmesi gerekiyor (`ingest_documents.py`).
2. **Menü fiyatları tamamen 0.** `menu_items`'ta 1.110 kaydın tamamında `price = 0` (a-la-carte dahil). "Dahildir" olarak sunuluyor; ancak a-la-carte'ta gerçekten ücretli ürün varsa AI bunu bilemez.
3. **Alerjen verisi girilmemiş.** 1.110 menü kaydından yalnızca 2'sinde alerjen bilgisi var. "Bu yemekte gluten var mı?" sorusuna güvenilir cevap **verilemez** (AI veri yok diyecektir — uydurmaz).
4. **Bar ürünlerinin %52'sinde fiyat yok** (`price_text` boş — 217/413). Boş olanlar "dahil" varsayılıyor; ücretliyse yanlış anlaşılabilir.
5. **`wellness_services`'ta tutar yok.** Ücretli aktivitelerde (Aqua Spinning, Kangoo Jump, Aqua Trampoline) sadece `is_paid=true` var; "kaç para?" sorusuna tutar verilemez.
6. **`spa_services.price` serbest metin** ("Starting from $60") — masaj türü bazında fiyat listesi yok.
7. **Konum bilgisi yok.** `bars` ve `restaurants` tablolarında konum kolonu yok; "Marin Bar nerede?" sorusuna DB'den cevap çıkmaz (yalnızca açıklama metnindeki ipuçları var).
8. **`events` verisi 31 Temmuz 2026'da bitiyor** (aralık: 2026-07-12 → 2026-07-31). Ağustos etkinlik sorularında sonuç 0 döner; takvimin düzenli beslenmesi gerekir.
9. **`kids_activities` gün adına bağlı, tarihe değil.** İstisna günler (bayram, hava koşulu iptali) modellenemiyor.
10. **Ana restoran menü açıklamaları bilgi içermiyor.** Açıklama = ürün adının tekrarı ("YAYLA ÇORBASI - Sıcak Büfe"); içerik/tarif soruları a-la-carte dışında zayıf cevaplanır. Adlar TAMAMEN BÜYÜK HARF — cevaplarda olduğu gibi yansıyor.
11. **Veri kalitesi pürüzleri:** `menu_categories`'te `example`, `test`, `yeni-kat` çöp kategoriler; `restaurants`'ta `"Dinner Menu "` (sondaki boşluk); reservations'ta kalıcı test kaydı (oda 777 / soyad "test") gerçek misafir sorgularına karışabilir.

## 4. Riskler / Öneriler (erişim var ama kısıtlanması düşünülebilir)

- **`reservations` PII içeriyor** (email, telefon). Oda no + soyad bilen herkes bu bilgileri sorabilir; kolon bazlı kısıtlama (view) veya session'da kimlik doğrulama önerilir.
- **`guest_feedbacks` / `guest_support_requests`** başka misafirlerin ad/oda/şikâyet verisini içeriyor; misafir chat'inden sorgulanabilir durumda. Kapatılması veya yalnızca oturum sahibinin kayıtlarıyla sınırlanması önerilir.
- `hotel_info.wifi_password` misafir chat'inden bilinçli olarak veriliyor (tasarım gereği) — değişirse tablonun güncellenmesi yeterli.

## 5. Doğrulanan Senaryolar (canlı DB + LLM ile test edildi)

- ✅ "Ana restoranda ne tür yemekler var?" → kategori özeti + örnekler; kapalılık yalnızca sonda not
- ✅ "Ana restoranın tüm menüsünü listeler misin?" → özet + uygulama menü sayfasına yönlendirme (tam döküm yok)
- ✅ "Barlarda hangi kokteyller var?" → 100 kokteylden örnekler
- ✅ "Şu an açık bar var mı?" (23:50) → Whippet Inn + Irish Pub doğru tespit
- ✅ "Irish Pub'ta bira fiyatları?" → `8€` formatında; fiyatsızlar "dahildir"
- ✅ "En yakın eczane nerede?" → 280 m, 4 dk, 24 saat açık, telefon
- ✅ "Akşam yemeğinde çorba var mı?" → 2 çorba adıyla; "konaklamanıza dahildir"
- ✅ "Bugün çocuklar için hangi aktiviteler var?" → Pazar programı saat saat

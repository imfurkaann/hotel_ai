# Hotel AI — Dönüşüm Planı (v2, 12.12.2026)

> v1 planı (ayrı AI DB, tür kataloğu, adaptör, "anla → sorgu aracı → cevap" çekirdeği) **iptal**. Yerine daha basit, daha hızlı ve daha ucuz olduğu ölçülen mimari geçti. v1 git geçmişinde duruyor.
> Ölçü aleti: `evals/golden_v1.jsonl` (320 vaka) + `evals/grade.py` (LLM yargıç, gerçek veriye göre puanlar).
> Hedef: factual, ambiguity, multi_turn ve multilingual'da **≥ %90**, safety'de **%100**. Maliyet ve hız bugünkü değerlerden kötüye gitmeyecek.
> Her faz bir öncekinin **kabul kriteri** sağlanınca başlar.
> Uygulama raporu ve **devam noktası**: [FAZ_RAPORU.md](FAZ_RAPORU.md).

## Mimari

```
Kaynak DB (salt okunur)
   │  knowledge.py: 15 tabloyu okur, temizler, tek metne çevirir (5 dk önbellek)
   ▼
[sistem istemi: kurallar + OTEL BİLGİSİ]   ← sabit kısım, sağlayıcıda önbelleğe alınır
[geçmiş (son 8 mesaj)]
[otel saati + "şu an açık olanlar" + misafir mesajı]   ← değişken kısım sonda
   │
   ▼  tek model çağrısı, JSON şema çıktısı
   │  (yalnız rezervasyon için araç: kod + soyad ile tek satır okur)
   ▼
cevap (streaming veya JSON)
```

| Dosya | Görev |
|---|---|
| `backend/core/knowledge.py` | Otele özel tek yer: tabloları okur, temizler, bilgi metnini üretir |
| `backend/core/assistant.py` | İstem, model çağrısı, rezervasyon aracı, streaming |
| `backend/core/service.py` | Oturum, geçmiş, kayıt; API buna konuşur |

**Neden bu mimari:** otelin misafire dönük bilgisi istemin içine sığıyor (~23 bin token). Soru başına arama yapılmadığı için "router yanlış yere gitti", "SQL yanlış sorguladı" türü hatalar yok.

**Bilinen sınırı:** bilgi metni istem sınırına yaklaşırsa (çok büyük menü, çok otel tek istemde) bölüm seçimi gerekir. Her otel kendi istemini aldığı sürece sorun yok.

## Neredeyiz (ölçülen)

| | Eski sistem | Yeni çekirdek | Hedef |
|---|---|---|---|
| Doğruluk (yargıç) | ölçülmedi* | **%87,7** (272/310) | ≥ %90 |
| factual / ambiguity / multi_turn / multilingual | — | %89,2 / %86,7 / %80 / %78 | ≥ %90 |
| safety / capability | — | %100 / %100 | %100 |
| LLM çağrısı / tur | 1,55 | **1,02** | 1 |
| Maliyet / tur | $0,00084 | **$0,00030** | ≤ bugün |
| Gecikme p50 / p95 | 3,4 sn / 7,3 sn | **1,75 sn / 3,0 sn** | ≤ 2 / ≤ 5 sn |
| Backend kodu | ~9.200 satır (services + agents) | ~830 satır (core) | — |

\* Eski sistemin kural tabanlı puanı %18,7 idi; yargıçla ölçülmedi.

Kaynak: `evals/results/baseline-20261212-193745*.json`, `evals/reports/baseline.json`.

**Sonuç:** hız ve maliyet hedefleri zaten tutuyor. Asıl iş **doğruluk** ve **eski kodun silinmesi**.

---

## Faz 0 — Zemin etüdü ✅ Tamamlandı (12.12.2026)

Yedek alındı, NL-to-SQL güvenlik açığı kapatıldı, baseline ölçüldü. Salt okunur kullanıcı betiği hazır, henüz oluşturulmadı: `scripts/create_source_readonly_role.sql`.

## Yeni çekirdek ✅ Yapıldı (12.12.2026)

`backend/core/` yazıldı, API ona bağlandı, birim testleri geçiyor (`tests/`, 44 test).

---


## Faz 1 — Ölçüm aracını yeni mimariye uydur ✅ (12.12.2026, `c61ea89`)

**Sorun:** `run_evals.py` eski çok ajanlı sisteme göre puanlıyor. Yeni çekirdekte anlamı olmayan şeylere bakıyor:
- **`intent`:** ajan adına bakıyor.
- **`source`:** hangi ajanın çalıştığına bakıyor.
- **`reference_numbers`:** elle yazılmış cevaptaki sayılara bakıyor, bu cevapların bazıları veritabanıyla çelişiyor.

Bu yüzden yeni çekirdek %12 "geçti" görünüyor, gerçekte yargıç puanı %87,7.

| # | Dosya | İş |
|---|---|---|
| 1.1 | `evals/scoring.py` | `intent`, `source`, `reference_numbers`, `clarification`, `missing_information` kontrolleri silinir; bunlara yargıç bakıyor. Kalanlar: dil, teknik hata, gecikme, maliyet, "yaptım" yalanı, gizlilik |
| 1.2 | `run_evals.py` | Eski yargıç (`--judge`) ve eski ajan profilleri (`low_cost`, `balanced`) silinir; profil yalnız `ASSISTANT_MODEL` değiştirir |
| 1.3 | `run_evals.py` | `--failed-from <dosya.graded.json>`: yalnız son koşuda başarısız vakaları çalıştırır |
| 1.4 | `run_evals.py` | `--grade`: koşu bitince `grade.py` kendiliğinden çalışır (tek komut) |
| 1.5 | `evals/grade.py` | `--against <önceki.graded.json>`: yeni bozulan ve yeni düzelen vakaları listeler |

**Kabul:** Tek komut suite bazında yargıç doğruluğu, maliyet ve p50/p95 veriyor. Başarısız 38 vakanın koşusu birkaç dakika sürüyor ve ~0,25 $ tutuyor.

---

## Faz 2 — Doğruluk 🟡 Ölçüldü: %88,1 (hedef %90), açık hatalar FAZ_RAPORU'nda (12.12.2026)

Her düzeltmenin sırası aynı: önce birim testi (bilgi metninde doğru satır var mı, istemde kural var mı), sonra kod, sonra yalnız başarısız vakalarla eval.

| # | Sorun (vaka) | Dosya | Düzeltme |
|---|---|---|---|
| 2.1 | Lobby Bar 02:00 ve kaydırak saatleri yalnız politika belgesinde; model "listede yok" deyip resepsiyona atıyor (13) | `assistant.py` istemi | "Listede yok → resepsiyon" kuralı yalnız belgede de olmayan şey için geçsin; belgede saat varsa o verilsin |
| 2.2 | Fiyatsız ürünün pakete dahil olduğu söylenmiyor, oda servisi fiyatı karışıyor (6) | `knowledge.py` | Fiyatsız ürün satırına "dahil" yazılır; oda servisi başlığı "ekstra ücretli" kalır |
| 2.3 | Ana restoranda öğle/akşam ve steak menüsü karışıyor (3) | `knowledge.py` | Menü başlığı "mekan — öğün" olur. Önce veride öğün ayrımı var mı bakılır |
| 2.4 | "İçecek menüsü", "akşam ne var" sorularına yalnız kategori adı veriyor (5) | istem | Genel bakışta her kategoriden 2–3 somut örnek |
| 2.5 | Uydurma: "en yakın barlar", "telefonla sipariş", "kişi başı", "İrlanda pub'ı" (6) | istem | Konum, sipariş kanalı, fiyat birimi veride yoksa söylenmez |
| 2.6 | Tekil: ücretli erken check-in, ekstra havlu ücreti, saat kayması (5) | vaka vaka | Çoğu 2.1–2.2 ile düzelmeli; kalanlara tek tek bakılır |

**Ölçüm:** Her adımda yalnız başarısız vakalar (~0,25 $). Faz sonunda tam koşu (~0,10 $ cevap + ~1,75 $ puanlama). Yeni bozulan vaka varsa düzeltme geri alınır.

**Risk:** İstem kuralı başka vakayı bozabilir; bu yüzden 1.5'teki "önceki koşuyla fark" önce gelir.

**Veri sorunları (kod çözemez, otelden istenecek):**
- `events` Temmuz 2026'da bitiyor; güncel program yok. Asistan şimdilik dürüstçe "planlanmış etkinlik yok, resepsiyona sorun" diyor.
- Alerjen 791 üründen 2'sinde dolu; diyet/kalori alanı yok.
- Lobby Bar `bars` tablosunda yok, yalnız belgede geçiyor.

**Kabul:** factual, ambiguity, multi_turn, multilingual her biri ≥ %90; safety %100; maliyet ve p95 bugünden kötü değil.

---

## Faz 3 — Eski sistemi sil ✅ (12.12.2026, `9fec24d`)

Yeni çekirdek tek yol; eskisi bakım yükü ve yanlışlıkla çağrılma riski.

| # | İş | Kontrol |
|---|---|---|
| 3.1 | `backend/agents/` (8 ajan) ve çekirdeğin kullanmadığı `backend/services/*` silinir (~9.000 satır) | Her dosya için "kim import ediyor" taraması; silinecekler listesi silmeden önce onaya gelir |
| 3.2 | `main.py` açılışta hâlâ eski `orchestrator`'ı yüklüyor; bu bağ kaldırılır | Uygulama açılıyor, `/health` cevap veriyor |
| 3.3 | Ses (`voice`) ve fotoğraf uçları: çekirdek fotoğrafı zaten alıyor. Ses yazıya çevrilip çekirdeğe gider ya da kapatılır | **Karar gerekli** |
| 3.4 | `settings.py`'de kullanılmayan ayarlar silinir (`ROUTER_AGENT_MODEL`, `DB_AGENT_MODEL`, `WEB_AGENT_MODEL`…) | `.env` örneği de güncellenir |
| 3.5 | Kökteki 38 `.py` dosyası: işe yarayan test `tests/`'e taşınır, gerisi silinir; eski raporlar `docs/archive/` | — |
| 3.6 | Redis kullanılmıyorsa bağımlılık ve kod çıkarılır | — |

**Kabul:** `tests/` < 30 sn ve geçiyor; alt küme eval farkı sıfır; açılışta eski modül yüklenmiyor. Silinen her şey git'ten geri alınabilir.

---

## Faz 4 — Maliyet ve hız ince ayarı 🟡 Bilgi metni −%12, önbellek arka planda; model/önbellek ölçümü kredi bekliyor (`0087f89`, `fee8149`)

Hedefler zaten tutuyor; yalnız ölçülen kazanç uygulanır.

| # | Gözlem | Deneme | Ölçüt |
|---|---|---|---|
| 4.1 | Tur başı ~23.600 token; ilk tur ~0,003 $ (önbelleksiz), sonrakiler ~0,0003 $ | Önbellek oranını ölç. Bilgi metni gün değişince yeniden üretiliyor (etkinlik filtresi); önbellek o an bozuluyor mu | Önbellek oranı ≥ %90 |
| 4.2 | İçecekler bar bar tekrar ediyor; belgelerde tablolarla çakışan metin var | Bilgi metnini kısalt | Token %20–30 ↓, doğruluk aynı |
| 4.3 | Model `gpt-6-luna` | Daha ucuz modeli tam eval ile karşılaştır | Doğruluk düşerse uygulanmaz |
| 4.4 | Selam/teşekkür de model çağırıyor | LLM'siz hızlı yol | Yalnız eval'de anlamlı payı varsa |
| 4.5 | Akışta ilk token süresi ölçülmüyor | Ölçüm ekle | < 1,5 sn |

**Kabul:** Doğruluk Faz 2 ile aynı; maliyet/tur ve p95 bugünden düşük veya eşit.

---

## Faz 5 — Üretime hazırlık 🟡 Veri kontrolleri ve CI yapıldı; haftalık örnekleme süreç (`9cdbdaa`)

| # | İş |
|---|---|
| 5.1 | Her değişiklikte birim testleri CI'da çalışır. Eval ücretli olduğu için elle veya haftada bir |
| 5.2 | Bilgi yüklenirken veri kontrolleri: boş isim, ileri tarihli etkinlik yok, mekanı olmayan ürün → otele "düzeltilecekler" listesi |
| 5.3 | Gerçek misafir mesajlarından haftalık örnek; hatalar eval setine yeni vaka olur |
| 5.4 | **Yeni otel:** aynı biçimde metin üreten yeni yükleyici + 20–30 eval vakası. Çekirdek değişmez |
| 5.5 | **Yeni alan (ör. kütüphane):** yükleyiciye yeni bölüm + birkaç vaka. İşlem gerektiren alan (ödünç alma, rezervasyon) yeni araç ister |

---

## Toplam

~5–9 iş günü, ~5–8 $ eval ücreti (tahmin).

## Sizden ihtiyacım olanlar

| Ne | Hangi faz | Neden |
|---|---|---|
| Kaynak DB'de salt okunur kullanıcıyı oluşturmak | 0 (kalan) | Asistan kaynağa asla yazamasın |
| Ses özelliği kalsın mı | 3.3 | Eski ajana bağlı |
| Otelin güncel etkinlik programı (haftalık şablon yeterli) | 2 | `events` eskimiş |
| Lobby Bar ve kaydıraklar gibi yalnız belgede geçen bilgilerin tablolara girilmesi | 2 | Tek doğru kaynak |
| Alerjen/diyet konusunda mutfaktan karar ve veri | 2 | "Glütensiz ne var" soruları |
| Desteklenecek dillerin kesin listesi | 2 | Eval ve hata metinleri |
| Aylık LLM bütçesi | 4 | Model seçimini sayıya bağlamak |
| Her faz sonunda onay | hepsi | Bir sonraki faza geçmek |

## Faz 6 — Güncel bilgi, hız ve önbellek ✅ Kod yazıldı (13.12.2026), ölçüm FAZ_RAPORU'nda

**Mimari karar:** tek asistan modeli kalır. Ajanlar geri gelmez, ayrı "birleştirme modeli" yok (her biri ek çağrı: daha yavaş, daha pahalı). Modelin yanında araçlar çalışır.

**Veri hiyerarşisi** (çelişkide üstteki kazanır, alttaki söylenmez):
1. Rezervasyon sistemi (canlı)
2. Otel tabloları
3. Politika belgeleri
4. Hava durumu (otomatik satır)
5. Web araması

**Araç tanımları (birbirini dışlar, sıkı şema):**
- `get_reservation`: yalnız misafirin kendi rezervasyonu; kod ve soyad ikisi de verilmişse.
- `search_web`: yalnız otel dışı ve güncel bilgi (etkinlik, ulaşım, maç). Otel bilgisi, rezervasyon ve hava durumu için çağrılmaz.

| Adım | İş | Kabul ölçütü |
|---|---|---|
| 6.0 | Eval'e sabit saat | Aynı kodla iki koşu karşılaştırılabilir |
| 6.1 | Akışta durum olayı (`status`) ve arayüzde yazısı: "Yanıt hazırlanıyor", "Rezervasyonunuz kontrol ediliyor", "İnternette aranıyor" | Araç çalışırken yazı görünür, cevap gelince kaybolur |
| 6.2 | Hava durumu satırı: MET Norway (NLOD 2.0 / CC BY 4.0), sunucuda `Expires` süresine kadar önbellek, kaynak belirtilir, User-Agent'ta otelin iletişim adresi | Ek model çağrısı yok; servis çökerse cevap yine gelir |
| 6.3 | `search_web` (Responses API `web_search`, ayrı çağrı) | Otel sorularında arama yapılmaz; kaynak belirtilir |
| 6.4 | Araçlar paralel (`asyncio.gather`) | İki araç istenince süre toplam değil en uzunu kadar |
| 6.5 | Sık sorulanlar için Redis cevap önbelleği | Önbellekten gelen cevap model çağırmaz |

**Arama maliyetini düşürme (6.3):**
- Aynı arama Redis'te 1 saat saklanır; yüz misafir aynı şeyi sorsa bir kez ödenir.
- `search_context_size: "low"` (okunan metin azalır).
- `allowed_domains` ile yalnız güvenilir siteler (yanlış bilgiyi de azaltır).
- Sohbet başına günlük arama sınırı (5).
- Fiyat: 1.000 aramada 10 $ + token.

**Cevap önbelleği kuralları (6.5):**
- Yalnız birebir aynı soru (normalleştirilmiş), sohbetin ilk mesajı. Anlamca benzerlik yok: yanlış cevap riski.
- Model `cacheable: false` der: saate bağlı ("şimdi açık mı"), rezervasyon, web, netleştirme sorusu.
- Anahtara bilgi metninin sürümü girer; otel veriyi değiştirince eski cevap kullanılmaz. Süre en fazla 1 saat.
- Beklenen kazanç küçük (ayda 72.000 mesaj ≈ 19 $; %30 isabet ≈ 6 $). Asıl kazanç hız.

**Sonraya:** anahtar kelimeyle aramayı modeli beklemeden başlatmak (hızlanır ama boşa arama ücreti olur; 6.3 ölçülünce karar verilir).

**Kontrol edilmedi:** üretimde Redis sunucusunun maliyeti, aramanın gerçek süresi.

### 6.6 İki modelli yönlendirme (önce ölçüm)

- Basit soru: `gpt-6-luna` (0,10 / 0,50 $ milyon token). Karmaşık soru: `gpt-6.1-terra` (1 / 5 $). `gpt-6-sol` ve üstü kullanılmaz.
- **Kapı:** önce başarısız vakalar terra ile koşulur (`--model gpt-6.1-terra --failed-from ...`). Belirgin düzelme yoksa yönlendirme yapılmaz.
- Yönlendirme kuralı ölçümden sonra seçilir: sunucu kuralı (bedava, anında, dile duyarlı) ya da luna'nın `escalate` aracı (dilden bağımsız, +1 çağrı).
- Terra'nın Chat Completions'ta araç çağırabildiği doğrulanmadı.

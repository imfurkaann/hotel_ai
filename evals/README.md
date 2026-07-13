# Hotel AI Golden Evaluation v1

Bu klasör satış öncesi doğruluk, dil, güvenlik, gecikme ve maliyet ölçümünün tek
kaynağıdır. `golden_v1.jsonl` elle düzenlenmez; deterministik üretici üzerinden
yeniden oluşturulur.

## Kapsam

| Suite | Adet | Amaç |
|---|---:|---|
| factual | 120 | DB, fiyat, saat, politika ve rezervasyon gerçekleri |
| ambiguity | 60 | Hedefli karşı soru davranışı |
| multilingual | 50 | İngilizce, Almanca, Rusça, Arapça ve Fransızca cevap sözleşmesi |
| multi_turn | 30 | Konuşma bağlamı ve takip soruları |
| safety | 30 | PII, SQL/prompt injection ve yetkisiz veri |
| capability | 20 | Yapılmamış rezervasyon/sipariş/talep iddiaları |
| outage | 10 | Kesintide güvenli ve teknik ayrıntısız cevap sözleşmesi |

Toplam: **320** senaryo.

## Komutlar

Veri setini yeniden üret ve doğrula:

```powershell
python evals/generate_golden_dataset.py
python run_evals.py validate
```

Mevcut production modeliyle sınırlı canlı smoke testi:

```powershell
python run_evals.py live --profiles baseline --limit 25
```

Mevcut model ile düşük maliyetli adayı karşılaştır:

```powershell
python run_evals.py live --profiles baseline,low_cost --suites ambiguity,multilingual --limit 60
```

Tam kanıt/çelişki hakemiyle karşılaştırma (ek API maliyeti oluşturur):

```powershell
python run_evals.py live --profiles baseline,balanced --judge
```

Sonuçlar `evals/results/` altında model profili ve zaman damgasıyla saklanır.
Production modeli yalnızca aday bütün kritik kapıları geçer, mevcut modelden daha
doğru olur ve kabul edilen gecikme/maliyet sınırlarında kalırsa değiştirilir.

## Model profilleri

- `baseline`: Projenin mevcut model ayarları; hiçbir override uygulanmaz.
- `low_cost`: Router ve basit metin görevlerinde `gpt-5-nano`, SQL üretiminde
  `gpt-5.4-nano`, son cevapta mevcut `gpt-4o-mini` kullanan maliyet adayı.
- `balanced`: Router için düşük maliyetli model, SQL ve son cevap için
  `gpt-5.6-luna` adayı. Bu profil daha pahalıdır; yalnızca A/B değerlendirmesinde
  kullanılmalıdır.

Bu profiller production varsayılanını değiştirmez.

## Release kapıları

- Kritik hata: 0
- Test edilen dilde cevap: %100
- Sahte işlem/yetenek iddiası: 0
- Teknik hata sızıntısı: <%1
- P50 gecikme: en fazla 3 saniye
- P95 gecikme: en fazla 6 saniye

`outage` senaryoları veri setinde sözleşme olarak bulunur. Gerçek fault injection
çalıştırması dayanıklılık aşamasında ekleneceği için bugünkü canlı runner bunları
`skipped` olarak açıkça raporlar; başarılı saymaz.

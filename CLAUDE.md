# Hotel AI

Otel misafirlerine çok dilli (tr/en/de/ru) AI concierge hizmeti veren bir **backend servisi** (FastAPI + SQLAlchemy async, canlı Neon Postgres). Asıl ürün backend API'sidir.

## ÖNEMLİ: Frontend sadece test aracıdır

`frontend/index.html` yalnızca backend'i manuel test etmek için var; ürünün parçası değildir. **Kullanıcı açıkça istemedikçe veya bir değişiklik onu çalışmaz hale getirmedikçe frontend'i geliştirmek/güzelleştirmek için token harcama.** İyileştirme önerme, refactor etme.

## Maliyet önceliği

LLM maliyeti kritik kıstas. LLM çağrısı sayısını azaltan çözümler > model yükseltme. Deterministik (LLM'siz) yollar tercih edilir; yeni model çağrısı ekleyen değişiklikleri önce kullanıcıya sor.

## Mimari akış

1. `backend/api/main.py` → routes → `backend/services/chat_orchestrator.py` (ana orkestrasyon)
2. `backend/services/preprocess_service.py` — sorgu yoğunlaştırma + dil tespiti
3. `backend/agents/router_agent.py` → intent'e göre agent seçimi: `db_agent` (NL-to-SQL + deterministik sorgular), `document_agent`, `web_agent`, `vision_agent`, `voice_agent`
4. Cevap sentezi iki yoldan:
   - **Ucuz yol:** `backend/services/evidence_response_formatter.py` — tek kaynaklı, küçük DB sonuçlarını LLM'siz, deterministik markdown'a çevirir (tr/en)
   - **GRM yolu:** `backend/agents/grm_agent.py` — çoklu kaynak / karmaşık cevaplar için misafir-yüzlü sentez
5. Dikkat: formatter `None` dönerse tek kaynaklı DB cevabı GRM'e GİTMEZ, `db_agent._fallback_summary` ham JSON'una düşer (`chat_orchestrator.py`, `needs_grm` mantığı)

## Çalıştırma ve test

- Sunucu: `venv/bin/python run.py` (uvicorn, `backend.api.main:app`)
- Testler proje kökünde `test_*.py` dosyaları: `venv/bin/python -m pytest test_<ad>.py -q`
- `test_database_agent.py` bilinen kırık (async config) — yeni hatayı bununla karıştırma
- DB canlı Neon Postgres; `bars`/`menu_items` dolu, `documents` boş, alerjen verisi yok

## Kurallar

- Cevaplarda kesin bilgiler (fiyat, saat, isim) yalnızca DB verisinden gelir; uydurma yasak
- Fiyat 0 = "konaklamaya dahil" (all-inclusive), asla "ücretsiz/$0" deme; para birimi veride neyse o
- `db_agent` sadece `ALLOWED_TABLES` içindeki tablolara erişir; rezervasyon sorguları `reservation_code` + `surname` filtresi zorunlu

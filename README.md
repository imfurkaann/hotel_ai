# 🏨 Dosi Bot — Otel Misafir Asistanı

Otel misafirlerine sohbet ve sesle, otelin kendi verisinden çok dilli cevap veren asistan.

## Mimari

```
Kaynak DB (salt okunur) ──► backend/core/knowledge.py ──► tek bilgi metni (5 dk önbellek)
                                                            │
misafir mesajı + son 8 mesaj ─────────────────────────────► tek model çağrısı (JSON cevap)
                                                            │  yalnız rezervasyon için araç
                                                            ▼
                                                          cevap (JSON veya akış)
```

| Yer | Görev |
|---|---|
| `backend/core/knowledge.py` | Otelin tablolarını okur, temizler, tek metne çevirir. Otele özel tek dosya |
| `backend/core/assistant.py` | İstem, model çağrısı, rezervasyon aracı, akış |
| `backend/core/service.py` | Oturum, geçmiş, kayıt; API buna konuşur |
| `backend/api/` | FastAPI uçları (sohbet, oturum) |
| `backend/services/` | OpenAI istemcisi, oturum kaydı, ses (Whisper/TTS) |
| `evals/` | 320 vakalık değerlendirme seti ve yargıç |

Otelin misafire dönük bilgisi istemin içine sığdığı için soru başına arama yapılmaz;
sabit kısım sağlayıcıda önbelleğe alınır. Ayrıntı ve yol haritası: [docs/DONUSUM_PLANI.md](docs/DONUSUM_PLANI.md).

## Kurulum

```bash
python -m venv venv
venv\Scripts\activate            # Linux/Mac: source venv/bin/activate
pip install -r requirements.txt
```

`.env` içinde zorunlu: `OPENAI_API_KEY`, `DATABASE_URL` (PostgreSQL), `SECRET_KEY`.
İsteğe bağlı: `ASSISTANT_MODEL`, `REDIS_HOST`/`REDIS_PORT` (yoksa oturum önbelleği kapalı çalışır).

```bash
python seed_hotel_data.py        # otel verisi
python ingest_documents.py       # data/documents altındaki politika metinleri
python run.py                    # http://localhost:8000/chat
```

## API

```
POST   /api/chat/                         sohbet mesajı (JSON)
POST   /api/chat/stream                   sohbet mesajı (NDJSON akış)
POST   /api/sessions/                     oturum aç
GET    /api/sessions/{id}                 oturum
GET    /api/sessions/{id}/messages        mesaj geçmişi
DELETE /api/sessions/{id}                 oturumu sil
GET    /health                            sağlık kontrolü
GET    /docs                              Swagger
```

## Test ve değerlendirme

```bash
venv/Scripts/python.exe -m pytest tests/              # birim testleri, API ücreti yok
python run_evals.py live --grade                       # tam değerlendirme (API ücreti)
python run_evals.py live --failed-from evals/results/<koşu>.graded.json --grade
```

Doğruluk, `evals/grade.py`'deki yargıç modelin otelin gerçek verisine göre verdiği puandır.

## Diğer belgeler

- [QUICKSTART.md](QUICKSTART.md), [DEPLOY-CLOUDRUN.md](DEPLOY-CLOUDRUN.md), [PRODUCTION_CHECKLIST.md](PRODUCTION_CHECKLIST.md), [VOICE_AGENT_SETUP.md](VOICE_AGENT_SETUP.md)
- Eski raporlar: [docs/archive/](docs/archive/)

## Güncel bilgi, önbellek ve model ayarları (`.env`)

| Ayar | Ne yapar | Varsayılan |
|---|---|---|
| `WEATHER_CONTACT` | Otelin e-posta ya da web adresi; MET Norway ister. Boşsa hava durumu kapalı | boş |
| `HOTEL_CITY`, `HOTEL_LATITUDE`, `HOTEL_LONGITUDE` | Hava ve arama konumu | Kemer |
| `WEB_SEARCH_ENABLED` | `search_web` aracı (arama başına ~0,011 $) | `true` |
| `WEB_SEARCH_DOMAINS` | Yalnız bu sitelerde ara (virgülle) | boş: her site |
| `WEB_SEARCH_DAILY_LIMIT` | Sohbet başına günlük arama | 5 |
| `COMPLEX_REASONING_EFFORT` | Karmaşık sorularda aynı modelin düşünme payı. Boşsa kapalı | `low` |

Sık sorulan ilk sorular Redis varsa 1 saat saklanır. Saate, rezervasyona ve web'e bağlı cevaplar saklanmaz.

## Belge yükleme

`data/documents/` içine `.txt`, `.md`, `.pdf` ya da `.docx` dosyası koyup `python ingest_documents.py` çalıştırın. Dosya adı kategori olur; aynı ad tekrar yüklenirse eskisinin yerine geçer. Sunucu en geç 5 dakikada görür. Taranmış (resim) PDF okunamaz. Klasörden silinen dosya veritabanında kalır.

## Salt okunur veritabanı kullanıcısı (isteğe bağlı)

Otel bilgisi ve rezervasyon yalnız okunur. `scripts/create_source_readonly_role.sql` ile kısıtlı kullanıcıyı oluşturup bağlantı adresini `.env` içinde `SOURCE_DATABASE_URL` olarak verin. Boşsa `DATABASE_URL` kullanılır. Aynı veritabanıdır.

## Canlıya alma

Canlı ortamda ayarlanacaklar (Cloud Run ortam değişkenleri; `.env` imaja girmez):

| Ayar | Değer |
|---|---|
| `ENVIRONMENT` | `production` (API doküman sayfaları kapanır) |
| `DEBUG` | `false` (açıksa her SQL sorgusu ve misafir mesajı loglanır) |
| `SECRET_KEY`, `DATABASE_URL`, `OPENAI_API_KEY` | zorunlu |
| `CORS_ORIGINS` | yalnız otelin web adresi |
| `ADMIN_API_KEY` | uzun rastgele değer; konuşmaları okumak için `X-Admin-Key` başlığı. Boşsa kimse okuyamaz |
| `RATE_LIMIT_PER_MINUTE` | adres başına dakikalık mesaj (varsayılan 120) |
| `REDIS_HOST`, `REDIS_PASSWORD` | cevap önbelleği için; yoksa önbelleksiz çalışır |
| `WEATHER_CONTACT`, `WEB_SEARCH_DOMAINS` | hava durumu iletişim adresi, güvenilen siteler |

`frontend/` deneme sayfası imaja alınmaz; misafir arayüzü ayrıca yayınlanır ve `/api/chat/stream` kullanır.

Docker ile yerelde denemek için:

```
docker build -t hotel-ai .
docker run -p 8080:8080 --env-file docker.env hotel-ai
```

`docker.env` değerleri **tırnaksız** yazılmalı (`.env` doğrudan verilirse tırnaklar değere katılır). Redis başka bir konteynerdeyse `REDIS_HOST` onun adı olmalı, `localhost` olmaz. Kontrol: `http://localhost:8080/health`.

**Bilinen sınırlar:** sohbet uçlarında misafir girişi yoktur (rezervasyon sorgusu rezervasyon numarasıyla çalışır). Hız sınırı her sunucu kopyasında ayrı sayılır ve vekil sunucu arkasında güvenilirdir. OpenAI panelinden aylık harcama limiti koyun.

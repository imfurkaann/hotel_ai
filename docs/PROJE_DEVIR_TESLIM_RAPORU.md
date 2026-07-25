# Hotel AI Projesi — Geliştirici Devir Teslim Raporu

**İnceleme tarihi:** 16 Temmuz 2026  
**Proje:** Hotel AI Assistant  
**Repository:** <https://github.com/imfurkaann/hotel_ai>

## 1. Yönetici özeti

Bu proje, otel misafirlerinin yazılı, sesli veya görselli sorularını anlayıp uygun bilgi kaynağına yönlendiren çok aracılı bir yapay zekâ asistanıdır.

Sistem şu anda ağırlıklı olarak bir **bilgi asistanıdır**:

- Restoran, menü, bar, etkinlik, SPA ve otel bilgilerini veritabanından getirir.
- İptal, check-in/check-out ve paket kapsamı gibi politikaları dokümanlardan getirir.
- Güncel dış dünya bilgileri için Tavily üzerinden web araması yapar.
- Görseldeki yiyecekleri analiz edebilir.
- Sesi yazıya, cevabı tekrar sese çevirebilir.
- Oturumları, konuşma geçmişini, token ve maliyet bilgilerini veritabanında tutar.

Ancak sistem henüz gerçek anlamda işlem yapan bir concierge değildir:

- Rezervasyon değiştirmez veya iptal etmez.
- Oda servisi siparişi oluşturmaz.
- Teknik destek talebi açmaz.
- Personele otomatik görev atamaz.
- Ödeme almaz.
- İnsan onaylı işlem akışı bulunmaz.

Mevcut mimari temel olarak şu seviyededir:

```text
Soruyu anla → Bilgi kaynağını seç → Veriyi getir → Misafire cevap üret
```

Önemli teknik sonuçlar:

1. Mimari genel olarak anlaşılır ve geliştirilebilir durumdadır.
2. Maliyet azaltmak için çok sayıda iyi optimizasyon yapılmıştır.
3. Veritabanı erişiminde önemli SQL güvenlik kontrolleri vardır.
4. Uygulama şu haliyle internete açık üretim servisi olarak yeterince güvenli değildir.
5. JWT, rate limit ve çeşitli güvenlik environment değişkenleri tanımlı fakat uygulanmamıştır.
6. Oturum endpoint’leri kimlik doğrulaması olmadan konuşmaları listeleyebilir.
7. Streaming endpoint’inde güvenlik filtresiyle ilgili kritik bir akış eksikliği vardır.
8. ORM modelleri, yerel SQLite dosyası ve canlı Neon şeması birbirinden ayrışmıştır.
9. Maliyet raporlaması eksiktir; ekranda görünen maliyet gerçek maliyetin altında olabilir.
10. İnceleme anında çalışma dizini bir branch üzerinde değildir ve commit edilmemiş değişiklikler içerir.

---

## 2. Git ve çalışma dizini durumu

İnceleme sırasında:

- Git durumu: `HEAD (no branch)` — detached HEAD.
- Temel commit: `caeaae2`.
- Commit edilmemiş değişiklikler vardır.
- Remote repository: `https://github.com/imfurkaann/hotel_ai.git`.

Değişmiş dosyalar:

- `backend/agents/db_agent.py`
- `backend/services/chat_orchestrator.py`
- `backend/services/evidence_response_formatter.py`
- `backend/services/preprocess_service.py`
- `backend/services/session_service.py`
- `frontend/index.html`
- `test_conversational_discovery.py`
- `logs/hotel_ai.log`

Bu değişikliklerin önemli bir bölümü maliyet ve gecikme optimizasyonları içerir ve henüz commit edilmemiştir.

Geliştirmeye başlamadan önce mevcut durumu korumak için:

```powershell
git switch -c work/current-hotel-ai
git add backend frontend test_conversational_discovery.py
git commit -m "Preserve current hotel AI improvements"
```

`logs/hotel_ai.log` dosyasının commit’e eklenmesi önerilmez.

---

## 3. Genel mimari

```mermaid
flowchart LR
    Guest["Misafir"]
    UI["frontend/index.html"]
    API["FastAPI"]
    ORC["ChatOrchestrator"]

    PRE["Ön işleme<br/>Dil + takip sorusu çözme"]
    SAFE["Güvenlik ve netleştirme kapıları"]
    ROUTER["Router Agent"]

    DB["Database Agent"]
    DOC["Document Agent"]
    WEB["Web Agent"]
    VISION["Vision Agent"]
    GRM["Guest Relations Manager"]

    PG[("PostgreSQL / Neon")]
    REDIS[("Redis")]
    FILES[("data/documents")]
    TAVILY["Tavily Search"]
    OPENAI["OpenAI API"]

    Guest --> UI
    UI --> API
    API --> ORC
    ORC --> PRE
    PRE --> SAFE
    SAFE --> ROUTER

    ROUTER --> DB
    ROUTER --> DOC
    ROUTER --> WEB
    ROUTER --> VISION

    DB --> PG
    DOC --> FILES
    DOC --> PG
    WEB --> TAVILY
    WEB --> OPENAI
    VISION --> OPENAI

    DB --> GRM
    DOC --> GRM
    WEB --> GRM
    VISION --> GRM

    GRM --> OPENAI
    GRM --> ORC
    ORC --> API
    API --> UI
    UI --> Guest

    ORC --> REDIS
    ORC --> PG
```

Ana merkez `backend/services/chat_orchestrator.py` dosyasındaki `ChatOrchestrator` sınıfıdır. Router, GRM, Database Agent, Document Agent, Vision Agent, Web Agent, Language Detector, Preprocess Service, Clarification Service ve Safety Guard burada bir araya gelir.

---

## 4. Mesaj işleme akışı

```mermaid
sequenceDiagram
    participant U as Misafir
    participant F as Frontend
    participant A as FastAPI
    participant O as Orchestrator
    participant P as Preprocess
    participant R as Router
    participant X as Uzman Agent
    participant G as GRM
    participant D as Veritabanı

    U->>F: Mesaj gönderir
    F->>A: POST /api/chat/stream
    A->>O: process_message_stream()

    O->>D: Oturumu bul veya oluştur
    O->>D: Son mesajları getir
    O->>P: Takip sorusunu bağımsız soruya çevir
    P-->>O: standalone_query + language

    O->>O: Güvenlik kontrolü
    O->>O: Netleştirme gereksinimi
    O->>R: Intent ve agent yönlendirmesi
    R-->>O: intent + route_to

    O->>X: DB / Document / Web / Vision
    X-->>O: Doğrulanmış bilgi

    alt Basit DB cevabı
        O->>O: Deterministik formatter
    else Sentez gerekiyor
        O->>G: Kaynakları birleştir
        G-->>O: Misafirin dilinde cevap
    end

    O->>D: Cevabı, tokenı ve maliyeti kaydet
    O-->>A: NDJSON token akışı
    A-->>F: Parça parça cevap
    F-->>U: Ekranda canlı cevap
```

### 4.1 Oturum

Gönderilen `session_id` varsa sistem önce bunun mevcut olup olmadığını kontrol eder. Redis’te bulunursa PostgreSQL’e gitmeden devam eder. Yoksa yeni bir `chat_sessions` kaydı oluşturulur.

İlgili kod:

- `backend/services/session_service.py`
- `backend/services/chat_orchestrator.py::_ensure_session`

### 4.2 Konuşma geçmişi

Son mesajlar `messages` tablosundan alınır. `MAX_HISTORY_MESSAGES` ayarı kullanılır. Kod varsayılanı 8, gerçek `.env` değeri inceleme sırasında 5 mesajdır.

### 4.3 Takip sorularını bağımsızlaştırma

Örnek konuşma:

```text
Misafir: Ana restoranda ne var?
Asistan: ...
Misafir: Bunlardan hangisi vejetaryen?
```

İkinci mesaj tek başına anlaşılmaz. `PreprocessService` geçmişi kullanarak bunu bağımsız bir soruya dönüştürür.

Her mesajda model çağrısı yapılmaz:

- İlk mesajda model çağrısı atlanır.
- Mesaj zaten yeterince bağımsızsa model çağrısı atlanır.
- “bu, bunu, bunlardan, oradaki, peki” gibi referanslar varsa condense modeli kullanılır.

Bu, önemli bir maliyet optimizasyonudur.

### 4.4 Dil tespiti

`LanguageDetector` önce ücretsiz kuralları dener:

- Arap alfabesi → Arapça
- Kiril alfabesi → Rusça
- Türkçe özel karakterler → Türkçe
- Dil bazlı kelime kümeleri → Türkçe, İngilizce, Almanca, Fransızca veya İspanyolca

Kurallar yeterli olmazsa küçük bir OpenAI çağrısı yapılır.

### 4.5 Güvenlik filtresi

`SafetyGuardService` şu tip istekleri anahtar kelime bazında reddeder:

- Talimatları unutma isteği
- System prompt’u gösterme isteği
- Başka misafirlerin bilgilerini isteme
- Admin kullanıcılarını isteme
- SQL injection kalıpları
- Parola veya özel misafir bilgisi talepleri

Bu sıfır maliyetli deterministik bir filtredir.

### 4.6 Netleştirme

`ClarificationService`, çok belirsiz sorularda pahalı agent’ları çalıştırmadan kullanıcıya soru sorar.

Örnek:

```text
Menüde ne var?
```

Hangi restoran, bar, öğün veya oda servisi olduğu belli değilse sistem önce netleştirme ister.

Rezervasyon aramasında hem rezervasyon kodu hem soyadı yoksa bunları ister; telefon veya e-posta istenmemesi özellikle belirtilmiştir.

### 4.7 Router

`RouterAgent` mesajı intent’e çevirir.

Ana intent’ler:

- `simple_greeting`
- `restaurant_query`
- `bar_query`
- `room_query`
- `facility_query`
- `kids_club_query`
- `event_query`
- `recommendation_query`
- `service_query`
- `reservation_query`
- `policy_question`
- `package_info`
- `hybrid_query`
- `general_question`
- `contact_info`
- `web_search`
- `food_image`
- `complaint`

| Intent | Agent |
|---|---|
| Restoran | DB |
| Bar | DB |
| Oda | Document |
| Politika | DB + Document |
| Paket | Document |
| Hava durumu / ulaşım | Web |
| Yemek fotoğrafı | Vision |
| Şikâyet | GRM |
| Genel soru | DB + Document |

### 4.8 Agent paralelliği

Birden fazla agent gerektiğinde `asyncio.gather()` ile paralel çalıştırılır. Örneğin politika sorusunda DB ve Document Agent birbirini beklemeden aynı anda başlar.

### 4.9 Son cevap

Basit Türkçe veya İngilizce DB sonuçları `EvidenceResponseFormatter` ile doğrudan biçimlendirilir. Karmaşık cevaplarda `GuestRelationshipManagerAgent` çalışır.

GRM’nin source-of-truth kuralları:

- Otel gerçekleri sadece agent çıktılarından alınır.
- Konuşma geçmişi kanıt değil, yalnızca bağlamdır.
- Eksik fiyat, saat, konum, alerjen veya politika uydurulmaz.
- DB sıfır satır döndürdüyse “yoktur” denmez; “doğrulanamadı” denir.
- Kullanıcının son mesajının dilinde cevap verilir.
- SQL, agent adı ve iç sistem detayları misafire anlatılmaz.

---

## 5. Dosya ve klasör haritası

| Bölüm | Görevi |
|---|---|
| `run.py` | Yerel uygulama başlangıcı |
| `backend/api/main.py` | FastAPI, startup/shutdown, CORS, health |
| `backend/api/routes/chat.py` | Normal ve streaming chat endpoint’leri |
| `backend/api/routes/sessions.py` | Oturum oluşturma, listeleme, okuma ve bitirme |
| `backend/api/routes/voice.py` | STT ve TTS endpoint’leri |
| `backend/services/chat_orchestrator.py` | Projenin ana koordinasyon merkezi |
| `backend/agents/router_agent.py` | Intent ve agent seçimi |
| `backend/agents/db_agent.py` | NL-to-SQL ve iş verisi |
| `backend/agents/document_agent.py` | Politika dokümanları ve RAG |
| `backend/agents/web_agent.py` | Tavily web araması |
| `backend/agents/vision_agent.py` | Görsel ve yemek analizi |
| `backend/agents/voice_agent.py` | Whisper ve TTS işlemleri |
| `backend/agents/grm_agent.py` | Son cevabı sentezleme |
| `backend/config/settings.py` | Environment ayarları |
| `backend/models/database.py` | SQLAlchemy engine/session |
| `backend/models/schema.py` | Sohbet, log, RAG ve cache tabloları |
| `backend/models/hotel_schema.py` | Kısmi/legacy otel ORM modelleri |
| `backend/services/hotel_data_catalog.py` | Misafire açık ve kapalı tablolar |
| `backend/services/cache_service.py` | Semantic response cache |
| `frontend/index.html` | Tüm web arayüzü |
| `data/documents` | Politika metinleri |
| `ingest_documents.py` | Dokümanları embedding DB’ye yükleme |
| `seed_hotel_data.py` | Eski/örnek otel verisini doldurma |
| `evals` | Golden değerlendirme veri seti |
| `Dockerfile` | Cloud Run container |
| `docker-compose.yml` | Yerel PostgreSQL ve Redis |
| `DEPLOY-CLOUDRUN.md` | Cloud Run, Neon ve Vercel bağlantısı |

---

## 6. Veritabanı bağlantıları

### 6.1 Ana bağlantı

Ana bağlantı `.env` içindeki `DATABASE_URL` değişkeninden gelir. `Settings` bu değeri okur ve `backend/models/database.py` içindeki SQLAlchemy async engine’e verir.

Gerçek bağlantı değeri veya parolası dokümana yazılmamalıdır. İnceleme sırasında aktif bağlantı şeması PostgreSQL’dir.

```mermaid
flowchart LR
    ENV[".env / DATABASE_URL"]
    SETTINGS["Settings.clean_database_url"]
    ENGINE["SQLAlchemy Async Engine"]
    REQUEST["FastAPI get_db() session"]
    BUSINESS["DatabaseAgent özel session"]
    DOC["DocumentAgent özel session"]
    NEON[("Neon PostgreSQL")]

    ENV --> SETTINGS
    SETTINGS --> ENGINE
    ENGINE --> REQUEST
    ENGINE --> BUSINESS
    ENGINE --> DOC
    REQUEST --> NEON
    BUSINESS --> NEON
    DOC --> NEON
```

Engine ayarları:

- Async SQLAlchemy
- `pool_size=20`
- `max_overflow=10`
- `pool_pre_ping=True`
- PostgreSQL için `ssl=True`
- Hata durumunda rollback
- Normal request bitişinde commit

Cloud Run maksimum iki instance ile çalışırsa teorik üst bağlantı sınırı 60 olabilir. Küçük/serverless PostgreSQL için bu değer ölçülerek düşürülmelidir.

### 6.2 Ayrı session akışları

İki farklı DB session akışı vardır:

1. FastAPI request session’ı:
   - Oturum
   - Mesaj
   - Agent log
   - Semantic cache

2. Database Agent’ın özel `AsyncSessionLocal()` bağlantısı:
   - Restoran
   - Menü
   - Rezervasyon
   - Etkinlik
   - Otel bilgileri

İş verisi sorgusu ile mesaj kaydetme aynı transaction içinde değildir.

### 6.3 Database Agent akışı

1. Soru için gerekli tablolar seçilir.
2. Bilinen soruysa deterministik SQL kullanılır.
3. Değilse canlı DB şeması okunur.
4. En fazla 12 seçili tablo modele verilir.
5. Model yalnızca `SELECT` SQL üretir.
6. SQL güvenlik kontrolünden geçirilir.
7. Sorgu read-only transaction’da çalışır.
8. PostgreSQL statement timeout 3 saniyedir.
9. Hata varsa şema yenilenerek bir kere tekrar denenir.
10. En fazla 30 satır GRM’e verilir.
11. Uzun alanlar 200 karakterde kesilir.

### 6.4 SQL güvenliği

SQL validator şu kontrolleri uygular:

- SQL `SELECT` ile başlamalıdır.
- Birden fazla statement yasaktır.
- SQL yorumları yasaktır.
- `DROP`, `DELETE`, `INSERT`, `UPDATE`, `ALTER`, `CREATE` yasaktır.
- `SELECT *` yasaktır.
- `LIMIT` zorunludur.
- Limit 100’den büyük olamaz.
- PostgreSQL metadata ifadeleri yasaktır.
- `pg_sleep`, `pg_read_file`, `dblink` gibi fonksiyonlar yasaktır.
- Private tablolar yasaktır.
- Rezervasyon sorgusunda `reservation_code` ve `surname` birlikte gereklidir.
- Rezervasyon sorgusunda email, telefon ve notes alanları yasaktır.

Çalıştırma aşamasında:

```sql
SET TRANSACTION READ ONLY;
SET LOCAL statement_timeout = '3000ms';
```

uygulanır.

### 6.5 Misafire kapalı tablolar

`PRIVATE_TABLES` listesi şunları içerir:

- Admin kullanıcı ve rol tabloları
- Admin session/audit logları
- Chat session ve mesajlar
- Semantic cache
- Agent logları
- Push abonelikleri
- Guest feedback/support tabloları
- Room service order tablosu
- Menü taslak tabloları
- Migration tablosu
- Çeviri metadata tablosu

Kritik tasarım problemi: canlı şema keşfinde yalnızca `BLOCKED_TABLES` çıkarılır. Yeni eklenen ve private listesine yazılmayan bir tablo otomatik keşfedilebilir. Bu denylist yaklaşımı yerine explicit allowlist kullanılmalıdır.

### 6.6 Üç ayrı veri gerçeği

```mermaid
flowchart TB
    SQLITE["hotel_ai.db<br/>Yerel örnek SQLite"]
    ORM["hotel_schema.py<br/>Kısmi ORM modelleri"]
    LIVE["Neon PostgreSQL<br/>Canlı dinamik şema"]

    SQLITE -. "Aynı tablolar değil" .-> ORM
    ORM -. "Canlı şemayı tam temsil etmiyor" .-> LIVE
    SQLITE -. "Aktif .env bunu kullanmıyor" .-> LIVE
```

Yerel `hotel_ai.db` dosyasında inceleme sırasında:

- 241 chat session
- 582 mesaj
- 549 agent log
- 9 rezervasyon
- 37 doküman chunk’ı
- 30 menu item
- 12 restaurant
- 12 room type

bulunmuştur.

Aktif `.env` PostgreSQL kullansa da konuşma ve rezervasyon içeren `.db` dosyasının repository tarafından takip edilmesi güvenlik riskidir.

`.gitignore` önerisi:

```gitignore
*.db
logs/
```

Takipten çıkarma örneği:

```powershell
git rm --cached hotel_ai.db
git rm --cached logs/hotel_ai.log
git rm --cached logs/local_server.out.log
git rm --cached logs/local_server.err.log
```

### 6.7 Migration eksikliği

Projede Alembic veya benzeri bir migration sistemi yoktur.

`init_db()` yalnızca import edilmiş SQLAlchemy modellerinin tablolarını `create_all()` ile oluşturur. Startup sırasında `schema.py` import edilir fakat `hotel_schema.py` doğrudan import edilmediği için bütün otel tablolarının otomatik oluşacağı garanti değildir.

---

## 7. Doküman ve RAG bağlantısı

Politika dosyaları:

- `data/documents/cancellation_policy.txt`
- `data/documents/checkin_checkout_policy.txt`
- `data/documents/all_inclusive_package.txt`

`DocumentAgent` kritik politika soruları için önce yerel hızlı arama yapar.

Örnek tetikleyiciler:

- `iptal`
- `check-in`
- `check-out`
- `all inclusive`
- `room service`
- `paket`

Bu durumda embedding çağrısı yapılmadan Git’teki dosya okunur.

Faydaları:

- Model/embedding maliyetini düşürür.
- Embedding tablosu bozuk olsa bile kritik politikaları çalışır tutar.
- Doküman sürümünü kodla beraber yönetir.

Diğer dokümanlarda:

1. Soru embedding’e çevrilir.
2. Tüm `documents` kayıtları DB’den alınır.
3. Embedding’ler JSON string’den parse edilir.
4. NumPy ile Python tarafında cosine similarity hesaplanır.
5. En iyi üç kayıt seçilir.
6. Son cevap GRM tarafından üretilir.

### 7.1 Gerçek pgvector kullanılmıyor

`schema.py` içindeki `Vector()` fonksiyonu gerçekte `Text()` döndürür. Bu nedenle extension oluşturulsa bile semantic cache ve RAG gerçek pgvector sorgusu kullanmaz.

Sonuç:

- Her cache aramasında bütün aktif cache kayıtları çekilir.
- Her RAG aramasında bütün doküman chunk’ları çekilir.
- Benzerlik Python’da tek tek hesaplanır.
- Kayıt sayısı büyüdükçe gecikme doğrusal artar.

Gelecekte gerçek `pgvector.Vector(1536)` ve DB tarafı nearest-neighbor sorgusu kullanılmalıdır.

---

## 8. Redis bağlantısı

Redis bağlantısı şu değişkenlerden kurulur:

- `REDIS_HOST`
- `REDIS_PORT`
- `REDIS_DB`
- `REDIS_PASSWORD`

Redis şu anda esas olarak:

- Session varlık kontrolü
- Session metadata cache’i

için kullanılır.

Önemli ayrım:

- Semantic cache Redis’te değildir.
- Semantic cache PostgreSQL’deki `semantic_cache` tablosundadır.
- Redis kapalı olursa uygulama çalışmaya devam eder.
- Startup sırasında Redis’e bağlanılamazsa yalnızca warning yazılır.

Gerçek `.env` dosyasında inceleme sırasında Redis parolası boştur. Bu yalnızca yerel, dışarı kapalı kullanımda kabul edilebilir.

---

## 9. Environment değişkenleri

### 9.1 Zorunlu değişkenler

Varsayılanı olmayan ve uygulamanın açılması için gerekenler:

- `DATABASE_URL`
- `OPENAI_API_KEY`
- `SECRET_KEY`

Tavily ve Redis opsiyoneldir.

### 9.2 Gruplar

| Grup | Değişkenler | Kullanım |
|---|---|---|
| Uygulama | `APP_NAME`, `APP_VERSION`, `ENVIRONMENT`, `DEBUG`, `API_HOST`, `API_PORT` | İsim, port, debug |
| DB | `DATABASE_URL`, `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW` | PostgreSQL bağlantısı |
| DB şeması | `DB_SCHEMA_CACHE_TTL_SECONDS`, `DB_SCHEMA_MAX_TABLES_PER_QUERY` | Şema cache’i ve prompt boyutu |
| OpenAI | `OPENAI_API_KEY`, `OPENAI_MODEL_PRIMARY`, `OPENAI_MODEL_ADVANCED`, `OPENAI_MODEL_EMBEDDING` | Ana model ve embedding |
| Agent modelleri | `ROUTER_AGENT_MODEL`, `DB_AGENT_MODEL`, `WEB_AGENT_MODEL`, `DOCUMENT_AGENT_MODEL`, `VISION_AGENT_MODEL`, `GRM_AGENT_MODEL` | Agent model seçimi |
| Redis | `REDIS_HOST`, `REDIS_PORT`, `REDIS_DB`, `REDIS_PASSWORD` | Session cache |
| Semantic cache | `ENABLE_SEMANTIC_CACHE`, `CACHE_TTL_SECONDS`, `SEMANTIC_CACHE_SIMILARITY_THRESHOLD` | Cache davranışı |
| Session | `SESSION_TIMEOUT_MINUTES`, `MAX_HISTORY_MESSAGES` | Oturum ve geçmiş |
| Güvenlik | `SECRET_KEY`, `JWT_SECRET`, `JWT_ALGORITHM`, `JWT_EXPIRATION_MINUTES`, `CORS_ORIGINS` | Bir bölümü uygulanmamış |
| Rate limit | `RATE_LIMIT_PER_MINUTE`, `RATE_LIMIT_PER_HOUR` | Tanımlı ama kullanılmıyor |
| Maliyet | `ENABLE_COST_TRACKING`, `COST_ALERT_THRESHOLD_USD` | Tanımlı ama uygulanmıyor |
| Dış servis | `TAVILY_API_KEY`, `BLOB_READ_WRITE_TOKEN` | Tavily kullanılıyor, Blob token kullanılmıyor |
| Log | `LOG_LEVEL`, `LOG_FILE` | Loguru ayarları |
| Zaman | `HOTEL_TIMEZONE` | Otel yerel saati |

### 9.3 İnceleme sırasındaki çalışma ayarları

Gizli değerler gösterilmeden:

- `ENVIRONMENT=development`
- `DEBUG=True`
- `API_PORT=8008`
- PostgreSQL bağlantısı tanımlı
- OpenAI anahtarı tanımlı
- Tavily anahtarı tanımlı
- Primary model: `gpt-5.4-nano`
- Advanced model: `gpt-4o`
- Embedding: `text-embedding-3-small`
- Router: `gpt-5.4-nano`
- Web: `gpt-5.4-nano`
- GRM: `gpt-5.4-nano`
- Semantic cache açık
- Similarity threshold: `0.95`
- Session timeout: 30 dakika
- Geçmiş limiti: 5 mesaj
- Redis parolası boş
- CORS listesi 8000 ve 8008 yerel adreslerini içeriyor

### 9.4 Tanımlı fakat uygulanmamış ayarlar

#### JWT

`JWT_SECRET`, `JWT_ALGORITHM`, `JWT_EXPIRATION_MINUTES` ve `SECRET_KEY` tanımlıdır. Fakat uygulamada JWT oluşturma, doğrulama veya auth middleware’i yoktur.

#### Rate limit

`RATE_LIMIT_PER_MINUTE` ve `RATE_LIMIT_PER_HOUR` tanımlıdır fakat endpoint’ler bunları kullanmaz.

#### Maliyet alarmı

`ENABLE_COST_TRACKING` ve `COST_ALERT_THRESHOLD_USD` tanımlıdır fakat threshold kontrolü veya alarm mekanizması yoktur.

#### Agent model ayarları

- `DB_AGENT_MODEL` tanımlıdır fakat DatabaseAgent fiilen primary modele düşebilir.
- `DOCUMENT_AGENT_MODEL` mevcut Document Agent cevap akışında kullanılmaz.
- `VISION_AGENT_MODEL` tanımlıdır fakat ana VisionAgent akışı bunu doğrudan kullanmaz.
- Router, Web ve GRM model ayarları bağlıdır.

### 9.5 `.env.example` eksikleri

Gerçek `.env` ile tam senkron değildir. Eksik veya ayrışan alanlar arasında:

- `APP_NAME`
- `APP_VERSION`
- `BLOB_READ_WRITE_TOKEN`
- Rate limit alanları
- Session timeout
- Cost tracking alanları
- `JWT_EXPIRATION_MINUTES`
- `LOG_FILE`
- `SEMANTIC_CACHE_SIMILARITY_THRESHOLD`

bulunur.

---

## 10. Maliyet azaltma noktaları

### 10.1 Sıfır maliyetli selamlama

“Merhaba”, “selam”, “thanks” ve “görüşürüz” gibi exact match mesajlar:

- LLM router’a gitmez.
- Agent çalışmaz.
- GRM çalışmaz.
- Hazır cevap döner.

### 10.2 Deterministik router

Router bazı açık soruları LLM’siz yönlendirir:

- Kokteyl
- Hamburger
- Etkinlik
- Dart
- Bar/pub
- Restoran yazım hataları

### 10.3 Deterministik SQL

Sık ve açık sorularda SQL modelden üretilmez:

- Dart
- Şu anki etkinlikler
- Bugünkü etkinlikler
- Kokteyl önerisi
- Hamburger araması
- Ana restoran kahvaltı menüsü
- A-la-carte/snack/ana restoran saatleri

Bu yollarda şema introspection ve SQL üretim modeli atlanabilir.

### 10.4 DB özet modelinin kaldırılması

Eski yaklaşım:

```text
SQL modeli → DB satırları → DB özet modeli → GRM modeli
```

Yeni yaklaşım:

```text
SQL → Küçültülmüş ham satırlar → Deterministik formatter veya GRM
```

DB sorularında bir model çağrısı azaltılmıştır.

### 10.5 Deterministik DB cevapları

Türkçe ve İngilizce, en fazla 30 satırlık basit sonuçlarda GRM tamamen atlanır.

### 10.6 Preprocess modelini atlama

Geçmiş olsa bile yeni mesaj yeterince bağımsızsa condense çağrısı yapılmaz.

### 10.7 Yerel politika hızlı yolu

İptal, check-in ve paket sorularında embedding çağrısı yapılmadan doğrulanmış yerel doküman okunur.

### 10.8 Şema prompt’unu küçültme

Canlı DB şemasının tamamı yerine en fazla 12 ilgili tablo modele gönderilir.

### 10.9 Satır ve alan küçültme

- SQL maksimum 100 satır.
- GRM’e maksimum 30 satır.
- Metin alanları maksimum 200 karakter.

### 10.10 Agent paralelliği

DB ve Document gibi agent’lar paralel çalıştırılır. Bu maliyeti doğrudan azaltmasa da kullanıcı gecikmesini azaltır.

### 10.11 Semantic cache

Sadece statik cevaplar cache’e girer:

- Dinamik DB cevapları cache edilmez.
- Rezervasyon cache edilmez.
- Etkinlik, menü, web ve şikâyet cache edilmez.
- Dil cache kapsamına dahildir.

### 10.12 Cloud Run

Deployment önerisi:

- `min instances = 0`
- `max instances = 2`
- 512 MiB RAM
- Redis opsiyonel

Boşta instance maliyeti azalır; karşılığı cold-start gecikmesidir.

---

## 11. Yaklaşık harici çağrı haritası

| Soru türü | Muhtemel çağrı |
|---|---|
| Basit selam | 0 model |
| Fast-route + deterministik DB | 0 model + 1 DB |
| Normal DB sorusu | Router + SQL modeli; formatter uygunsa GRM yok |
| Takip DB sorusu | Preprocess + Router + SQL; gerekirse GRM |
| Yerel politika sorusu | Router + GRM; embedding yok |
| Genel RAG sorusu | Router + embedding + GRM |
| Web sorusu | Router + query expansion + 2 Tavily + web cevap modeli + GRM |
| Görsel JSON yolu | Vision; çoğu durumda GRM atlanabilir |
| Görsel streaming yolu | Vision + GRM |
| Sesli soru | Whisper + chat akışı + TTS |

En pahalı mevcut akış web aramasıdır. Web Agent sorgu genişletir, iki Tavily isteği yapar, sonuçları modelle cevaplaştırır ve Orchestrator bu cevabı tekrar GRM’e gönderir.

---

## 12. Maliyet raporlamasındaki eksikler

Ekranda görünen `cost_usd` tam gerçek maliyet olmayabilir:

1. Semantic cache lookup embedding maliyeti toplam cevaba eklenmez.
2. Dil tespitinin LLM fallback maliyeti preprocess sonucuna taşınmaz.
3. Web query expansion maliyeti Web Agent toplamına eklenmez.
4. Streaming GRM maliyeti yalnızca tahmini output token üzerinden hesaplanır.
5. Streaming token sayısı `len(text) // 4` ile tahmin edilir.
6. Whisper ve TTS maliyetleri chat session toplamına bağlanmaz.
7. Model adı pricing tablosunda yoksa maliyet `0.0` döner.
8. Fiyat tablosu elle yazılmıştır ve otomatik güncellenmez.

Doğru maliyet sistemi her harici çağrı için şu alanları tutmalıdır:

```text
request_id
session_id
agent
provider
model
input_tokens
output_tokens
audio_seconds
characters
provider_cost
started_at
completed_at
```

---

## 13. Mevcut güvenlik kontrolleri

- `.env` Git tarafından ignore edilir.
- Docker image’e `.env` alınmaz.
- PostgreSQL bağlantısında SSL zorlanır.
- İş SQL’i read-only çalışır.
- SQL statement timeout vardır.
- Maksimum satır limiti vardır.
- Private tablo listesi vardır.
- Rezervasyon için kod ve soyadı gerekir.
- Telefon, email ve notes SQL’de yasaktır.
- Prompt injection için deterministik filtre vardır.
- Frontend cevapları HTML’e basmadan escape eder.
- Frontend görsel boyutunu 5 MB ile sınırlar.
- Ses dosyası upload endpoint’i 25 MB kontrolü yapar.
- CORS origin listesi environment’tan gelir.
- Log rotation ve retention vardır.

---

## 14. Kritik güvenlik açıkları

### P0 — Kimlik doğrulaması yok

Bütün endpoint’ler kullanıcı doğrulaması olmadan erişilebilir.

Özellikle session API:

- Tüm session’ları listeleyebilir.
- Bir session’ı okuyabilir.
- Mesajlarını okuyabilir.
- Session’ı bitirebilir.

Cloud Run servisi unauthenticated açılırsa internetteki herhangi biri bu endpoint’leri çağırabilir.

Çözüm:

- Public chat için sınırlı guest token.
- Admin/session listeleme için JWT veya Cloud Identity.
- Session ownership kontrolü.
- Session list endpoint’ini admin router’a taşıma.

### P0 — Rate limiting yok

Sonuç:

- Kötü niyetli kullanıcı OpenAI harcaması oluşturabilir.
- TTS ve Whisper endpoint’leri kötüye kullanılabilir.
- Tavily kotası tüketilebilir.
- Büyük base64 payload’lar belleği zorlayabilir.

Rate limit boyutları:

- IP
- Session
- Guest/API token
- TTS karakteri
- STT dosya boyutu ve dakika
- Vision payload boyutu
- Günlük maliyet tavanı

### P0 — Streaming güvenlik akışı eksik

Normal JSON yolunda `safety_response` özel olarak işlenir. Streaming yolunda aynı güvenlik sonucu doğrudan ele alınmadığı için akış GRM’e devam edebilir.

Frontend yazılı mesajlarda streaming endpoint’ini kullandığından bu kritik bir sorundur.

### P0 — DB erişimi allowlist değil

Yeni bir tablo canlı DB’ye eklenip `PRIVATE_TABLES` listesine yazılmazsa AI tarafından keşfedilebilir. Explicit allowlist kullanılmalıdır.

### P0 — DB ve log dosyaları Git’te

`hotel_ai.db` içinde chat, rezervasyon ve agent log kayıtları vardır. Log dosyaları da takip edilir. Git takibinden ve gerekiyorsa Git geçmişinden çıkarılmalıdır.

### P0 — `DEBUG=True`

SQLAlchemy `echo=settings.DEBUG` kullandığı için SQL ifadeleri loglara yazılabilir. Üretimde:

```env
ENVIRONMENT=production
DEBUG=False
```

olmalıdır.

### P1 — Hata detayları kullanıcıya dönebilir

Exception metinleri API cevabına eklenebilmektedir. Kullanıcıya genel hata, loga ayrıntı verilmelidir.

### P1 — Debug bilgileri API cevabında

Chat cevabı router, agent response, SQL, document excerpt ve web source gibi iç detaylar taşıyabilir. Bunlar yalnız admin/debug modunda dönmelidir.

### P1 — Backend görsel boyut kontrolü yok

Frontend 5 MB sınırı uygular fakat API doğrudan çağrılabilir. Backend’de payload, MIME, piksel boyutu ve URL protokolü doğrulanmalıdır.

### P1 — Base64 görsel format hatası

Frontend tam data URI saklar:

```text
data:image/jpeg;base64,...
```

Vision Agent bunun başına tekrar `data:image/jpeg;base64,` ekleyebilir. Frontend yalnız virgülden sonraki base64 bölümünü göndermeli veya backend data URI’yi olduğu gibi kullanmalıdır.

### P1 — Session geçmişi kalıcı

`SESSION_TIMEOUT_MINUTES` yalnızca Redis TTL’sidir. PostgreSQL mesajları otomatik silinmez. Retention ve anonimleştirme politikası gerekir.

### P1 — CORS auth değildir

CORS yalnızca tarayıcı davranışını sınırlar; curl, bot ve backend istemcileri engellemez.

---

## 15. Frontend bağlantıları

Frontend tek bir `frontend/index.html` dosyasında şunları içerir:

- HTML
- CSS
- JavaScript
- Chat
- Streaming parser
- Debug panel
- Görsel yükleme
- Ses kaydı
- STT
- TTS

API bağlantısı:

```javascript
const API_BASE = '/api';
```

Frontend backend ile aynı origin altında çalışmayı bekler.

Metin mesajı:

```text
POST /api/chat/stream
```

Ses akışı:

```text
POST /api/voice/speech-to-text
        ↓
POST /api/chat/
        ↓
POST /api/voice/text-to-speech/audio
```

Tek bir voice-chat endpoint’i yoktur; frontend üç isteği sırayla çağırır.

### 15.1 Docker/frontend uyuşmazlığı

`.dockerignore` içinde `frontend/` image dışına çıkarılır. Fakat FastAPI `/chat` endpoint’i `frontend/index.html` sunmaya çalışır.

Sonuç:

- Yerelde `/chat` çalışır.
- Mevcut Docker image’da frontend bulunmayabilir.

Frontend gerçekten ayrı Vercel projesinde çalışacaksa FastAPI `/chat` ve repo içindeki frontend geliştirme aracı olarak işaretlenmelidir.

Deployment dokümanındaki `AI_BACKEND_URL` bu repo içindeki frontend tarafından okunmaz; başka Vercel projesine aittir.

---

## 16. Gerçek API endpoint’leri

### Uygulama

| Method | Endpoint | Görev |
|---|---|---|
| GET | `/` | Uygulama bilgisi |
| GET | `/chat` | Yerel frontend |
| GET | `/health` | DB ve Redis sağlık kontrolü |
| GET | `/docs` | Swagger |
| GET | `/redoc` | ReDoc |

### Chat

| Method | Endpoint | Görev |
|---|---|---|
| POST | `/api/chat/` | Normal JSON chat |
| POST | `/api/chat/stream` | NDJSON streaming chat |
| GET | `/api/chat/test` | Chat router test endpoint’i |

### Session

| Method | Endpoint |
|---|---|
| POST | `/api/sessions/` |
| GET | `/api/sessions/` |
| GET | `/api/sessions/{session_id}` |
| GET | `/api/sessions/{session_id}/messages` |
| DELETE | `/api/sessions/{session_id}` |

### Voice

| Method | Endpoint |
|---|---|
| GET | `/api/voice/info` |
| POST | `/api/voice/speech-to-text` |
| POST | `/api/voice/speech-to-text/file` |
| POST | `/api/voice/text-to-speech` |
| POST | `/api/voice/text-to-speech/audio` |

README ile uyuşmayan noktalar:

- `/api/voice/chat` yoktur.
- `/api/voice/transcribe` yoktur.
- `/api/voice/synthesize` yoktur.
- Session `/history` ve `/stats` endpoint’leri yoktur.
- `/metrics` yoktur.

---

## 17. Dış servis bağlantıları

| Servis | Kod | Kullanım |
|---|---|---|
| OpenAI | `backend/services/openai_service.py` | Chat, embedding, vision, STT, TTS |
| Tavily | `backend/agents/web_agent.py` | Güncel web araması |
| Neon/PostgreSQL | `backend/models/database.py` | İş verisi, sohbet, cache, RAG |
| Redis | `backend/models/redis_client.py` | Session cache |
| GitHub | `origin` remote | Kaynak kod ve Cloud Build trigger |
| Cloud Run | `DEPLOY-CLOUDRUN.md` | Backend hosting |
| Vercel | Deployment dokümanı | Harici hotel QR frontend’i |

---

## 18. Deployment

### 18.1 Docker

Dockerfile akışı:

1. Python 3.12 slim
2. `requirements.txt` kopyalama
3. Dependency kurulumu
4. Repo kopyalama
5. Uvicorn başlatma

Cloud Run’ın verdiği `PORT` kullanılır:

```text
uvicorn backend.api.main:app --host 0.0.0.0 --port ${PORT:-8080}
```

Dependency katmanının önce kopyalanması build cache’i açısından doğru bir optimizasyondur.

### 18.2 Cloud Run

```text
GitHub main push
    ↓
Cloud Build
    ↓
Docker image
    ↓
Cloud Run revision
    ↓
Neon PostgreSQL
```

### 18.3 Yerel Docker Compose

`docker-compose.yml` şunları başlatır:

- PostgreSQL + pgvector image
- Redis

Riskler:

- PostgreSQL parolası kaynak kodda `password`.
- Redis parolasız.
- `database.py` bütün PostgreSQL bağlantılarında SSL’i zorlar.
- Yerel PostgreSQL SSL sunmuyorsa bağlantı başarısız olabilir.

Yerel ve cloud bağlantıları için `DB_REQUIRE_SSL` gibi ayrı bir ayar kullanılmalıdır.

---

## 19. Test ve değerlendirme durumu

İnceleme sırasında:

- Golden dataset doğrulaması: **320/320 geçerli**
- Odaklanmış testler: **41 test geçti**
- Pytest cache izin uyarısı vardı; test sonucunu etkilemedi.

Golden dağılımı:

| Suite | Senaryo |
|---|---:|
| Factual | 120 |
| Ambiguity | 60 |
| Multilingual | 50 |
| Multi-turn | 30 |
| Safety | 30 |
| Capability | 20 |
| Outage | 10 |
| Toplam | 320 |

Diller:

- Türkçe: 146
- İngilizce: 36
- Almanca: 36
- Rusça: 35
- Arapça: 35
- Fransızca: 32

CI workflow:

- Dataset’i yeniden üretir.
- Git diff kontrolü yapar.
- 320 case yapısını doğrular.
- Evaluation framework testini çalıştırır.

CI şu anda:

- Bütün unit testleri çalıştırmaz.
- Canlı PostgreSQL test etmez.
- OpenAI entegrasyonunu test etmez.
- Streaming güvenlik eşitliğini test etmez.
- Auth/rate-limit testi içermez.
- Tavily, voice ve vision entegrasyonlarını release gate yapmaz.

README’deki `%55.6` test pass rate eski bir rapordur ve güncel sonucu ifade etmez.

---

## 20. Dokümantasyon tutarsızlıkları

| Konu | Gerçek durum |
|---|---|
| Port | Gerçek `.env`: 8008; çoğu doküman: 8000 |
| Redis | Kodda opsiyonel; README’nin bir kısmında zorunlu |
| Voice endpoint’leri | README ile kod uyuşmuyor |
| Session history/stats | README’de var, kodda yok |
| Metrics | Dokümanda planlanmış, kodda yok |
| pgvector | Extension açılıyor ama embedding kolonları TEXT |
| Frontend | FastAPI sunuyor fakat Docker frontend’i dışlıyor |
| Cloud Run env example | Dokümanda geçiyor ama dosya yok |
| README doküman linkleri | Bazı hedef dosyalar yok |
| GitHub Issues linki | README eski `dosi_bot` reposuna işaret ediyor |
| MAX_HISTORY | Settings 8, gerçek `.env` 5, eski doküman 2 diyor |
| Tablo oluşturma | Yalnız import edilmiş ORM modelleri için geçerli |

---

## 21. Özellik geliştirirken dosya haritası

### 21.1 Yeni intent

Örnek: `transport_query`

1. `backend/agents/router_agent.py` — intent tanımı
2. Router prompt’u
3. `route_map`
4. `backend/services/hotel_data_catalog.py` — intent → tablo
5. DB Agent tablo notları veya deterministik SQL
6. GRM suggestion’ları
7. Golden dataset
8. Unit test

### 21.2 Yeni DB tablosu

1. Migration yaz.
2. Canlı DB’ye uygula.
3. Misafire açık olacaksa allowlist’e ekle.
4. Private ise private listeye ekle.
5. Intent mapping ekle.
6. SQL güvenlik testi yaz.
7. Formatter etiketlerini ekle.
8. Veri kalite testi yaz.
9. Golden senaryo ekle.

### 21.3 Yeni API endpoint’i

1. Request/response modeli: `backend/models/schemas.py`
2. Route: `backend/api/routes`
3. Router include: `backend/api/main.py`
4. Auth dependency
5. Rate limit
6. Test
7. Swagger açıklaması

### 21.4 Yeni politika dokümanı

1. `data/documents` içine dosya
2. `DocumentAgent._LOCAL_DOCUMENTS`
3. Trigger kelimeleri
4. `ingest_documents.py`
5. Doküman versiyonu
6. Policy golden testleri

### 21.5 Frontend değişikliği

Şu anda tamamı `frontend/index.html` içindedir. Büyüdüğünde önerilen yapı:

```text
frontend/
  index.html
  styles.css
  api.js
  chat.js
  voice.js
  image.js
  session.js
```

### 21.6 Yeni environment değişkeni

1. `settings.py`
2. `.env.example`
3. Cloud Run Secret/Variable
4. Deployment dokümanı
5. Startup validation
6. Gerçek kullanım kodu
7. Test

Sadece `.env` dosyasına değişken eklemek yeterli değildir.

---

## 22. Önerilen geliştirme sırası

### P0 — Geliştirmeden önce

1. Detached HEAD’den branch oluştur.
2. Mevcut değişiklikleri commit et.
3. `hotel_ai.db` ve logları Git takibinden çıkar.
4. Üretim için `DEBUG=False` yap.
5. Session endpoint’lerine authentication koy.
6. Rate limiting ekle.
7. Streaming safety gate’i düzelt.
8. DB tablo keşfini allowlist yap.
9. API’den production SQL/agent debug çıktısını kaldır.
10. Secret’ların Git geçmişine girip girmediğini denetle.

### P1 — Mimariyi sağlamlaştır

1. Normal ve streaming cevabı tek ortak pipeline’a bağla.
2. Alembic migration altyapısı ekle.
3. Canlı DB şeması ile ORM’i eşitle.
4. Gerçek pgvector kolonlarına geç.
5. Frontend base64 görsel hatasını düzelt.
6. Backend görsel/ses payload limitlerini uygula.
7. Session ve message retention job ekle.
8. Maliyet event tablosu ekle.
9. Per-agent model environment bağlantılarını düzelt.
10. Dokümantasyonu gerçek endpoint’lerle eşitle.

### P2 — Gerçek concierge

1. NL-to-SQL yerine parametrik araçlar:
   - `search_menu`
   - `get_restaurant_hours`
   - `find_reservation`
   - `list_events`
   - `get_facility_info`
   - `search_room_service`
2. Onaylı işlem araçları:
   - Oda servisi siparişi
   - Teknik destek talebi
   - Housekeeping talebi
   - Personel handoff
   - Rezervasyon değişikliği talebi
3. İşlemden önce kullanıcı onayı.
4. Her işlem için audit log.
5. Otel çalışanı paneli.
6. Çok otelli yapı için `hotel_id`.
7. Row-level security veya tenant filtresi.
8. Kullanıcı geri bildirimi ve tracing.

---

## 23. Yerel çalıştırma

Projeyi kök dizinden çalıştırmak en güvenli yöntemdir:

```powershell
.\venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Mevcut `.env` portuna göre:

- Chat: `http://localhost:8008/chat`
- Swagger: `http://localhost:8008/docs`
- Health: `http://localhost:8008/health`

Redis:

```powershell
docker compose up -d redis
```

Test:

```powershell
python run_evals.py validate
python -m pytest -q -p no:cacheprovider
```

Canlı eval harici API ve maliyet oluşturabilir:

```powershell
python run_evals.py live --profiles baseline --limit 25
```

---

## 24. Son değerlendirme

Projenin güçlü tarafları:

- Deterministik fast path’ler
- Dinamik veride cache’i kapatma
- Kaynak temelli cevap politikası
- Read-only SQL
- Takip sorularını bağımsızlaştırma
- Agent paralelliği
- Ham DB satırlarını doğrudan kullanma
- Yerel doğrulanmış dokümanlar
- Çok dilli golden evaluation

En büyük sorun, bazı üretim özelliklerinin yalnızca ayar olarak var görünmesidir:

- JWT environment’ı var ama auth yok.
- Rate limit değerleri var ama limiter yok.
- Cost threshold var ama alarm yok.
- pgvector var deniyor ama kolonlar TEXT.
- Per-agent model ayarları var ama bazı agent’lara bağlı değil.
- `/chat` var ama Docker frontend’i dışlıyor.
- Session yönetimi var ama erişim sahipliği yok.

Önerilen ana yaklaşım:

> Önce güvenlik ve veri sınırlarını sağlamlaştır; sonra streaming ve normal yolu birleştir; ardından migration ve gerçek pgvector altyapısını kur; en son işlem yapan concierge araçlarına geç.

Bu sırayla ilerlenirse mevcut kod çöpe atılmadan güvenli ve satışa hazır bir otel asistanına dönüştürülebilir.

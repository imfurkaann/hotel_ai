# 🏨 Dosi Bot - AI-Powered Hotel Assistant

Oteller için sesli ve chat tabanlı, veritabanı ve doküman destekli çok dilli misafir asistanı.

## 🚀 Özellikler

- ✅ **Multi-Agent Sistem**: Router, Database, Web Search, Document (RAG), Vision, Voice, Guest Relationship Manager (7 agent)
- ✅ **Sesli & Chat Desteği**: OpenAI Whisper (STT) + TTS API
- ✅ **Akıllı Caching**: Redis ile 3 katmanlı cache stratejisi
- ✅ **Model Karşılaştırması**: Mevcut model ile düşük maliyetli ve dengeli adaylar için ölçümlü A/B altyapısı
- ✅ **Session Yönetimi**: Chat geçmişi ve bağlam koruması
- ✅ **Detaylı Logging**: Performans ve maliyet takibi
- ✅ **RAG Document Store**: Otel politikaları, menüler, FAQ'ler
- ✅ **Database Integration**: Rezervasyon, menü, oda bilgileri
- ✅ **Multi-Language Evaluation**: TR, EN, DE, RU, AR, FR
- ✅ **Release Gates**: Dil, gerçek bilgi, kaynak, PII, sahte işlem iddiası, gecikme ve maliyet kontrolleri

## 📁 Proje Yapısı

```
hotel_ai/
├── backend/
│   ├── api/              # FastAPI endpoints
│   ├── agents/           # Uzman AI agentları
│   ├── models/           # SQLAlchemy models
│   ├── services/         # Business logic
│   ├── config/           # Configuration
│   └── utils/            # Helper functions
├── frontend/             # Web UI
├── data/                 # Documents, embeddings
├── evals/                # 320 senaryoluk golden değerlendirme seti
├── requirements.txt
├── .env.example
└── README.md
```

## 🛠️ Kurulum

### 1. Virtual Environment Oluştur

```bash
python -m venv venv
.\venv\Scripts\activate  # Windows
source venv/bin/activate  # Linux/Mac
```

### 2. Bağımlılıkları Yükle

```bash
pip install -r requirements.txt
```

### 3. Environment Ayarları

```bash
cp .env.example .env
# .env dosyasını düzenleyin ve gerekli API key'leri ekleyin:
# - OPENAI_API_KEY (zorunlu)
# - TAVILY_API_KEY (web search için - opsiyonel)
# - DATABASE_URL (production için PostgreSQL)
# - REDIS_HOST, REDIS_PORT (cache için)
```

### 4. Redis Başlat (Zorunlu)

```bash
# Docker ile (önerilir)
docker run -d -p 6379:6379 redis:latest

# Veya yerel kurulum
redis-server
```

### 5. Database Seed

```bash
# Otel verilerini yükle (SQLite için)
python seed_hotel_data.py

# RAG dökümanlarını yükle
python ingest_documents.py
```

### 6. Uygulamayı Başlat

```bash
# Quick start
python run.py

# Veya manuel
cd backend
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

## 📊 Agent Mimarisi

```
User Input → Router Agent → [DB/Web/Document/Vision Agents] → GRM Agent → Response
```

### Agent'lar

1. **Router Agent**: Intent classification & routing (GPT-4o-mini)
2. **Database Agent**: Şema-kısıtlı SQL üretimi, güvenlik doğrulaması ve salt okunur sorgular
3. **Web Search Agent**: Real-time info (Tavily API)
4. **Document Agent**: RAG system, hotel policies & FAQs
5. **Vision Agent**: Image analysis, food calorie calculation (GPT-4o)
6. **Voice Agent**: Speech-to-Text (Whisper) + Text-to-Speech
7. **GRM Agent**: Kaynakları birleştiren, misafirin dilinde son cevap üreten agent

## 🧪 Satış Öncesi Değerlendirme

```bash
python run_evals.py validate
python run_evals.py live --profiles baseline --limit 25
```

Production modeli ve performans iddiaları yalnızca güncel golden değerlendirme
sonuçlarına göre kabul edilir. Ayrıntılar için [evals/README.md](evals/README.md).
## 🔧 Teknoloji Stack

- **Backend**: FastAPI, SQLAlchemy, async OpenAI SDK
- **Database**: SQLite (dev), PostgreSQL + pgvector (production)
- **Cache**: Redis (3-layer caching strategy)
- **AI Models**:
  - GPT-4o-mini (primary, cost-efficient)
  - GPT-4o (mevcut vision/advanced baseline; model değişimi eval kapılarına bağlı)
  - GPT-5.4-nano / GPT-5.6-luna (yalnızca A/B aday profilleri)
  - Whisper (Speech-to-Text)
  - TTS (Text-to-Speech)
- **Search**: Tavily API (web search)
- **Monitoring**: Loguru, custom performance tracking

## 📝 API Endpoints

```
POST   /api/chat                      # Chat mesajı gönder
POST   /api/voice/chat                # Sesli mesaj gönder (STT + Chat + TTS)
POST   /api/voice/transcribe          # Sadece STT (ses → metin)
POST   /api/voice/synthesize          # Sadece TTS (metin → ses)
GET    /api/sessions/{id}             # Session detayı
GET    /api/sessions/{id}/history     # Chat geçmişi
GET    /api/sessions/{id}/stats       # Session istatistikleri
POST   /api/sessions                  # Yeni session oluştur
GET    /health                        # Health check
GET    /docs                          # API documentation (Swagger)
```

## 🧪 Test

```bash
# Tüm testler
pytest

# Performance test
python test_performance.py

# Full simulation (50 queries)
python test_full_simulation.py

# Multi-language test
python test_multilanguage.py
```

## 📈 Performance Metrics

- **Test Pass Rate**: 55.6% (10/18 tests)
- **Average Latency**: 2,060ms
- **Restaurant Queries**: 1,653ms (↓67% improvement)
- **Bar Queries**: 1,643ms (↓76% improvement)
- **Room Queries**: 1,944ms (↓59% improvement)
- **Database Agent**: 50ms (99% faster, LLM eliminated)

## 📚 Dokümantasyon

- **[QUICKSTART.md](QUICKSTART.md)** - Hızlı başlangıç rehberi
- **[FRONTEND_DEVELOPER_GUIDE.md](FRONTEND_DEVELOPER_GUIDE.md)** - Frontend developer için API & tech stack
- **[PRODUCTION_CHECKLIST.md](PRODUCTION_CHECKLIST.md)** - Production deployment rehberi
- **[MULTILANGUAGE_README.md](MULTILANGUAGE_README.md)** - Multi-language support detayları
- **[VOICE_AGENT_SETUP.md](VOICE_AGENT_SETUP.md)** - Voice agent kurulum
- **[OPTIMIZATION_COMPLETED.md](OPTIMIZATION_COMPLETED.md)** - Performance optimization detayları

## 🔐 Güvenlik

- Environment variables (.env)
- CORS configuration
- Redis cache security
- API rate limiting (planned)
- JWT authentication (planned)

## 📞 Destek & İletişim

- **GitHub Issues**: [github.com/imfurkaann/dosi_bot/issues](https://github.com/imfurkaann/dosi_bot/issues)
- **Developer**: @imfurkaann

## 📄 Lisans

MIT License

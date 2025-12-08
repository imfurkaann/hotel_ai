# 🏨 Hotel AI Assistant

Oteller için sesli ve chat tabanlı akıllı asistan sistemi. LangGraph multi-agent mimarisi ile optimize edilmiş maliyet ve yüksek performans.

## 🚀 Özellikler

- ✅ **Multi-Agent Sistem**: Router, Database, Web Search, Document (RAG), Vision, Guest Relationship Manager
- ✅ **Sesli & Chat Desteği**: OpenAI Realtime API veya Whisper STT + TTS
- ✅ **Akıllı Caching**: Redis ile 3 katmanlı cache stratejisi
- ✅ **Maliyet Optimizasyonu**: GPT-4o-mini primary, GPT-4o fallback
- ✅ **Session Yönetimi**: Chat geçmişi ve bağlam koruması
- ✅ **Detaylı Logging**: Performans ve maliyet takibi
- ✅ **RAG Document Store**: Otel politikaları, menüler, FAQ'ler
- ✅ **Database Integration**: Rezervasyon ve misafir bilgileri

## 📁 Proje Yapısı

```
hotel_ai/
├── backend/
│   ├── api/              # FastAPI endpoints
│   ├── agents/           # LangGraph agents
│   ├── models/           # SQLAlchemy models
│   ├── services/         # Business logic
│   ├── config/           # Configuration
│   └── utils/            # Helper functions
├── frontend/             # Web UI
├── data/                 # Documents, embeddings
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
# .env dosyasını düzenleyin ve API key'leri ekleyin
```

### 4. Database Oluştur

```bash
# PostgreSQL yüklü olmalı
createdb hotel_ai
```

### 5. Database Migration

```bash
cd backend
alembic upgrade head
```

### 6. Uygulamayı Başlat

```bash
cd backend
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

## 📊 Agent Mimarisi

```
User Input → Router Agent → [DB/Web/Document/Vision Agents] → GRM Agent → Response
```

### Agent'lar

1. **Router Agent**: Intent classification (GPT-4o-mini)
2. **Database Agent**: SQL queries, rezervasyon bilgileri
3. **Web Search Agent**: Güncel bilgiler (Tavily API)
4. **Document Agent**: RAG sistemi, otel politikaları
5. **Vision Agent**: Görsel analiz, kalori hesaplama (GPT-4o)
6. **GRM Agent**: Master orchestrator, profesyonel cevaplar

## 💰 Maliyet Tahmini

- **Günlük** (1000 kullanıcı, 10 mesaj): ~$5-7
- **Aylık**: ~$120-170 (cache optimizasyonu ile)
- **Ortalama cevap süresi**: 800ms - 1.5s

## 🔧 Teknoloji Stack

- **Backend**: FastAPI, LangGraph, LangChain
- **Database**: PostgreSQL + pgvector, Redis
- **AI**: OpenAI (GPT-4o-mini/GPT-4o), Whisper, TTS
- **Search**: Tavily API
- **Monitoring**: Prometheus, Loguru

## 📝 API Endpoints

```
POST   /api/chat              # Chat mesajı gönder
POST   /api/voice             # Sesli mesaj gönder
GET    /api/sessions          # Session listesi
GET    /api/sessions/{id}     # Session detayı
DELETE /api/sessions/{id}     # Session sil
GET    /api/health            # Health check
GET    /api/metrics           # Prometheus metrics
```

## 🧪 Test

```bash
pytest
```

## 📈 Monitoring

- **Logs**: `logs/hotel_ai.log`
- **Metrics**: `http://localhost:8000/metrics`
- **API Docs**: `http://localhost:8000/docs`

## 🔐 Güvenlik

- JWT authentication
- Rate limiting (10 req/min)
- CORS configuration
- Environment variables

## 📞 Destek

Sorularınız için: [email]

## 📄 Lisans

MIT License

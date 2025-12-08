# Hotel AI Assistant - Başlangıç Rehberi

## 🚀 Hızlı Başlangıç

### 1. Virtual Environment Oluştur ve Aktifleştir

```powershell
# Virtual environment oluştur
python -m venv venv

# Aktifleştir (Windows)
.\venv\Scripts\activate
```

### 2. Bağımlılıkları Yükle

```powershell
pip install -r requirements.txt
```

### 3. Environment Değişkenlerini Ayarla

`.env` dosyasını açın ve aşağıdaki değerleri düzenleyin:

```env
# ZORUNLU: OpenAI API Key
OPENAI_API_KEY=sk-your-actual-api-key-here

# Diğer ayarlar varsayılan değerlerle çalışır
```

**OpenAI API Key nasıl alınır:**

1. <https://platform.openai.com/> adresine gidin
2. API Keys > Create new secret key
3. Key'i kopyalayıp `.env` dosyasına yapıştırın

### 4. Redis'i Başlat (Opsiyonel - Cache için)

```powershell
# Docker ile (önerilir)
docker-compose up -d redis

# VEYA manuel Redis kurulumu
# https://redis.io/download
```

**Not:** Redis olmadan da çalışır, sadece cache özelliği devre dışı kalır.

### 5. Uygulamayı Başlat

```powershell
cd backend
python -m uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

### 6. Test Arayüzünü Aç

Tarayıcınızda şu adresleri açın:

- **Test Chat UI**: <http://localhost:8000/../frontend/index.html>
- **API Docs**: <http://localhost:8000/docs>
- **Health Check**: <http://localhost:8000/health>

## 📡 API Kullanımı

### Chat Mesajı Gönder

```bash
curl -X POST "http://localhost:8000/api/chat/" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Merhaba, rezervasyonumu kontrol edebilir misiniz?"
  }'
```

### Session Oluştur

```bash
curl -X POST "http://localhost:8000/api/sessions/" \
  -H "Content-Type: application/json" \
  -d '{
    "channel": "chat"
  }'
```

### Session Listele

```bash
curl -X GET "http://localhost:8000/api/sessions/"
```

## 🔧 Sorun Giderme

### "ModuleNotFoundError" Hatası

```powershell
# Virtual environment'ın aktif olduğundan emin olun
.\venv\Scripts\activate

# Bağımlılıkları tekrar yükleyin
pip install -r requirements.txt
```

### "Database connection failed"

SQLite kullanıyorsanız otomatik oluşturulur. PostgreSQL için:

```powershell
# Docker ile
docker-compose up -d postgres

# Database oluştur
python -c "from backend.models.database import init_db; import asyncio; asyncio.run(init_db())"
```

### "OpenAI API Error"

- API key'in doğru olduğundan emin olun
- Hesabınızda kredi olduğunu kontrol edin
- Rate limit'e takılmış olabilirsiniz (biraz bekleyin)

## 🌐 Web Sitenize Entegrasyon

### JavaScript ile Entegrasyon

```javascript
// Chat mesajı gönder
async function sendChatMessage(message) {
  const response = await fetch('http://localhost:8000/api/chat/', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      session_id: sessionId, // null for new session
      message: message
    })
  });
  
  return await response.json();
}
```

### CORS Ayarları

`.env` dosyasında sitenizin domain'ini ekleyin:

```env
CORS_ORIGINS=http://localhost:8000,https://yourdomain.com
```

### iframe Entegrasyonu

```html
<iframe 
  src="http://localhost:8000/../frontend/index.html" 
  width="400" 
  height="600"
  style="border: none; border-radius: 10px; box-shadow: 0 4px 6px rgba(0,0,0,0.1);"
></iframe>
```

## 📊 Monitoring

### Logs

```powershell
# Log dosyasını takip et
Get-Content logs/hotel_ai.log -Wait -Tail 50
```

### Metrics

- **Prometheus**: <http://localhost:8000/metrics> (eklenecek)
- **Health Check**: <http://localhost:8000/health>

## 🔐 Production'a Alırken

1. **Environment değişkenlerini güncelle:**

```env
ENVIRONMENT=production
DEBUG=False
SECRET_KEY=<güçlü-bir-key-oluştur>
DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db
```

2. **HTTPS kullan** (Let's Encrypt ile)

3. **Rate limiting aktif et**

4. **Güvenlik headers ekle**

5. **Log dosyalarını rotate et**

## 📚 Daha Fazla Bilgi

- **API Dokümantasyonu**: <http://localhost:8000/docs>
- **README.md**: Proje hakkında detaylı bilgi
- **OpenAI Docs**: <https://platform.openai.com/docs>

## 💡 İpuçları

1. **Development modda** her kod değişikliğinde otomatik restart olur (`--reload`)
2. **Cache'i aktif edin** (Redis gerektirir) - benzer sorulara anında cevap
3. **Semantic cache** için `.env` dosyasında `ENABLE_SEMANTIC_CACHE=True` yapın
4. **Token kullanımını** `/health` endpoint'inden takip edin
5. **Frontend'i customize edin** - `frontend/index.html` dosyasını düzenleyin

## 🆘 Yardım

Sorun yaşıyorsanız:

1. `logs/hotel_ai.log` dosyasını kontrol edin
2. `/health` endpoint'ine istek atın
3. API docs'ta test edin: `/docs`
4. GitHub Issues açın veya destek isteyin

Başarılar! 🚀

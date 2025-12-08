# 🚀 Production Deployment Checklist

## ✅ TAMAMLANAN İYİLEŞTİRMELER

### Performance Optimizations (COMPLETED)

- ✅ **Database Query Optimization**: N+1 problem çözüldü, SELECT kolonları optimize edildi
- ✅ **LLM Summary Elimination**: DB agent artık LLM kullanmadan Python ile format yapıyor (3.5s → 50ms)
- ✅ **Conversation History**: 5 mesaj → 2 mesaj (500-800 token tasarrufu)
- ✅ **Connection Pool**: pool_size=20, max_overflow=10
- ✅ **Kids Club Format**: JSON yerine okunabilir Türkçe format

### Test Results (Latest)

- ✅ **Pass Rate**: 55.6% (10/18 tests)
- ✅ **Avg Latency**: 2,060ms (hedef: <2,500ms) ✅
- ✅ **Restaurant Queries**: 1,653ms (↓67%)
- ✅ **Bar Queries**: 1,643ms (↓76%)
- ✅ **Room Queries**: 1,944ms (↓59%)
- ⚠️ **Policy Queries**: 3,836ms (document agent LLM hala yavaş)
- ⚠️ **Greeting Fast-path**: 1,064ms (hedef: <100ms)

---

## ⚠️ KRİTİK SORUNLAR (CANLIYA ALMADAN ÖNCE DÜZELTİLMELİ)

### 1. 🔴 Redis Çalışmıyor

**Sorun**: Backend loglarında `Redis set error: 'NoneType' object has no attribute 'setex'`
**Etki**: Cache çalışmıyor, her sorgu tekrar işleniyor
**Çözüm**:

```bash
# Windows için Redis kurulumu
winget install Redis.Redis
redis-server

# Veya Docker ile
docker run -d -p 6379:6379 redis:latest
```

**Öncelik**: 🔴 YÜKSEK

### 2. 🟡 .env Dosyası Eksik

**Sorun**: `.env` dosyası yok, sadece `.env.example` var
**Etki**: Production'da environment variables hatalı olabilir
**Çözüm**:

```bash
cp .env.example .env
# Sonra gerçek API key'leri düzenle
```

**Öncelik**: 🟡 ORTA

### 3. 🟡 Secret Key Production-Ready Değil

**Sorun**: `SECRET_KEY` ve `JWT_ALGORITHM` production'da güçlü olmalı
**Çözüm**: `.env` dosyasına güçlü random key ekle

```python
import secrets
print(secrets.token_urlsafe(32))
```

**Öncelik**: 🟡 ORTA

### 4. 🟡 CORS Origins Production'a Göre Ayarlanmalı

**Sorun**: Şu an `localhost:3000,localhost:8000` - production domain'i ekle
**Çözüm**: `.env` dosyasında:

```
CORS_ORIGINS=https://yourdomain.com,https://www.yourdomain.com
```

**Öncelik**: 🟡 ORTA

### 5. 🟢 DEBUG Mode Kapatılmalı

**Sorun**: `DEBUG=True` production'da güvenlik riski
**Çözüm**: Production `.env` dosyasında:

```
DEBUG=False
ENVIRONMENT=production
LOG_LEVEL=WARNING
```

**Öncelik**: 🟢 DÜŞÜK (ama önemli)

---

## 📋 DEPLOYMENT ADIMLARI

### 1. Sunucu Hazırlığı

```bash
# PostgreSQL kurulumu ve veritabanı oluşturma
sudo apt install postgresql postgresql-contrib
sudo -u postgres psql
CREATE DATABASE hotel_ai;
CREATE USER hotel_user WITH PASSWORD 'strong_password';
GRANT ALL PRIVILEGES ON DATABASE hotel_ai TO hotel_user;

# Redis kurulumu
sudo apt install redis-server
sudo systemctl enable redis-server
sudo systemctl start redis-server

# Python ve dependencies
sudo apt install python3.11 python3.11-venv python3-pip
```

### 2. Proje Deployment

```bash
# Proje klonla
git clone <your-repo-url>
cd hotel_ai

# Virtual environment
python3.11 -m venv venv
source venv/bin/activate  # Linux/Mac
# .\venv\Scripts\activate  # Windows

# Dependencies
pip install -r requirements.txt

# Environment variables
cp .env.example .env
nano .env  # Gerçek değerleri gir
```

### 3. Database Setup

```bash
# Seed data
python seed_hotel_data.py
```

### 4. Production Server (Gunicorn + Nginx)

```bash
# Gunicorn kurulumu
pip install gunicorn

# Systemd service oluştur
sudo nano /etc/systemd/system/hotel-ai.service
```

**Service dosyası içeriği**:

```ini
[Unit]
Description=Hotel AI Assistant API
After=network.target

[Service]
User=www-data
WorkingDirectory=/path/to/hotel_ai
Environment="PATH=/path/to/hotel_ai/venv/bin"
ExecStart=/path/to/hotel_ai/venv/bin/gunicorn backend.api.main:app \
    --workers 4 \
    --worker-class uvicorn.workers.UvicornWorker \
    --bind 0.0.0.0:8000 \
    --timeout 60 \
    --access-logfile /var/log/hotel-ai/access.log \
    --error-logfile /var/log/hotel-ai/error.log

[Install]
WantedBy=multi-user.target
```

```bash
# Service'i başlat
sudo systemctl daemon-reload
sudo systemctl enable hotel-ai
sudo systemctl start hotel-ai
```

### 5. Nginx Reverse Proxy

```nginx
server {
    listen 80;
    server_name yourdomain.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # WebSocket support (eğer gerekiyorsa)
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        
        # Timeout ayarları
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
    }
}
```

### 6. SSL/HTTPS (Let's Encrypt)

```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d yourdomain.com
```

---

## 🔍 PRODUCTION MONITORING

### Health Check Endpoint

Proje zaten `/health` endpoint'i var:

```bash
curl https://yourdomain.com/health
```

### Log Monitoring

```bash
# Service logs
journalctl -u hotel-ai -f

# Application logs
tail -f /var/log/hotel-ai/error.log
```

### Database Monitoring

```sql
-- Connection pool durumu
SELECT count(*) FROM pg_stat_activity WHERE datname = 'hotel_ai';

-- Slow queries
SELECT query, calls, mean_exec_time 
FROM pg_stat_statements 
ORDER BY mean_exec_time DESC 
LIMIT 10;
```

---

## 🚨 ACİL DURUM PLANI

### Rollback Prosedürü

```bash
# Önceki versiyona dön
git checkout <previous-tag>
sudo systemctl restart hotel-ai
```

### Database Backup

```bash
# Backup al
pg_dump -U hotel_user hotel_ai > backup_$(date +%Y%m%d_%H%M%S).sql

# Restore et
psql -U hotel_user hotel_ai < backup.sql
```

---

## 📊 PERFORMANCE TARGETS (Production)

### Latency Hedefleri

- ✅ Avg Latency: <2,500ms (şu an: 2,060ms)
- ⚠️ P95 Latency: <3,500ms (şu an: 4,441ms - policy queries yavaş)
- ⚠️ Greeting Fast-path: <100ms (şu an: 1,064ms)

### Optimizasyon Önerileri

1. **Redis Cache Aktif Et**: %30-50 latency azalması
2. **CDN Kullan**: Static dosyalar için (frontend)
3. **Database Indexler**: Slow query log'larına göre ekle
4. **Connection Pooling**: Zaten optimize (20 pool, 10 overflow)

---

## ✅ CANLIYA ALMA ONAY LİSTESİ

- [ ] Redis çalışıyor ve erişilebilir
- [ ] `.env` dosyası production değerleriyle oluşturuldu
- [ ] `SECRET_KEY` güçlü random key
- [ ] `DEBUG=False` ve `ENVIRONMENT=production`
- [ ] CORS origins production domain'i içeriyor
- [ ] PostgreSQL production sunucusunda kurulu ve seed data yüklü
- [ ] Gunicorn + Systemd service yapılandırıldı
- [ ] Nginx reverse proxy yapılandırıldı
- [ ] SSL/HTTPS sertifikası kuruldu (Let's Encrypt)
- [ ] Health check endpoint test edildi
- [ ] Log monitoring yapılandırıldı
- [ ] Database backup prosedürü hazır
- [ ] Performance test sonuçları kabul edilebilir
- [ ] Frontend production build alındı ve deploy edildi

---

## 🎯 SONRAKİ İYİLEŞTİRMELER (Optional)

### Performance

- [ ] Policy queries için document agent cache
- [ ] Greeting fast-path için pre-router detection
- [ ] Database query result cache (Redis)
- [ ] Async batch processing için Celery

### Features

- [ ] Rate limiting (şu an config'de var ama implement edilmemiş)
- [ ] Cost tracking dashboard
- [ ] A/B testing framework
- [ ] Multi-language support expansion

### Monitoring

- [ ] Prometheus metrics
- [ ] Grafana dashboard
- [ ] Error tracking (Sentry)
- [ ] Uptime monitoring (UptimeRobot)

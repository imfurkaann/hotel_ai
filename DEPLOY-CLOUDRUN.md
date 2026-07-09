# Hotel AI — Google Cloud Run Deploy Rehberi

Bu repo Cloud Run'da **ücretsiz katmanda** çalışacak şekilde hazırlandı.
Eklenen dosyalar: `Dockerfile`, `.dockerignore`, `.env.cloudrun.example`.

Mimari: Cloud Run (API) + Neon Postgres (ücretsiz, pgvector destekli).
Redis opsiyonel — yoksa uygulama "cache disabled" diye çalışmaya devam eder.

---

## 0. Ön hazırlık (bir kere)

1. **GCP hesabı:** https://console.cloud.google.com — yeni proje aç (ör. `hotel-ai`).
   Faturalandırma hesabı bağlaman gerekir (free tier için de şart).
   İlk iş: **Billing → Budgets & alerts** → 5$ eşikli bütçe alarmı kur.
2. **Neon'da database:** Mevcut Neon hesabında `hotel_ai` adında yeni database aç.
   SQL Editor'de pgvector'ı etkinleştir:
   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   ```
3. **Bu repo GitHub'da olmalı** (arkadaşının hesabında olması sorun değil —
   trigger kurulurken GitHub bağlantısına onun da onay vermesi yeterli).

## 1. Cloud Run servisini oluştur (push → otomatik deploy dahil)

Console → **Cloud Run → Create Service**:

1. **"Continuously deploy from a repository"** seç → *Set up with Cloud Build*
   → GitHub'ı bağla → bu repoyu seç → branch: `^main$`
   → Build type: **Dockerfile** (yolu: `/Dockerfile`).
2. **Region:** `europe-west1` (Belçika — Türkiye'ye yakın, ucuz katman).
3. **Authentication:** *Allow unauthenticated invocations*
   (siteden istek alacak; asıl koruma CORS + istersen kendi API key'in).
4. **Container** sekmesi:
   - Memory: **512 MiB**, CPU: **1**
   - Request timeout: **120** saniye (AI cevapları uzun sürebilir)
   - Min instances: **0** (ücretsiz kalmanın şartı), Max instances: **2**
5. **Variables & Secrets:** `.env.cloudrun.example` içindeki değişkenleri gir.
   `OPENAI_API_KEY` gibi hassas olanları **Secret Manager** referansı olarak
   eklemek daha doğru (Console aynı ekrandan oluşturmayı öneriyor).
6. **Create** → ilk build başlar (~3-5 dk). Bittiğinde `https://hotel-ai-xxxx-ew.a.run.app`
   gibi bir URL alırsın.

> Bu adım aynı zamanda Cloud Build trigger'ı kurar: arkadaşın `main`'e her
> push'ladığında image yeniden kurulur ve yeni revizyon otomatik yayına girer.
> Rollback: Cloud Run → Revisions → eski revizyona "Manage traffic".

## 2. Veriyi bir kere yükle (seed + doküman ingest)

Tablolar uygulama ilk açılışta otomatik oluşur. Otel verisi ve doküman
embedding'leri için repo kökünden, `.env`'de Neon `DATABASE_URL` +
`OPENAI_API_KEY` tanımlıyken **lokalde bir kere**:

```bash
pip install -r requirements.txt
python seed_hotel_data.py
python ingest_documents.py
```

## 3. Vercel tarafını bağla

Vercel projesinde (hotel-qr-page) env değişkenini güncelle:

```
AI_BACKEND_URL=https://hotel-ai-xxxx-ew.a.run.app
```

## Doğrulama

```bash
curl https://hotel-ai-xxxx-ew.a.run.app/health
```

`db_healthy: true` görmelisin (`redis` false olabilir — opsiyonel).

## Bilinen sınırlar

- **Soğuk başlangıç:** ~15 dk istek gelmezse container kapanır; sonraki ilk
  istek 2-8 sn gecikir. Kabul edilemez olursa `min-instances=1` yap
  (aylık ~5-10$ maliyete geçer).
- Ücretsiz kota (aylık 2M istek / 180k vCPU-sn) otel trafiğine fazlasıyla yeter.

## Alternatif: gcloud CLI ile tek seferlik manuel deploy

Trigger kurmadan hızlı denemek için:

```bash
gcloud run deploy hotel-ai --source . --region europe-west1 \
  --allow-unauthenticated --memory 512Mi --timeout 120
```

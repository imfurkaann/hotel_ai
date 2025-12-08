# 🎨 Frontend Developer Guide - Hotel AI Assistant

**Proje**: Otel için AI Asistan Sistemi  
**Backend**: FastAPI + Multi-Agent Architecture  
**Frontend**: Vanilla JS (şu an), modernize edilmesi gerekiyor  
**Tarih**: Aralık 2025

---

## 📋 İÇİNDEKİLER

1. [Tech Stack](#-tech-stack)
2. [API Endpoints](#-api-endpoints)
3. [Proje Yapısı](#-proje-yapısı)
4. [Mevcut Frontend](#-mevcut-frontend)
5. [Beklenen Frontend Features](#-beklenen-frontend-features)
6. [API Kullanım Örnekleri](#-api-kullanım-örnekleri)
7. [WebSocket Support](#-websocket-support)
8. [Ses İşleme](#-ses-işleme)
9. [Deployment](#-deployment)
10. [Performans](#-performans)

---

## 🛠️ TECH STACK

### Backend (HAZIR ✅)

- **Framework**: FastAPI 0.109+
- **Database**: PostgreSQL (async SQLAlchemy)
- **Cache**: Redis 5.0+
- **AI/LLM**: OpenAI GPT-4o-mini (primary), GPT-4o (vision/advanced)
- **Architecture**: Multi-agent system (Router, DB, Document, Web, Vision, GRM agents)
- **Voice**: OpenAI Whisper (STT) + TTS API

### Frontend (MODERNIZE EDİLMELİ 🔨)

**Mevcut**: Vanilla HTML/CSS/JS (1 dosya, 1191 satır `frontend/index.html`)

**Önerilen Stack:**

- **Framework**: React 18+ / Next.js 14+ (SSR için)
- **UI Library**:
  - Material-UI (MUI) 5+ - modern, enterprise-ready
  - Ant Design - comprehensive components
  - Chakra UI - accessibility odaklı
  - Tailwind CSS + Shadcn/ui - modern, customizable
- **State Management**:
  - Zustand (hafif, basit) ✅ ÖNERİLEN
  - Redux Toolkit (kompleks state için)
  - TanStack Query (server state için) ✅ ÖNERİLEN
- **WebSocket**: Socket.io-client / native WebSocket API
- **Voice**:
  - Web Audio API (browser native)
  - MediaRecorder API (ses kaydı)
  - Wavesurfer.js (waveform visualization - optional)
- **Markdown Rendering**: react-markdown + remark/rehype
- **Icons**: Lucide React / React Icons
- **HTTP Client**: Axios / Fetch API
- **Build**: Vite / Next.js
- **TypeScript**: ✅ ŞARTTIR

---

## 🌐 API ENDPOINTS

### Base URL

```
Development: http://localhost:8000
Production: https://your-domain.com
```

### 1. Health Check

```http
GET /health
```

**Response:**

```json
{
  "status": "healthy",
  "timestamp": "2025-12-08T15:30:00",
  "version": "1.0.0"
}
```

---

### 2. Chat API (Ana Endpoint)

#### POST `/api/chat`

Ana chat endpoint - text message gönder, AI cevabı al

**Request:**

```json
{
  "session_id": "uuid-string",  // İlk mesajda null, sonrası aynı ID
  "message": "Check-in saati nedir?",
  "language": "tr"  // optional: "tr", "en", "de", "ru", "ar"
}
```

**Response:**

```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "message": "Resmi check-in saati 14:00'tır. Erken geliş durumunda oda hazırsa ücretsiz olarak verilir.",
  "timestamp": "2025-12-08T15:30:00",
  "tokens_used": 342,
  "cost_usd": 0.000068,
  "latency_ms": 1450,
  "metadata": {
    "intent": "policy_question",
    "confidence": 0.95,
    "agents_used": ["router", "document"],
    "language_detected": "tr",
    "fast_path": false
  }
}
```

**Error Response:**

```json
{
  "detail": "Error message",
  "error_code": "RATE_LIMIT_EXCEEDED",
  "retry_after": 60
}
```

---

### 3. Session Management

#### POST `/api/sessions`

Yeni session oluştur (optional - chat endpoint otomatik oluşturur)

**Request:**

```json
{
  "guest_id": "G12345",  // optional
  "channel": "chat"       // "chat", "voice", "whatsapp"
}
```

**Response:**

```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "created_at": "2025-12-08T15:30:00",
  "guest_id": "G12345",
  "channel": "chat"
}
```

---

#### GET `/api/sessions/{session_id}`

Session detayları ve chat history

**Response:**

```json
{
  "session_id": "550e8400-...",
  "guest_id": "G12345",
  "started_at": "2025-12-08T15:30:00",
  "ended_at": null,
  "channel": "chat",
  "messages": [
    {
      "id": "msg-001",
      "role": "user",
      "content": "Check-in saati nedir?",
      "timestamp": "2025-12-08T15:30:05",
      "tokens_used": 8,
      "latency_ms": 0
    },
    {
      "id": "msg-002",
      "role": "assistant",
      "content": "Resmi check-in saati 14:00'tır...",
      "timestamp": "2025-12-08T15:30:07",
      "tokens_used": 342,
      "latency_ms": 1450,
      "cost_usd": 0.000068
    }
  ],
  "total_tokens": 350,
  "total_cost": 0.000068,
  "message_count": 2
}
```

---

#### GET `/api/sessions/{session_id}/history`

Session chat history (sadece mesajlar)

**Query Parameters:**

- `limit`: int (default: 50) - kaç mesaj
- `offset`: int (default: 0) - pagination

**Response:**

```json
{
  "messages": [...],  // Yukarıdaki gibi
  "total": 127,
  "limit": 50,
  "offset": 0
}
```

---

#### GET `/api/sessions/{session_id}/stats`

Session istatistikleri

**Response:**

```json
{
  "session_id": "550e8400-...",
  "total_messages": 12,
  "total_tokens": 4250,
  "total_cost_usd": 0.00085,
  "avg_latency_ms": 1850,
  "intents": {
    "policy_question": 3,
    "restaurant_query": 2,
    "greeting": 4,
    "bar_query": 2,
    "room_query": 1
  },
  "agents_used": {
    "router": 12,
    "document": 5,
    "database": 5,
    "grm": 12
  },
  "languages": {
    "tr": 10,
    "en": 2
  }
}
```

---

### 4. Voice API (Ses İşleme)

#### POST `/api/voice/transcribe`

Ses dosyasını metne çevir (Speech-to-Text)

**Request:** (multipart/form-data)

```
audio: File (mp3, wav, m4a, webm)
language: str (optional: "tr", "en", etc.)
```

**Response:**

```json
{
  "text": "Check-in saati nedir?",
  "language": "tr",
  "duration_seconds": 2.5,
  "confidence": 0.98
}
```

---

#### POST `/api/voice/synthesize`

Metni sese çevir (Text-to-Speech)

**Request:**

```json
{
  "text": "Resmi check-in saati 14:00'tır",
  "language": "tr",
  "voice": "nova"  // "nova", "alloy", "echo", "fable", "onyx", "shimmer"
}
```

**Response:** Audio file (binary)

```
Content-Type: audio/mpeg
Content-Length: 45678
[Binary audio data]
```

---

#### POST `/api/voice/chat`

Ses ile chat (STT + Chat + TTS kombinasyonu)

**Request:** (multipart/form-data)

```
audio: File
session_id: str (optional)
language: str (optional)
```

**Response:** Audio file (AI cevabı ses olarak)

```
Content-Type: audio/mpeg
X-Session-ID: 550e8400-e29b-41d4-a716-446655440000
X-Transcript: "Check-in saati nedir?"
X-Response-Text: "Resmi check-in saati 14:00'tır..."
[Binary audio data]
```

---

## 📂 PROJE YAPISI

```
hotel_ai/
├── backend/                          # Backend API
│   ├── api/
│   │   ├── main.py                   # FastAPI app, CORS, routes
│   │   └── routes/
│   │       ├── chat.py               # POST /api/chat endpoint
│   │       ├── sessions.py           # Session management endpoints
│   │       └── voice.py              # Voice endpoints (STT/TTS)
│   │
│   ├── agents/                       # AI Agents (Multi-Agent System)
│   │   ├── base_agent.py             # Base agent class
│   │   ├── router_agent.py           # Intent classification
│   │   ├── db_agent.py               # Database queries (restaurants, rooms, etc.)
│   │   ├── document_agent.py         # RAG system (policies, FAQ)
│   │   ├── web_agent.py              # Web search (Tavily API)
│   │   ├── vision_agent.py           # Image analysis (GPT-4o Vision)
│   │   ├── grm_agent.py              # Guest Relationship Manager (final response)
│   │   └── voice_agent.py            # Voice processing (STT/TTS)
│   │
│   ├── services/                     # Business Logic
│   │   ├── chat_orchestrator.py     # Main orchestrator (agent coordination)
│   │   ├── session_service.py       # Session management
│   │   ├── openai_service.py        # OpenAI API wrapper
│   │   ├── language_detector.py     # Language detection
│   │   └── cache_service.py         # Redis caching (3-layer cache)
│   │
│   ├── models/                       # Data Models
│   │   ├── database.py               # SQLAlchemy engine, session
│   │   ├── schema.py                 # Database tables (ChatSession, Message, etc.)
│   │   ├── hotel_schema.py           # Hotel entities (Restaurant, Room, etc.)
│   │   ├── schemas.py                # Pydantic models (request/response)
│   │   └── redis_client.py           # Redis client
│   │
│   ├── config/
│   │   ├── settings.py               # Environment variables, config
│   │   └── logging.py                # Logging configuration
│   │
│   └── utils/                        # Helper functions
│       └── cost_tracker.py           # Token & cost tracking
│
├── frontend/                         # Frontend (ŞU AN VANILLA JS)
│   └── index.html                    # Single-file frontend (1191 satır)
│                                     # ❗ MODERNIZE EDİLMELİ
│
├── data/                             # Data Files
│   ├── documents/                    # Document files for RAG
│   │   ├── checkin_policy.txt
│   │   ├── cancellation_policy.txt
│   │   ├── package_info.txt
│   │   └── ...
│   └── hotel_ai.db                   # SQLite database (dev)
│
├── docs/                             # Documentation
│   ├── QUICKSTART.md
│   ├── MULTILANGUAGE_README.md
│   ├── VOICE_AGENT_SETUP.md
│   ├── PRODUCTION_CHECKLIST.md
│   └── FRONTEND_DEVELOPER_GUIDE.md  # ← BU DOSYA
│
├── .env.example                      # Environment variables template
├── .env                              # Actual environment variables (gitignore)
├── requirements.txt                  # Python dependencies
├── docker-compose.yml                # Docker setup (PostgreSQL + Redis)
├── run.py                            # Quick start script
└── README.md                         # Main readme
```

---

## 🎨 MEVCUT FRONTEND

**Dosya**: `frontend/index.html` (1191 satır)

### Mevcut Özellikler

✅ Chat interface (message bubbles)  
✅ Voice recording (MediaRecorder API)  
✅ Debug panel (tokens, cost, latency, agents)  
✅ Language selector (TR/EN/DE/RU/AR)  
✅ Session management  
✅ Markdown rendering (basic)  
✅ Copy message button  
✅ Loading states  

### Sorunlar ❌

- ❌ Single-file monolith (1191 satır)
- ❌ No component architecture
- ❌ No state management
- ❌ No TypeScript
- ❌ No build system
- ❌ No testing
- ❌ Poor accessibility
- ❌ Not responsive (mobile-first değil)
- ❌ Hard to maintain/extend

### Ekran Görüntüsü (Mevcut)

```
┌─────────────────────────────────────────────────┐
│  🏨 Hotel AI Assistant              [TR ▼]      │
├─────────────────────────────────────────────────┤
│                                                 │
│  👤 Merhaba!                                    │
│  Check-in saati nedir?                          │
│                                                 │
│         🤖 Resmi check-in saati 14:00'tır.     │
│         Erken geliş durumunda...        [copy] │
│                                                 │
│  👤 Restoran var mı?                           │
│                                                 │
│         🤖 Evet, 3 restoran var:               │
│         1. Ana Restoran (Buffet)        [copy] │
│                                                 │
├─────────────────────────────────────────────────┤
│  [Type a message...]            [🎤] [Send]    │
└─────────────────────────────────────────────────┘

┌─ Debug Panel ────────────────────────────────────┐
│ 📊 Tokens: 342 | Cost: $0.000068 | 1450ms       │
│ 🔍 Intent: policy_question (95%)                │
│ 🤖 Agents: router → document → grm              │
│ 🌍 Language: Turkish                            │
│ ⚡ Fast-path: No                                │
└──────────────────────────────────────────────────┘
```

---

## 🎯 BEKLENEN FRONTEND FEATURES

### Temel Özellikler (MVP)

1. **Chat Interface**
   - Message bubbles (user/assistant)
   - Typing indicator
   - Scroll to bottom (auto + manual)
   - Message timestamps
   - Avatar icons

2. **Voice Recording**
   - Record button (hold to record / click to toggle)
   - Audio waveform visualization
   - Recording duration timer
   - Audio playback (played messages)

3. **Session Management**
   - Auto-generate session ID
   - Persist session in localStorage
   - Clear chat button
   - Export chat history (JSON/TXT)

4. **Language Support**
   - Language selector (TR/EN/DE/RU/AR)
   - Auto-detect language
   - RTL support (Arabic)

5. **Markdown Rendering**
   - Bold, italic, lists
   - Code blocks
   - Links (clickable)
   - Emojis

6. **Loading States**
   - Loading spinner
   - Skeleton screens
   - Optimistic updates

7. **Error Handling**
   - Connection errors
   - Rate limiting messages
   - Retry mechanism
   - Offline indicator

### İleri Özellikler (Future)

1. **Multi-Modal**
   - Image upload (vision agent)
   - File upload (documents)
   - Voice message playback

2. **Rich UI**
   - Quick replies (suggested questions)
   - Carousel/Cards for restaurants/rooms
   - Image gallery
   - Calendar picker (dates)

3. **Analytics Dashboard**
   - Session statistics
   - Token usage graph
   - Cost tracking
   - Response time metrics

4. **Admin Panel**
   - View all sessions
   - Search conversations
   - User feedback
   - Agent performance monitoring

5. **Accessibility**
   - Keyboard navigation
   - Screen reader support
   - High contrast mode
   - Font size adjustment

6. **Mobile App**
   - React Native / Flutter
   - Push notifications
   - Offline mode
   - Deep linking

---

## 💻 API KULLANIM ÖRNEKLERİ

### React + Axios Example

```typescript
// src/api/chatApi.ts
import axios from 'axios';

const API_BASE = 'http://localhost:8000';

export interface ChatRequest {
  session_id: string | null;
  message: string;
  language?: string;
}

export interface ChatResponse {
  session_id: string;
  message: string;
  timestamp: string;
  tokens_used: number;
  cost_usd: number;
  latency_ms: number;
  metadata: {
    intent: string;
    confidence: number;
    agents_used: string[];
    language_detected: string;
    fast_path: boolean;
  };
}

export const sendMessage = async (
  request: ChatRequest
): Promise<ChatResponse> => {
  const response = await axios.post<ChatResponse>(
    `${API_BASE}/api/chat`,
    request
  );
  return response.data;
};

export const getSessionHistory = async (sessionId: string) => {
  const response = await axios.get(
    `${API_BASE}/api/sessions/${sessionId}/history`
  );
  return response.data;
};
```

```typescript
// src/hooks/useChat.ts
import { useState, useCallback } from 'react';
import { sendMessage, ChatResponse } from '../api/chatApi';

export const useChat = () => {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatResponse[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const sendChatMessage = useCallback(async (message: string) => {
    setLoading(true);
    setError(null);

    try {
      const response = await sendMessage({
        session_id: sessionId,
        message,
        language: 'tr'
      });

      // İlk mesajda session_id'yi sakla
      if (!sessionId) {
        setSessionId(response.session_id);
        localStorage.setItem('session_id', response.session_id);
      }

      setMessages(prev => [...prev, response]);
      return response;
    } catch (err: any) {
      const errorMessage = err.response?.data?.detail || 'Bir hata oluştu';
      setError(errorMessage);
      throw err;
    } finally {
      setLoading(false);
    }
  }, [sessionId]);

  return {
    sessionId,
    messages,
    loading,
    error,
    sendMessage: sendChatMessage
  };
};
```

```tsx
// src/components/ChatInterface.tsx
import React, { useState } from 'react';
import { useChat } from '../hooks/useChat';

export const ChatInterface: React.FC = () => {
  const [input, setInput] = useState('');
  const { messages, loading, error, sendMessage } = useChat();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || loading) return;

    await sendMessage(input);
    setInput('');
  };

  return (
    <div className="chat-interface">
      {/* Messages */}
      <div className="messages">
        {messages.map((msg, idx) => (
          <div key={idx} className="message assistant">
            {msg.message}
            <div className="metadata">
              {msg.tokens_used} tokens • ${msg.cost_usd.toFixed(6)} • {msg.latency_ms}ms
            </div>
          </div>
        ))}
      </div>

      {/* Input */}
      <form onSubmit={handleSubmit}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Mesajınızı yazın..."
          disabled={loading}
        />
        <button type="submit" disabled={loading || !input.trim()}>
          {loading ? 'Gönderiliyor...' : 'Gönder'}
        </button>
      </form>

      {/* Error */}
      {error && <div className="error">{error}</div>}
    </div>
  );
};
```

---

### Voice Recording Example

```typescript
// src/hooks/useVoiceRecording.ts
import { useState, useRef, useCallback } from 'react';
import axios from 'axios';

const API_BASE = 'http://localhost:8000';

export const useVoiceRecording = () => {
  const [isRecording, setIsRecording] = useState(false);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const startRecording = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mediaRecorder = new MediaRecorder(stream);
      
      mediaRecorder.ondataavailable = (e) => {
        if (e.data.size > 0) {
          chunksRef.current.push(e.data);
        }
      };

      mediaRecorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' });
        setAudioBlob(blob);
        chunksRef.current = [];
      };

      mediaRecorder.start();
      mediaRecorderRef.current = mediaRecorder;
      setIsRecording(true);
    } catch (err) {
      console.error('Mikrofon erişim hatası:', err);
    }
  }, []);

  const stopRecording = useCallback(() => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      mediaRecorderRef.current.stream.getTracks().forEach(track => track.stop());
      setIsRecording(false);
    }
  }, [isRecording]);

  const sendVoiceMessage = useCallback(async (sessionId: string | null) => {
    if (!audioBlob) return;

    const formData = new FormData();
    formData.append('audio', audioBlob, 'recording.webm');
    if (sessionId) formData.append('session_id', sessionId);
    formData.append('language', 'tr');

    const response = await axios.post(
      `${API_BASE}/api/voice/chat`,
      formData,
      {
        responseType: 'blob',
        headers: { 'Content-Type': 'multipart/form-data' }
      }
    );

    // Response headers'dan bilgi al
    const newSessionId = response.headers['x-session-id'];
    const transcript = response.headers['x-transcript'];
    const responseText = response.headers['x-response-text'];

    // Audio'yu oynat
    const audioUrl = URL.createObjectURL(response.data);
    const audio = new Audio(audioUrl);
    audio.play();

    return {
      sessionId: newSessionId,
      transcript,
      responseText,
      audioUrl
    };
  }, [audioBlob]);

  return {
    isRecording,
    audioBlob,
    startRecording,
    stopRecording,
    sendVoiceMessage
  };
};
```

---

## 🔌 WEBSOCKET SUPPORT

**Not**: Backend şu anda WebSocket desteği YOK. Future feature.

### Önerilen Implementation

**Backend** (`backend/api/routes/chat.py`):

```python
from fastapi import WebSocket, WebSocketDisconnect

@router.websocket("/ws/chat/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str):
    await websocket.accept()
    try:
        while True:
            # Mesaj al
            data = await websocket.receive_json()
            message = data['message']
            
            # Process
            response = await orchestrator.process_message(
                session_id=session_id,
                user_message=message
            )
            
            # Gönder
            await websocket.send_json({
                "type": "message",
                "data": response
            })
    except WebSocketDisconnect:
        print(f"Client disconnected: {session_id}")
```

**Frontend** (React):

```typescript
import { useEffect, useState } from 'react';

export const useWebSocket = (sessionId: string) => {
  const [socket, setSocket] = useState<WebSocket | null>(null);
  const [messages, setMessages] = useState<any[]>([]);

  useEffect(() => {
    const ws = new WebSocket(`ws://localhost:8000/ws/chat/${sessionId}`);

    ws.onopen = () => console.log('WebSocket connected');
    
    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);
      setMessages(prev => [...prev, data.data]);
    };

    ws.onerror = (err) => console.error('WebSocket error:', err);
    
    ws.onclose = () => console.log('WebSocket disconnected');

    setSocket(ws);

    return () => ws.close();
  }, [sessionId]);

  const sendMessage = (message: string) => {
    if (socket?.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ message }));
    }
  };

  return { messages, sendMessage };
};
```

---

## 🎤 SES İŞLEME

### Speech-to-Text (STT)

```typescript
// Ses dosyasını metne çevir
const transcribeAudio = async (audioBlob: Blob): Promise<string> => {
  const formData = new FormData();
  formData.append('audio', audioBlob);
  formData.append('language', 'tr');

  const response = await axios.post(
    `${API_BASE}/api/voice/transcribe`,
    formData
  );

  return response.data.text;
};
```

### Text-to-Speech (TTS)

```typescript
// Metni sese çevir ve oynat
const synthesizeSpeech = async (text: string, voice: string = 'nova') => {
  const response = await axios.post(
    `${API_BASE}/api/voice/synthesize`,
    { text, language: 'tr', voice },
    { responseType: 'blob' }
  );

  const audioUrl = URL.createObjectURL(response.data);
  const audio = new Audio(audioUrl);
  await audio.play();

  return audioUrl;
};
```

### Voice Chat (Full Flow)

```typescript
// Ses ile soru sor, sesli cevap al
const voiceChat = async (
  audioBlob: Blob,
  sessionId: string | null
): Promise<VoiceChatResponse> => {
  const formData = new FormData();
  formData.append('audio', audioBlob);
  if (sessionId) formData.append('session_id', sessionId);
  formData.append('language', 'tr');

  const response = await axios.post(
    `${API_BASE}/api/voice/chat`,
    formData,
    {
      responseType: 'blob',
      headers: { 'Content-Type': 'multipart/form-data' }
    }
  );

  return {
    sessionId: response.headers['x-session-id'],
    transcript: response.headers['x-transcript'],
    responseText: response.headers['x-response-text'],
    audioBlob: response.data
  };
};
```

---

## 🚀 DEPLOYMENT

### Development

```bash
# Backend
cd backend
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000

# Frontend (Next.js örneği)
cd frontend
npm run dev
```

### Production

#### Backend (Gunicorn + Nginx)

```bash
# Gunicorn ile production server
gunicorn backend.api.main:app \
  --workers 4 \
  --worker-class uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000 \
  --timeout 60
```

#### Frontend (Next.js)

```bash
# Build
npm run build

# Start
npm start

# Veya static export
npm run export
# Output: out/ klasörüne statik dosyalar
```

#### Docker

```yaml
# docker-compose.yml
version: '3.8'

services:
  backend:
    build: ./backend
    ports:
      - "8000:8000"
    env_file:
      - .env
    depends_on:
      - postgres
      - redis

  frontend:
    build: ./frontend
    ports:
      - "3000:3000"
    environment:
      - NEXT_PUBLIC_API_URL=http://backend:8000

  postgres:
    image: postgres:15-alpine
    environment:
      POSTGRES_DB: hotel_ai
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: password
    volumes:
      - postgres_data:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

volumes:
  postgres_data:
```

---

## ⚡ PERFORMANS

### Backend Performance

- **Avg Latency**: 2,060ms (55.6% pass rate)
- **Restaurant Queries**: 1,653ms
- **Bar Queries**: 1,643ms
- **Room Queries**: 1,944ms
- **Policy Queries**: 3,836ms (yavaş - document agent)
- **Greeting Fast-path**: 1,064ms

### Optimizations

✅ Database query optimization (N+1 problem çözüldü)  
✅ LLM summary elimination (3.5s → 50ms)  
✅ Conversation history limit (5→2 messages)  
✅ Connection pool (20 connections)  
⚠️ Redis cache aktif DEĞİL (başlatılmalı)

### Frontend Recommendations

1. **Code Splitting**: Route-based lazy loading
2. **Image Optimization**: Next.js Image component
3. **Caching**: TanStack Query (staleTime, cacheTime)
4. **Debouncing**: Input debounce (500ms)
5. **Virtualization**: react-window (long message lists)
6. **SSR**: Next.js SSR for SEO

---

## 🛠️ DEVELOPMENT WORKFLOW

### 1. Setup

```bash
# Clone repo
git clone <repo-url>
cd hotel_ai

# Backend setup
python -m venv venv
source venv/bin/activate  # Linux/Mac
.\venv\Scripts\activate   # Windows
pip install -r requirements.txt

# Database setup
python seed_hotel_data.py

# Environment variables
cp .env.example .env
# Edit .env with real API keys

# Start Redis (Docker)
docker run -d -p 6379:6379 redis:latest

# Start backend
cd backend
uvicorn api.main:app --reload --port 8000
```

### 2. Frontend Development

**Önerilen Stack: Next.js + TypeScript + Tailwind + Shadcn/ui**

```bash
# Create Next.js app
npx create-next-app@latest frontend --typescript --tailwind --app

cd frontend

# Install dependencies
npm install axios
npm install @tanstack/react-query
npm install zustand
npm install react-markdown remark-gfm
npm install lucide-react

# Install Shadcn/ui components
npx shadcn-ui@latest init
npx shadcn-ui@latest add button
npx shadcn-ui@latest add input
npx shadcn-ui@latest add card
npx shadcn-ui@latest add scroll-area
npx shadcn-ui@latest add avatar
npx shadcn-ui@latest add badge
npx shadcn-ui@latest add toast
```

### 3. Folder Structure (Önerilen)

```
frontend/
├── app/                          # Next.js 14 App Router
│   ├── layout.tsx                # Root layout
│   ├── page.tsx                  # Home page (chat interface)
│   └── api/                      # API routes (optional)
│
├── components/                   # React components
│   ├── chat/
│   │   ├── ChatInterface.tsx     # Main chat component
│   │   ├── MessageBubble.tsx     # Single message
│   │   ├── ChatInput.tsx         # Input + send button
│   │   ├── VoiceRecorder.tsx     # Voice recording button
│   │   └── TypingIndicator.tsx   # Loading animation
│   │
│   ├── ui/                       # Shadcn/ui components
│   │   ├── button.tsx
│   │   ├── input.tsx
│   │   ├── card.tsx
│   │   └── ...
│   │
│   └── layout/
│       ├── Header.tsx
│       ├── Sidebar.tsx
│       └── DebugPanel.tsx
│
├── hooks/                        # Custom hooks
│   ├── useChat.ts                # Chat logic
│   ├── useVoiceRecording.ts      # Voice recording logic
│   └── useSession.ts             # Session management
│
├── lib/                          # Utilities
│   ├── api.ts                    # API client (axios)
│   ├── utils.ts                  # Helper functions
│   └── constants.ts              # Constants
│
├── store/                        # Zustand store
│   └── chatStore.ts              # Global chat state
│
├── types/                        # TypeScript types
│   └── api.ts                    # API types
│
└── public/                       # Static assets
    ├── icons/
    └── audio/
```

### 4. Example Component

```tsx
// components/chat/ChatInterface.tsx
'use client';

import { useState } from 'react';
import { useChat } from '@/hooks/useChat';
import { MessageBubble } from './MessageBubble';
import { ChatInput } from './ChatInput';
import { VoiceRecorder } from './VoiceRecorder';
import { ScrollArea } from '@/components/ui/scroll-area';

export function ChatInterface() {
  const { messages, sendMessage, loading } = useChat();
  const [input, setInput] = useState('');

  const handleSend = async () => {
    if (!input.trim()) return;
    await sendMessage(input);
    setInput('');
  };

  return (
    <div className="flex flex-col h-screen max-w-4xl mx-auto">
      {/* Header */}
      <div className="p-4 border-b">
        <h1 className="text-2xl font-bold">🏨 Hotel AI Assistant</h1>
      </div>

      {/* Messages */}
      <ScrollArea className="flex-1 p-4">
        {messages.map((msg, idx) => (
          <MessageBubble key={idx} message={msg} />
        ))}
        {loading && <TypingIndicator />}
      </ScrollArea>

      {/* Input */}
      <div className="p-4 border-t flex gap-2">
        <ChatInput
          value={input}
          onChange={setInput}
          onSend={handleSend}
          disabled={loading}
        />
        <VoiceRecorder onSend={sendMessage} />
      </div>
    </div>
  );
}
```

---

## 📚 KAYNAKLAR

### Dokümantasyon

- `README.md` - Genel proje bilgisi
- `QUICKSTART.md` - Hızlı başlangıç
- `PRODUCTION_CHECKLIST.md` - Production deployment
- `MULTILANGUAGE_README.md` - Çoklu dil desteği
- `VOICE_AGENT_SETUP.md` - Ses sistemi kurulumu

### API Testing

- Postman/Insomnia collections (oluşturulabilir)
- `test_api.py` - Backend test script
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### Performance Testing

- `test_performance.py` - Latency test (18 test case)
- `test_full_simulation.py` - 50 query simulation

---

## 🎯 NEXT STEPS

### Öncelik 1 (1-2 Hafta)

1. ✅ Next.js + TypeScript + Tailwind setup
2. ✅ Basic chat interface (message bubbles, input)
3. ✅ API integration (useChat hook)
4. ✅ Session management
5. ✅ Loading states

### Öncelik 2 (2-3 Hafta)

1. ✅ Voice recording integration
2. ✅ Markdown rendering
3. ✅ Language selector
4. ✅ Error handling
5. ✅ Responsive design (mobile-first)

### Öncelik 3 (3-4 Hafta)

1. ✅ Debug panel (optional - admin only)
2. ✅ Session history view
3. ✅ Export chat
4. ✅ Quick replies / Suggested questions
5. ✅ Rich UI (cards, carousels)

### Future

1. ⏳ WebSocket support (backend + frontend)
2. ⏳ Image upload (vision agent)
3. ⏳ Analytics dashboard
4. ⏳ Admin panel
5. ⏳ Mobile app (React Native)

---

## 🤝 DESTEK

**Backend Developer**: [@imfurkaann]  
**Slack/Discord**: [Workspace link]  
**Email**: [your-email]

**Sorular için**:

1. Backend API sorunları → Backend developer
2. Frontend tasarım/UX → Kendiniz karar verin (öneriler yukarıda)
3. Performance/Optimization → Backend developer ile görüş

---

## ✅ CHECKLIST (Frontend Developer)

**Proje Başlangıcı**

- [ ] Repo'yu clone'la
- [ ] Backend'i çalıştır (`uvicorn api.main:app --reload`)
- [ ] Redis'i başlat (`docker run -d -p 6379:6379 redis`)
- [ ] API endpoints'leri test et (Postman/curl)
- [ ] Mevcut frontend'i incele (`frontend/index.html`)

**Tech Stack Karar**

- [ ] Framework seç (Next.js ✅ önerildi)
- [ ] UI library seç (Tailwind + Shadcn/ui ✅ önerildi)
- [ ] State management seç (Zustand + TanStack Query ✅ önerildi)

**Development**

- [ ] Next.js projesi oluştur
- [ ] Folder structure kur
- [ ] API client setup (axios + types)
- [ ] useChat hook implement et
- [ ] ChatInterface component
- [ ] MessageBubble component
- [ ] ChatInput component
- [ ] VoiceRecorder component (optional)
- [ ] Session management
- [ ] Loading/Error states
- [ ] Responsive design (mobile-first)
- [ ] Markdown rendering
- [ ] Language selector

**Testing**

- [ ] Unit tests (Jest/Vitest)
- [ ] Integration tests (API calls)
- [ ] E2E tests (Playwright - optional)
- [ ] Mobile responsive test (Chrome DevTools)

**Deployment**

- [ ] Production build test
- [ ] Environment variables setup
- [ ] CORS configuration check
- [ ] Performance optimization
- [ ] SEO optimization (Next.js SSR)

---

**İyi şanslar! 🚀**

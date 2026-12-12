# VoiceOps AI — Voice-First Field Operations Agent

## Goal
Build a voice-first assistant for field sales representatives and frontline employees using synthetic business data.

Longer-term demo targets:
1. Ask how many retailers have not scanned QR codes in a selected state.
2. Show top districts by unscanned retailer count.
3. Log a field visit.
4. Create follow-up tasks only after explicit spoken confirmation.

> **Current Status — Enterprise SaaS Redesign (Steps 1–4 Preserved, Read-Only Mode):**
> Full 12-page VoiceOps AI SaaS interface (`Overview`, `AI Voice Assistant`, `AI Chat`, `Business Insights`, `Retailers`, `Distributors`, `Orders`, `Products & Inventory`, `Field Visits`, `Follow-up Tasks`, `Data Connections`, `Settings`) with **Dark Navy** and **Daylight Clean** themes.
> Preserves Step 1–4 capabilities: SQLite read-only APIs, `POST /chat`, Gemini Live real-time voice `/ws/voice`, and read-only SQLite function calling (`get_retailer_details`, `get_distributor_details`, `get_pending_orders`, `get_unscanned_retailers`, `get_district_performance`, `get_product_stock`).
> Write operations (logging visits, creating follow-up tasks, updating/deleting records) remain intentionally **disabled**.

---

## Safety & Project Rules
- Use **synthetic sample data only**. Never connect to any employer or customer production database.
- Never put API keys or credentials in frontend code or commit secrets (`.env` files are git-ignored; only `.env.example` placeholders are committed).
- Start with read-only endpoints (`GET` only in Step 1).
- Future write operations (Step 2+) will require pending-action confirmation, read-back verification, cancellation support, and action logs.

---

## Tech Stack
- **Frontend:** React + TypeScript + Vite (mobile-first responsive layout)
- **Backend:** Python + FastAPI
- **AI Chat & Live Voice:** Google Gemini via the official `google-genai` Python SDK (`POST /chat` + WebSocket `/ws/voice`, backend-only)
- **Database:** SQLite (`backend/data/voiceops.db`, created and seeded automatically on backend startup)
- **Tests:** Pytest + FastAPI `TestClient`

---

## Folder Structure

```text
VoiceOpsAI/
├── .gitignore
├── README.md
├── backend/
│   ├── .env.example
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── app/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── main.py
│   │   ├── models.py
│   │   ├── seed.py
│   │   ├── routes/
│   │   │   ├── __init__.py
│   │   │   ├── chat.py
│   │   │   ├── health.py
│   │   │   ├── operations.py
│   │   │   └── voice.py
│   │   └── services/
│   │       ├── __init__.py
│   │       ├── gemini_service.py
│   │       ├── live_voice_service.py
│   │       ├── operations_service.py
│   │       └── voice_tools_service.py
│   └── tests/
│       ├── __init__.py
│       ├── conftest.py
│       ├── test_api.py
│       ├── test_chat.py
│       ├── test_voice.py
│       └── test_voice_tools.py
└── frontend/
    ├── .env.example
    ├── index.html
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx
        ├── index.css
        ├── main.tsx
        ├── vite-env.d.ts
        ├── api/
        │   └── client.ts
        ├── audio/
        │   └── voiceAudio.ts
        ├── components/
        │   ├── charts/Charts.tsx
        │   ├── layout/Sidebar.tsx
        │   ├── layout/TopNav.tsx
        │   └── ui/CommonUi.tsx
        ├── pages/
        │   ├── AiChatPage.tsx
        │   ├── BusinessInsightsPage.tsx
        │   ├── OperationsPages.tsx
        │   ├── OverviewPage.tsx
        │   ├── SystemPages.tsx
        │   └── VoiceAssistantPage.tsx
        ├── types/
        │   ├── chat.ts
        │   ├── navigation.ts
        │   ├── operations.ts
        │   └── voice.ts
        └── utils/
            └── format.ts
```

---

## Setup & Run Instructions (Steps 1–4)

### Prerequisites
- Python 3.10+
- Node.js 18+ and npm

### 1. Backend Setup (FastAPI + SQLite + Gemini)

Open a terminal inside `C:\Users\chandu\Documents\VoiceOpsAI`:

**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Configure Your Gemini API Key (Required for Live Chat):**
1. Copy `backend\.env.example` to `backend\.env` (if `backend\.env` does not exist yet):
   ```powershell
   Copy-Item .env.example .env
   ```
2. Open `C:\Users\chandu\Documents\VoiceOpsAI\backend\.env` in a text editor and replace `your_key_here` with your Gemini API key:
   ```env
   GEMINI_API_KEY=your_real_gemini_api_key
   GEMINI_MODEL=gemini-3.8-flash
   GEMINI_TIMEOUT_SECONDS=30
   GEMINI_LIVE_MODEL=gemini-3.8-live
   GEMINI_LIVE_VOICE=Puck
   GEMINI_LIVE_API_VERSION=v1alpha
   ```
   *(Never commit `.env`, never paste your API key into chat, and never put API keys into `frontend/`.)*

**Start the Backend Server:**
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

When the backend starts, it automatically creates `backend/data/voiceops.db` and seeds synthetic sample rows for:
- `distributors` (5)
- `retailers` (15)
- `products` (6)
- `field_visits` (8)
- `follow_up_tasks` (6)
- `orders` (8 synthetic demo orders: 6 Pending, 1 Dispatched, 1 Delivered)

Backend URLs:
- API Base URL: `http://127.0.0.1:8000`
- Health Check: `http://127.0.0.1:8000/health`
- Interactive Swagger Docs: `http://127.0.0.1:8000/docs`

### 2. Run Backend Tests

From the `backend/` folder:
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
Tests run against an isolated temporary SQLite database and do not modify your local development database.

### 3. Frontend Setup (React + TypeScript + Vite)

Open a **second** terminal inside `C:\Users\chandu\Documents\VoiceOpsAI`:

```powershell
cd frontend
npm install
```

*(Optional)* Copy `frontend\.env.example` to `frontend\.env` if your backend runs on a non-default URL:
```powershell
Copy-Item .env.example .env
```

**Start the Frontend Dev Server:**
```powershell
npm run dev
```

Frontend URL:
- Dashboard: `http://localhost:5173`

---

## API Endpoints (Steps 1–4 + SaaS Analytics)

| Method | Endpoint | Optional Query / Body | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | — | Verifies API and SQLite connectivity and returns seeded table row counts. |
| `GET` | `/analytics/overview` | `start_date`, `end_date` | Computes live KPIs, state & district performance, trends, activity feed, and data-backed insights. |
| `GET` | `/retailers` | `state`, `district`, `qr_scanned` | Lists synthetic retailers with distributor info, pending orders, and summary counts. |
| `GET` | `/retailers/unscanned` | `state`, `district` | Returns unscanned retailers and unscanned count in the selected scope. |
| `GET` | `/district-performance` | `state`, `limit` | Ranks districts by unscanned retailer count, scan rate, and pending order value. |
| `GET` | `/distributors` | `state` | Lists regional distributors with outlet and QR scan coverage counts. |
| `GET` | `/orders` | `status` | Lists synthetic demo orders (`Pending`, `Dispatched`, `Delivered`) with amounts. |
| `GET` | `/products` | `category` | Lists products, available stock quantities, reorder thresholds, and stock alerts. |
| `GET` | `/field-visits` | — | Lists logged synthetic field visits with QR verification status and notes. |
| `GET` | `/follow-up-tasks` | `status` | Lists field follow-up tasks by priority and open/completed status. |
| `GET` | `/data-connections` | — | Inspects active SQLite table schemas, columns, and row counts (read-only). |
| `POST` | `/chat` | JSON `{"message": "..."}` | Sends a text question to Gemini on the backend and returns `{"reply": "..."}`. |
| `WS` | `/ws/voice` | `?voice=...&language=...` + 16kHz PCM / JSON | Streams microphone audio to Gemini Live with read-only DB tool calling and 24kHz audio responses. |

---

## Next Step
Review and test the 12-page VoiceOps AI SaaS dashboard, themes, AI Chat, and Gemini Live Voice Assistant before deciding on Step 5 (confirmation-gated database write operations).

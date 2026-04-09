# A320 CheckMate

> Step-by-verify interactive checklist for the Airbus A320 Before Takeoff phase — with post-check performance scoring.

---

## Demo

**Home screen — select pilot name and begin**

```
┌─────────────────────────────┐
│  ✦ CHECKMATE          V2.0  │
│  A320 · Before Takeoff      │
├─────────────────────────────┤
│  BEFORE TAKEOFF             │
│  Step-by-verify sequential  │
│  checklist. Each item is    │
│  locked until previous is   │
│  confirmed.                 │
│                             │
│  Phase: Before T/O          │
│  Items: 14   Critical: 8    │
│                             │
│  Pilot name: [__________]   │
│                             │
│  [▶  BEGIN CHECKLIST      ] │
└─────────────────────────────┘
```

**Active checklist — sequential lock/unlock**

```
┌─────────────────────────────┐
│ ← BACK   Before Takeoff  7% │
│ ▓░░░░░░░░░░░░░░░░░░░░░░░░░  │
│ ● A320 · BEFORE TAKEOFF     │
│ Confirmed:1  Skipped:0  Left:13│
├─────────────────────────────┤
│ 01 CABIN CREW    STD    ✓   │
│ ─────────────────────────── │
│ 02 TO DATA       CRIT   ▶   │ ← active
│   TO data? │ SET            │
│   V1,VR,V2 set on MCDU...   │
│   [✓ CONFIRM]  [Skip →]     │
├─────────────────────────────┤
│ 03 BARO REF      CRIT   🔒  │ ← locked
│ 04 TRANSPONDER   CRIT   🔒  │
└─────────────────────────────┘
```

**Performance report after completion**

```
┌─────────────────────────────┐
│  Performance Report         │
├─────────────────────────────┤
│   ┌───┐                     │
│   │ 93│  Excellent —        │
│   │ A │  nearly perfect     │
│   └───┘  3m 12s · avg 13s  │
│                             │
│  Confirmed:13  Skipped:1    │
│                             │
│  Slowest items:             │
│  Flight controls ████ 42s   │
│  TO DATA         ██   31s   │
│                             │
│  ⚠ Weak spots: Transponder  │
└─────────────────────────────┘
```

---

## Product context

**End users:** Flight school students and flight simulation enthusiasts learning the Airbus A320.

**Problem:** The "Before Takeoff" phase is high-pressure. Paper checklists lead to "blind reading" — pilots tick items without real verification, potentially missing critical settings like Flaps, Trim, or Transponder.

**Solution:** A320 CheckMate enforces strict checklist discipline through a sequential step-by-verify interface. Each item is locked until the previous one is actively confirmed. After completion, a performance report scores the session and highlights weak spots.

---

## Features

### Implemented
- Sequential item locking — next item unlocks only after current is confirmed
- 14 A320 Before Takeoff items with Challenge / Response pairs
- Critical item badges (8 critical, 6 standard)
- Confirm and Skip actions per item
- Per-item time tracking (activated_at → confirmed_at)
- Post-check performance report with score (0–100) and grade (S/A/B/C/D)
- Slowest items timing bars
- Weak spots section (skipped items highlighted)
- Global leaderboard (top 10 sessions)
- Session history with grade shown
- Offline mock fallback (works without backend)
- Docker Compose deployment
- REST API with full OpenAPI docs

### Not yet implemented
- Multiple checklist phases (After Start, Approach, Landing)
- User accounts / authentication
- Push notifications for incomplete sessions
- Native mobile app (iOS/Android)
- Instructor review dashboard

---

## Usage

### Option A — Open directly (no install, mock mode)
```bash
open frontend/index.html
```

### Option B — Full stack (local)
```bash
# Backend
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# Frontend — open in browser
open ../frontend/index.html
```
API docs available at: http://localhost:8000/docs

### Option C — Docker Compose
```bash
docker-compose up --build
```
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000

---

## Deployment

**OS:** Ubuntu 24.04

**Requirements:**
- Docker 24+
- Docker Compose v2

**Step-by-step:**

```bash
# 1. Update system and install Docker
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-plugin

# 2. Clone the repository
git clone https://github.com/IBS71/se-toolkit-hackathon.git
cd se-toolkit-hackathon

# 3. Start the application
docker compose up -d --build

# 4. Verify it's running
curl http://localhost:8000/health
```

- Frontend will be available at: `http://<your-server-ip>:3000`
- Backend API at: `http://<your-server-ip>:8000`
- API docs at: `http://<your-server-ip>:8000/docs`

**Environment variables:**

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_PATH` | `/app/data/checkmate.db` | Path to SQLite database file |

The database is stored in a Docker named volume (`db-data`) and persists across container restarts.

**To stop:**
```bash
docker compose down
```

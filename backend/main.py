from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path

app = FastAPI(title="A320 CheckMate API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

import os
DB = Path(os.environ.get("DB_PATH", str(Path(__file__).parent / "checkmate.db")))


def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def init():
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS checklist_items (
        id          TEXT PRIMARY KEY,
        phase       TEXT NOT NULL,
        order_idx   INTEGER NOT NULL,
        name        TEXT NOT NULL,
        challenge   TEXT NOT NULL,
        response    TEXT NOT NULL,
        detail      TEXT,
        category    TEXT NOT NULL DEFAULT 'normal'
    );

    CREATE TABLE IF NOT EXISTS sessions (
        id            TEXT PRIMARY KEY,
        pilot_name    TEXT NOT NULL DEFAULT 'Student',
        phase         TEXT NOT NULL DEFAULT 'BEFORE TAKEOFF',
        started_at    TEXT NOT NULL,
        completed_at  TEXT,
        status        TEXT NOT NULL DEFAULT 'active'
    );

    CREATE TABLE IF NOT EXISTS session_items (
        id              TEXT PRIMARY KEY,
        session_id      TEXT NOT NULL,
        item_id         TEXT NOT NULL,
        status          TEXT NOT NULL DEFAULT 'locked',
        attempts        INTEGER NOT NULL DEFAULT 0,
        confirmed_at    TEXT,
        skipped         INTEGER NOT NULL DEFAULT 0,
        time_spent_sec  REAL,
        activated_at    TEXT
    );
    """)

    # Migrate existing DBs: add new columns if missing
    for col, typedef in [("time_spent_sec", "REAL"), ("activated_at", "TEXT")]:
        try:
            c.execute(f"ALTER TABLE session_items ADD COLUMN {col} {typedef}")
        except Exception:
            pass

    items = [
        ("bt-01", "BEFORE TAKEOFF", 1,  "Cabin crew",       "Cabin crew, takeoff?",     "ADVISED",          "Confirm cabin crew has advised ready for takeoff via interphone.", "normal"),
        ("bt-02", "BEFORE TAKEOFF", 2,  "TO DATA",          "TO data?",                 "SET",              "V1, VR, V2 and flex temperature set on MCDU PERF TO page.", "critical"),
        ("bt-03", "BEFORE TAKEOFF", 3,  "Baro reference",   "Baro ref?",                "SET — QNH ___",    "Both baro references set to current QNH. Cross-check PFD altitudes.", "critical"),
        ("bt-04", "BEFORE TAKEOFF", 4,  "Transponder",      "TCAS?",                    "TA/RA",            "ATC transponder mode selector set to TA/RA. Squawk code set.", "critical"),
        ("bt-05", "BEFORE TAKEOFF", 5,  "Cabin / doors",    "Cabin?",                   "READY",            "DOOR/OXY overhead panel — all doors armed, slides cross-checked.", "critical"),
        ("bt-06", "BEFORE TAKEOFF", 6,  "T.O. config",      "T.O. config?",             "NORMAL",           "T/O CONFIG push button pressed — no ECAM warning. Flaps set.", "critical"),
        ("bt-07", "BEFORE TAKEOFF", 7,  "Flight controls",  "Flight controls?",         "CHECKED",          "Full and free movement of sidestick and rudder pedals verified.", "critical"),
        ("bt-08", "BEFORE TAKEOFF", 8,  "PACKS",            "PACKS?",                   "ON or OFF as req", "Pack flow as per performance requirements and temperature.", "normal"),
        ("bt-09", "BEFORE TAKEOFF", 9,  "Sliding windows",  "Sliding windows?",         "CLOSED & LOCKED",  "Both sliding side windows closed and locked. Latches confirmed.", "normal"),
        ("bt-10", "BEFORE TAKEOFF", 10, "Takeoff briefing", "Takeoff briefing?",        "CONFIRMED",        "Crew briefed: SID, acceleration altitude, engine failure drill reviewed.", "normal"),
        ("bt-11", "BEFORE TAKEOFF", 11, "SIGNS",            "SIGNS?",                   "ON",               "FASTEN SEAT BELT and NO SMOKING signs ON.", "normal"),
        ("bt-12", "BEFORE TAKEOFF", 12, "Strobe lights",    "Strobe lights?",           "AUTO or ON",       "EXT LT panel — strobe selector AUTO or ON. Turn on entering runway.", "normal"),
        ("bt-13", "BEFORE TAKEOFF", 13, "Runway/terrain",   "Clear of runway/terrain?", "CONFIRMED",        "GPWS and terrain display checked. Approach path clear.", "critical"),
        ("bt-14", "BEFORE TAKEOFF", 14, "Parking brake",    "Parking brake?",           "SET",              "Parking brake set on runway threshold. Release at thrust application.", "normal"),
    ]
    for item in items:
        c.execute("INSERT OR IGNORE INTO checklist_items VALUES (?,?,?,?,?,?,?,?)", item)

    c.commit()
    c.close()


init()


# ── Models ────────────────────────────────────────────────────────────────────

class StartSession(BaseModel):
    pilot_name: Optional[str] = "Student"


class ConfirmItem(BaseModel):
    action: str  # "confirm" | "skip"


# ── Helper: build full session response with analytics ────────────────────────

def build_session_response(c, sid: str):
    session = c.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
    if not session:
        raise HTTPException(404, "Session not found")

    rows = c.execute("""
        SELECT si.*, ci.name, ci.challenge, ci.response, ci.detail,
               ci.category, ci.order_idx
        FROM session_items si
        JOIN checklist_items ci ON si.item_id = ci.id
        WHERE si.session_id = ?
        ORDER BY ci.order_idx
    """, (sid,)).fetchall()

    items = [dict(r) for r in rows]
    total   = len(items)
    done    = sum(1 for i in items if i["status"] == "confirmed")
    skipped = sum(1 for i in items if i["skipped"])
    active  = next((i for i in items if i["status"] == "active"), None)

    # ── Analytics ────────────────────────────────────────────────────────────
    confirmed = [i for i in items if i["status"] == "confirmed"]

    dur_sec = None
    if session["completed_at"] and session["started_at"]:
        try:
            dur_sec = round((
                datetime.fromisoformat(session["completed_at"]) -
                datetime.fromisoformat(session["started_at"])
            ).total_seconds())
        except Exception:
            pass

    times = [i["time_spent_sec"] for i in confirmed if i.get("time_spent_sec") is not None]
    avg_time = round(sum(times) / len(times), 1) if times else None

    slowest = sorted(
        [i for i in confirmed if i.get("time_spent_sec")],
        key=lambda x: x["time_spent_sec"], reverse=True
    )[:3]
    slowest_out = [{"name": i["name"], "time": round(i["time_spent_sec"], 1)} for i in slowest]

    weak_spots = [
        {"name": i["name"], "category": i["category"], "order_idx": i["order_idx"]}
        for i in items if i["skipped"]
    ]

    score = max(0, 100 - len(weak_spots) * 7 - (5 if avg_time and avg_time > 90 else 0))
    grade = "S" if score == 100 else "A" if score >= 93 else "B" if score >= 80 else "C" if score >= 65 else "D"

    return {
        **dict(session),
        "items": items,
        "progress": {
            "total": total, "done": done, "skipped": skipped,
            "pct": round(done / total * 100) if total else 0,
            "active_idx": active["order_idx"] if active else None,
        },
        "analytics": {
            "duration_sec": dur_sec,
            "avg_item_time": avg_time,
            "slowest_items": slowest_out,
            "weak_spots": weak_spots,
            "score": score,
            "grade": grade,
        },
    }


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/checklist")
def get_checklist():
    c = db()
    rows = c.execute("SELECT * FROM checklist_items ORDER BY order_idx").fetchall()
    c.close()
    return [dict(r) for r in rows]


@app.post("/sessions")
def start_session(body: StartSession):
    c = db()
    sid = str(uuid.uuid4())
    ts  = now_iso()
    c.execute(
        "INSERT INTO sessions VALUES (?,?,?,?,?,?)",
        (sid, body.pilot_name, "BEFORE TAKEOFF", ts, None, "active")
    )
    items = c.execute(
        "SELECT id FROM checklist_items ORDER BY order_idx"
    ).fetchall()
    for i, item in enumerate(items):
        status    = "active" if i == 0 else "locked"
        activated = ts        if i == 0 else None
        c.execute(
            "INSERT INTO session_items VALUES (?,?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), sid, item["id"], status, 0, None, 0, None, activated)
        )
    c.commit()
    c.close()
    return {"session_id": sid}


@app.get("/sessions/{sid}")
def get_session(sid: str):
    c = db()
    result = build_session_response(c, sid)
    c.close()
    return result


@app.post("/sessions/{sid}/items/{item_id}")
def act_on_item(sid: str, item_id: str, body: ConfirmItem):
    if body.action not in ("confirm", "skip"):
        raise HTTPException(400, "action must be confirm or skip")

    c = db()
    row = c.execute(
        "SELECT * FROM session_items WHERE session_id=? AND item_id=?",
        (sid, item_id)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Item not found in session")
    if row["status"] == "locked":
        raise HTTPException(409, "Item is locked")
    if row["status"] == "confirmed":
        raise HTTPException(409, "Item already confirmed")

    skipped_flag = 1 if body.action == "skip" else 0
    confirmed_ts = now_iso()

    # Measure time spent on this item
    time_spent = None
    if row["activated_at"]:
        try:
            t0 = datetime.fromisoformat(row["activated_at"])
            t1 = datetime.fromisoformat(confirmed_ts)
            time_spent = round((t1 - t0).total_seconds(), 2)
        except Exception:
            pass

    c.execute(
        "UPDATE session_items "
        "SET status='confirmed', attempts=?, confirmed_at=?, skipped=?, time_spent_sec=? "
        "WHERE session_id=? AND item_id=?",
        (row["attempts"] + 1, confirmed_ts, skipped_flag, time_spent, sid, item_id)
    )

    # Unlock next item
    all_items = c.execute(
        "SELECT si.item_id, ci.order_idx FROM session_items si "
        "JOIN checklist_items ci ON si.item_id=ci.id "
        "WHERE si.session_id=? ORDER BY ci.order_idx",
        (sid,)
    ).fetchall()

    cur = next(i for i, r in enumerate(all_items) if r["item_id"] == item_id)
    if cur + 1 < len(all_items):
        c.execute(
            "UPDATE session_items SET status='active', activated_at=? "
            "WHERE session_id=? AND item_id=?",
            (now_iso(), sid, all_items[cur + 1]["item_id"])
        )
    else:
        c.execute(
            "UPDATE sessions SET status='completed', completed_at=? WHERE id=?",
            (now_iso(), sid)
        )

    c.commit()
    c.close()
    return {"ok": True}


@app.get("/sessions/{sid}/report")
def get_report(sid: str):
    c = db()
    result = build_session_response(c, sid)
    c.close()
    return result


@app.get("/stats/leaderboard")
def leaderboard():
    """Top 10 completed sessions by score then duration."""
    c = db()
    rows = c.execute("""
        SELECT s.id, s.pilot_name, s.started_at, s.completed_at,
               SUM(CASE WHEN si.skipped=1 THEN 1 ELSE 0 END) AS skips
        FROM sessions s
        JOIN session_items si ON si.session_id = s.id
        WHERE s.status = 'completed'
        GROUP BY s.id
        ORDER BY skips ASC, s.completed_at ASC
        LIMIT 10
    """).fetchall()
    c.close()

    out = []
    for r in rows:
        r = dict(r)
        score = max(0, 100 - r["skips"] * 7)
        grade = "S" if score == 100 else "A" if score >= 93 else "B" if score >= 80 else "C" if score >= 65 else "D"
        dur = None
        if r["completed_at"] and r["started_at"]:
            try:
                dur = round((
                    datetime.fromisoformat(r["completed_at"]) -
                    datetime.fromisoformat(r["started_at"])
                ).total_seconds())
            except Exception:
                pass
        out.append({**r, "score": score, "grade": grade, "duration_sec": dur})
    return out


@app.get("/health")
def health():
    return {"status": "ok", "version": "2.0.0"}

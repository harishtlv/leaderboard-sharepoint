from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import sqlite3
import threading
import time
import logging
from datetime import datetime, timedelta
from contextlib import contextmanager

# ── Optional SharePoint import ──────────────────────────────────────────────
# Uncomment when Office365-REST-Python-Client is installed
# from office365.sharepoint.client_context import ClientContext
# from office365.sharepoint.files.file import File
# from office365.runtime.auth.user_credential import UserCredential
# import pandas as pd
# from io import BytesIO

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Idea Leaderboard API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Config ───────────────────────────────────────────────────────────────────
DB_PATH = "leaderboard.db"
POLL_INTERVAL = 300  # seconds (5 minutes)

# SharePoint config — fill these in
SP_SITE_URL  = "https://yourcompany.sharepoint.com/sites/yoursite"
SP_FILE_URL  = "/sites/yoursite/Shared Documents/Ideas.xlsx"
SP_USERNAME  = "you@company.com"
SP_PASSWORD  = "your_password"

# ── Database ─────────────────────────────────────────────────────────────────
@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

def init_db():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS ideas (
                id          INTEGER PRIMARY KEY,
                form_id     TEXT UNIQUE,          -- Forms response ID (dedup)
                user_name   TEXT NOT NULL,
                account     TEXT NOT NULL,
                idea_text   TEXT,
                submitted_at DATETIME NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_submitted ON ideas(submitted_at);
            CREATE INDEX IF NOT EXISTS idx_user      ON ideas(user_name);
            CREATE INDEX IF NOT EXISTS idx_account   ON ideas(account);
        """)
        conn.commit()
    logger.info("Database ready.")

# ── SharePoint poller ────────────────────────────────────────────────────────
def fetch_from_sharepoint():
    """
    Reads the Forms Excel from SharePoint and upserts new rows into SQLite.
    Replace the demo block below with the real SharePoint call.
    """
    try:
        # ── DEMO: inject fake data so the app works without SharePoint ──
        import random, uuid
        users    = ["Alice", "Bob", "Carol", "Dave", "Eve"]
        accounts = ["Acme Corp", "Globex", "Initech", "Umbrella"]
        with get_db() as conn:
            for _ in range(random.randint(0, 3)):
                fake_id = str(uuid.uuid4())
                submitted = datetime.now() - timedelta(days=random.randint(0, 6))
                try:
                    conn.execute(
                        """INSERT OR IGNORE INTO ideas
                           (form_id, user_name, account, idea_text, submitted_at)
                           VALUES (?, ?, ?, ?, ?)""",
                        (fake_id,
                         random.choice(users),
                         random.choice(accounts),
                         "Demo idea",
                         submitted.isoformat())
                    )
                except Exception:
                    pass
            conn.commit()
        logger.info("Demo data refreshed.")
        return

        # ── REAL SharePoint block (uncomment when ready) ─────────────────
        # ctx = ClientContext(SP_SITE_URL).with_credentials(
        #     UserCredential(SP_USERNAME, SP_PASSWORD)
        # )
        # response = File.open_binary(ctx, SP_FILE_URL)
        # df = pd.read_excel(BytesIO(response.content)).dropna(how="all")
        #
        # # Adjust column names to match your actual Forms questions:
        # df = df.rename(columns={
        #     "ID":               "form_id",
        #     "Name":             "user_name",       # or the question text
        #     "Account Name":     "account",
        #     "Your Idea":        "idea_text",
        #     "Completion time":  "submitted_at",
        # })
        #
        # with get_db() as conn:
        #     for _, row in df.iterrows():
        #         conn.execute(
        #             """INSERT OR IGNORE INTO ideas
        #                (form_id, user_name, account, idea_text, submitted_at)
        #                VALUES (:form_id, :user_name, :account,
        #                        :idea_text, :submitted_at)""",
        #             dict(row)
        #         )
        #     conn.commit()
        # logger.info(f"Synced {len(df)} rows from SharePoint.")

    except Exception as e:
        logger.error(f"Poller error: {e}")

def poll_loop():
    while True:
        fetch_from_sharepoint()
        time.sleep(POLL_INTERVAL)

# ── Helpers ──────────────────────────────────────────────────────────────────
def week_bounds(offset=0):
    """Return (start, end) for the current week (Mon–Sun) ± offset weeks."""
    today = datetime.now().date()
    monday = today - timedelta(days=today.weekday()) + timedelta(weeks=offset)
    sunday = monday + timedelta(days=6)
    return str(monday), str(sunday)

# ── API routes ────────────────────────────────────────────────────────────────
@app.get("/api/leaderboard")
def get_leaderboard(week_offset: int = 0, top: int = 10):
    start, end = week_bounds(week_offset)
    with get_db() as conn:
        users = conn.execute("""
            SELECT user_name, COUNT(*) as idea_count
            FROM ideas
            WHERE DATE(submitted_at) BETWEEN ? AND ?
            GROUP BY user_name
            ORDER BY idea_count DESC
            LIMIT ?
        """, (start, end, top)).fetchall()

        accounts = conn.execute("""
            SELECT account, COUNT(*) as idea_count
            FROM ideas
            WHERE DATE(submitted_at) BETWEEN ? AND ?
            GROUP BY account
            ORDER BY idea_count DESC
            LIMIT ?
        """, (start, end, top)).fetchall()

        total = conn.execute("""
            SELECT COUNT(*) as cnt FROM ideas
            WHERE DATE(submitted_at) BETWEEN ? AND ?
        """, (start, end)).fetchone()["cnt"]

    return {
        "week_start": start,
        "week_end":   end,
        "total_ideas": total,
        "top_users":    [dict(r) for r in users],
        "top_accounts": [dict(r) for r in accounts],
    }

@app.get("/api/stats")
def get_stats():
    with get_db() as conn:
        total     = conn.execute("SELECT COUNT(*) as c FROM ideas").fetchone()["c"]
        this_week = conn.execute("""
            SELECT COUNT(*) as c FROM ideas
            WHERE DATE(submitted_at) BETWEEN ? AND ?
        """, week_bounds()).fetchone()["c"]
        last_sync = conn.execute("""
            SELECT MAX(submitted_at) as last FROM ideas
        """).fetchone()["last"]
    return {"total_all_time": total, "this_week": this_week, "last_sync": last_sync}

@app.get("/api/trend")
def get_trend(weeks: int = 6):
    result = []
    for offset in range(-(weeks - 1), 1):
        start, end = week_bounds(offset)
        with get_db() as conn:
            count = conn.execute("""
                SELECT COUNT(*) as c FROM ideas
                WHERE DATE(submitted_at) BETWEEN ? AND ?
            """, (start, end)).fetchone()["c"]
        result.append({"week_start": start, "count": count})
    return result

@app.post("/api/refresh")
def manual_refresh():
    fetch_from_sharepoint()
    return {"status": "ok", "refreshed_at": datetime.now().isoformat()}

# ── Serve frontend ────────────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def serve_frontend():
    return FileResponse("static/index.html")

# ── Startup ───────────────────────────────────────────────────────────────────
@app.on_event("startup")
def startup():
    init_db()
    fetch_from_sharepoint()                        # first load immediately
    t = threading.Thread(target=poll_loop, daemon=True)
    t.start()
    logger.info("Poller started.")

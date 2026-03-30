from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import os
import sqlite3
import threading
import time
import logging
from pathlib import Path
from datetime import datetime, timedelta
from contextlib import contextmanager
import pandas as pd

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent


def get_path_env(name: str, default: Path) -> Path:
    value = os.getenv(name)
    if not value:
        return default
    path = Path(value).expanduser()
    return path if path.is_absolute() else (BASE_DIR / path).resolve()


def get_int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {value!r}") from exc

app = FastAPI(title="Idea Leaderboard API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Config ───────────────────────────────────────────────────────────────────
DB_PATH = get_path_env("DB_PATH", BASE_DIR / "leaderboard.db")
POLL_INTERVAL = get_int_env("POLL_INTERVAL", 3600)  # seconds (1 hour)
EXCEL_DROP_FOLDER = get_path_env("EXCEL_DROP_FOLDER", BASE_DIR / "excel_drop")
EXCEL_FILE_GLOB = os.getenv("EXCEL_FILE_GLOB", "*.xlsx")
MIN_FILE_AGE_SECONDS = get_int_env("MIN_FILE_AGE_SECONDS", 120)
EXCEL_COLUMN_MAP = {
    "ID": "form_id",
    "Name": "user_name",
    "Account Name": "account",
    "Your Idea": "idea_text",
    "Completion time": "submitted_at",
}

# ── Database ─────────────────────────────────────────────────────────────────
@contextmanager
def get_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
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

def get_excel_files(folder: Path) -> list[Path]:
    if not folder.exists():
        logger.warning("Excel drop folder does not exist: %s", folder.resolve())
        return []

    files = [path for path in folder.glob(EXCEL_FILE_GLOB) if path.is_file()]
    if not files:
        logger.info("No Excel files found in %s", folder.resolve())
        return []

    return sorted(files, key=lambda path: path.stat().st_mtime, reverse=True)


def normalize_ideas_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    df = df.dropna(how="all").rename(columns=EXCEL_COLUMN_MAP)

    required_columns = {"form_id", "user_name", "account", "submitted_at"}
    missing_columns = required_columns - set(df.columns)
    if missing_columns:
        missing_list = ", ".join(sorted(missing_columns))
        raise ValueError(f"Excel file is missing required columns: {missing_list}")

    if "idea_text" not in df.columns:
        df["idea_text"] = None

    df = df[["form_id", "user_name", "account", "idea_text", "submitted_at"]].copy()
    df = df.drop_duplicates(subset=["form_id"], keep="last")
    df["form_id"] = df["form_id"].astype("string").str.strip()
    df["user_name"] = df["user_name"].astype("string").str.strip()
    df["account"] = df["account"].astype("string").str.strip()
    df["idea_text"] = df["idea_text"].astype("string").str.strip()

    submitted = pd.to_datetime(df["submitted_at"], errors="coerce")
    df["submitted_at"] = submitted.dt.strftime("%Y-%m-%dT%H:%M:%S")

    df = df.replace({"<NA>": None, "nan": None, "NaT": None})
    df = df.dropna(subset=["form_id", "user_name", "account", "submitted_at"])
    df = df[df["form_id"] != ""]
    df = df[df["user_name"] != ""]
    df = df[df["account"] != ""]
    return df


def fetch_from_sharepoint(raise_on_failure: bool = False):
    """
    Reads the newest valid Forms Excel file from the drop folder and inserts unseen rows.
    The function name is kept for compatibility with the rest of the app.
    """
    files = get_excel_files(EXCEL_DROP_FOLDER)
    if not files:
        return {
            "status": "no_file",
            "processed_file": None,
            "rows_read": 0,
            "rows_inserted": 0,
        }

    errors: list[str] = []
    skipped_recent: list[str] = []
    now_ts = time.time()
    for excel_file in files:
        file_age = now_ts - excel_file.stat().st_mtime
        if file_age < MIN_FILE_AGE_SECONDS:
            skipped_recent.append(excel_file.name)
            logger.info(
                "Skipping %s because it was modified %.1f seconds ago; waiting for minimum age of %s seconds.",
                excel_file.name,
                file_age,
                MIN_FILE_AGE_SECONDS,
            )
            continue

        try:
            df = normalize_ideas_dataframe(pd.read_excel(excel_file))

            inserted = 0
            with get_db() as conn:
                for row in df.to_dict(orient="records"):
                    cursor = conn.execute(
                        """INSERT OR IGNORE INTO ideas
                           (form_id, user_name, account, idea_text, submitted_at)
                           VALUES (:form_id, :user_name, :account, :idea_text, :submitted_at)""",
                        row,
                    )
                    inserted += cursor.rowcount
                conn.commit()

            if errors:
                logger.warning(
                    "Processed fallback workbook %s after skipping newer invalid files: %s",
                    excel_file.name,
                    " | ".join(errors),
                )

            logger.info(
                "Processed %s: %s rows read, %s new rows inserted.",
                excel_file.name,
                len(df),
                inserted,
            )
            return {
                "status": "ok",
                "processed_file": excel_file.name,
                "rows_read": len(df),
                "rows_inserted": inserted,
            }
        except Exception as exc:
            message = f"{excel_file.name}: {exc}"
            errors.append(message)
            logger.error("Workbook import failed for %s: %s", excel_file.name, exc)

    if skipped_recent and not errors:
        detail = (
            f"No eligible Excel files are old enough to process yet. "
            f"Minimum file age is {MIN_FILE_AGE_SECONDS} seconds."
        )
        if raise_on_failure:
            raise ValueError(detail)
        logger.info("%s Skipped: %s", detail, ", ".join(skipped_recent))
        return {
            "status": "waiting_for_file_age",
            "processed_file": None,
            "rows_read": 0,
            "rows_inserted": 0,
            "error": detail,
        }

    detail = "All matching Excel files failed to import."
    if errors:
        detail = f"{detail} {errors[0]}"
    if raise_on_failure:
        raise ValueError(detail)
    logger.error("Poller error: %s", detail)
    return {
        "status": "error",
        "processed_file": None,
        "rows_read": 0,
        "rows_inserted": 0,
        "error": detail,
    }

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
    try:
        result = fetch_from_sharepoint(raise_on_failure=True)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if result["status"] == "no_file":
        raise HTTPException(status_code=404, detail="No Excel files found to refresh.")
    if result["status"] == "waiting_for_file_age":
        raise HTTPException(status_code=409, detail=result["error"])

    return {
        "status": "ok",
        "refreshed_at": datetime.now().isoformat(),
        "processed_file": result["processed_file"],
        "rows_read": result["rows_read"],
        "rows_inserted": result["rows_inserted"],
    }

# ── Serve frontend ────────────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

@app.get("/")
def serve_frontend():
    return FileResponse(BASE_DIR / "static" / "index.html")

# ── Startup ───────────────────────────────────────────────────────────────────
@app.on_event("startup")
def startup():
    init_db()
    fetch_from_sharepoint()                        # first load immediately
    t = threading.Thread(target=poll_loop, daemon=True)
    t.start()
    logger.info("Poller started.")

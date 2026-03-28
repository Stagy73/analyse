"""
database.py — Couche SQLite async (aiosqlite)
Gère : posts Reddit, réponses générées, logs d'actions, configuration
"""
import aiosqlite
import json
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from loguru import logger

DB_PATH = Path(__file__).parent.parent / "data" / "database.db"
DB_PATH.parent.mkdir(exist_ok=True)


@asynccontextmanager
async def get_db():
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA foreign_keys=ON")
    try:
        yield db
    finally:
        await db.close()


async def init_db():
    """Crée toutes les tables si elles n'existent pas."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.executescript("""
            CREATE TABLE IF NOT EXISTS posts (
                id              TEXT PRIMARY KEY,
                title           TEXT NOT NULL,
                body            TEXT,
                subreddit       TEXT NOT NULL,
                url             TEXT NOT NULL,
                author          TEXT,
                score           INTEGER DEFAULT 0,
                num_comments    INTEGER DEFAULT 0,
                created_utc     REAL,
                scraped_at      TEXT DEFAULT (datetime('now')),
                intent          TEXT DEFAULT 'unknown',
                opportunity_score INTEGER DEFAULT 0,
                tags            TEXT DEFAULT '[]',
                status          TEXT DEFAULT 'new',
                notes           TEXT
            );

            CREATE TABLE IF NOT EXISTS replies (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id         TEXT NOT NULL REFERENCES posts(id),
                variant         TEXT NOT NULL,
                content         TEXT NOT NULL,
                has_link        INTEGER DEFAULT 0,
                status          TEXT DEFAULT 'draft',
                posted_at       TEXT,
                reddit_comment_id TEXT,
                created_at      TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS action_logs (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                action      TEXT NOT NULL,
                target_id   TEXT,
                result      TEXT,
                error       TEXT,
                created_at  TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS settings (
                key     TEXT PRIMARY KEY,
                value   TEXT NOT NULL,
                updated_at TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS daily_stats (
                date            TEXT PRIMARY KEY,
                posts_scraped   INTEGER DEFAULT 0,
                replies_sent    INTEGER DEFAULT 0,
                replies_draft   INTEGER DEFAULT 0,
                errors          INTEGER DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS idx_posts_status ON posts(status);
            CREATE INDEX IF NOT EXISTS idx_posts_scraped ON posts(scraped_at);
            CREATE INDEX IF NOT EXISTS idx_replies_post ON replies(post_id);
            CREATE INDEX IF NOT EXISTS idx_logs_action ON action_logs(action);
        """)

        # Paramètres par défaut
        defaults = {
            "keywords": json.dumps(["casino", "no kyc", "crypto gambling", "withdraw problem", "online casino", "casino bonus"]),
            "subreddit_blacklist": json.dumps(["spam", "test"]),
            "max_posts_per_day": "20",
            "max_replies_per_day": "5",
            "min_delay": "45",
            "max_delay": "180",
            "link_ratio": "0.4",
            "affiliate_link": "https://casinofrplus.com/casino-sans-kyc/",
            "simulation_mode": "true",
            "scraping_enabled": "false",
            "auto_schedule": "false",
            "schedule_interval_hours": "4",
            "min_comments": "5",
            "max_age_hours": "24",
        }
        for k, v in defaults.items():
            await db.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v)
            )
        await db.commit()
        logger.info(f"✅ Base de données initialisée : {DB_PATH}")


# ─── POSTS ────────────────────────────────────────────────────────────────────

async def upsert_post(db: aiosqlite.Connection, post: dict) -> bool:
    """Insère ou ignore un post. Retourne True si nouveau."""
    try:
        cursor = await db.execute(
            """INSERT OR IGNORE INTO posts
               (id, title, body, subreddit, url, author, score, num_comments, created_utc, tags)
               VALUES (:id, :title, :body, :subreddit, :url, :author, :score, :num_comments, :created_utc, :tags)""",
            post
        )
        await db.commit()
        return cursor.rowcount > 0
    except Exception as e:
        logger.error(f"upsert_post error: {e}")
        return False


async def get_posts(db: aiosqlite.Connection, status: str = None, limit: int = 100) -> list:
    if status:
        rows = await db.execute_fetchall(
            "SELECT * FROM posts WHERE status=? ORDER BY opportunity_score DESC, scraped_at DESC LIMIT ?",
            (status, limit)
        )
    else:
        rows = await db.execute_fetchall(
            "SELECT * FROM posts ORDER BY opportunity_score DESC, scraped_at DESC LIMIT ?",
            (limit,)
        )
    return [dict(r) for r in rows]


async def get_post(db: aiosqlite.Connection, post_id: str) -> dict | None:
    rows = await db.execute_fetchall("SELECT * FROM posts WHERE id=?", (post_id,))
    return dict(rows[0]) if rows else None


async def update_post_classification(db: aiosqlite.Connection, post_id: str, intent: str, score: int, tags: list):
    await db.execute(
        "UPDATE posts SET intent=?, opportunity_score=?, tags=? WHERE id=?",
        (intent, score, json.dumps(tags), post_id)
    )
    await db.commit()


async def update_post_status(db: aiosqlite.Connection, post_id: str, status: str):
    await db.execute("UPDATE posts SET status=? WHERE id=?", (status, post_id))
    await db.commit()


# ─── REPLIES ──────────────────────────────────────────────────────────────────

async def save_replies(db: aiosqlite.Connection, post_id: str, variants: list[dict]) -> list[int]:
    """Supprime les anciens drafts et insère les nouveaux. Retourne les IDs."""
    await db.execute("DELETE FROM replies WHERE post_id=? AND status='draft'", (post_id,))
    ids = []
    for v in variants:
        cursor = await db.execute(
            "INSERT INTO replies (post_id, variant, content, has_link, status) VALUES (?,?,?,?,?)",
            (post_id, v["variant"], v["content"], int(v.get("has_link", False)), "draft")
        )
        ids.append(cursor.lastrowid)
    await db.commit()
    return ids


async def get_replies(db: aiosqlite.Connection, post_id: str) -> list:
    rows = await db.execute_fetchall(
        "SELECT * FROM replies WHERE post_id=? ORDER BY id", (post_id,)
    )
    return [dict(r) for r in rows]


async def get_reply(db: aiosqlite.Connection, reply_id: int) -> dict | None:
    rows = await db.execute_fetchall("SELECT * FROM replies WHERE id=?", (reply_id,))
    return dict(rows[0]) if rows else None


async def update_reply(db: aiosqlite.Connection, reply_id: int, content: str):
    await db.execute("UPDATE replies SET content=? WHERE id=?", (content, reply_id))
    await db.commit()


async def mark_reply_posted(db: aiosqlite.Connection, reply_id: int, comment_id: str = None):
    await db.execute(
        "UPDATE replies SET status='posted', posted_at=datetime('now'), reddit_comment_id=? WHERE id=?",
        (comment_id, reply_id)
    )
    await db.commit()


# ─── LOGS ─────────────────────────────────────────────────────────────────────

async def log_action(db: aiosqlite.Connection, action: str, target_id: str = None,
                     result: str = None, error: str = None):
    await db.execute(
        "INSERT INTO action_logs (action, target_id, result, error) VALUES (?,?,?,?)",
        (action, target_id, result, error)
    )
    today = datetime.utcnow().date().isoformat()
    await db.execute(
        "INSERT OR IGNORE INTO daily_stats (date) VALUES (?)", (today,)
    )
    if action == "scrape":
        await db.execute("UPDATE daily_stats SET posts_scraped=posts_scraped+1 WHERE date=?", (today,))
    elif action == "post_reply":
        await db.execute("UPDATE daily_stats SET replies_sent=replies_sent+1 WHERE date=?", (today,))
    elif action == "error":
        await db.execute("UPDATE daily_stats SET errors=errors+1 WHERE date=?", (today,))
    await db.commit()


async def get_logs(db: aiosqlite.Connection, limit: int = 200) -> list:
    rows = await db.execute_fetchall(
        "SELECT * FROM action_logs ORDER BY id DESC LIMIT ?", (limit,)
    )
    return [dict(r) for r in rows]


async def get_daily_stats(db: aiosqlite.Connection, days: int = 7) -> list:
    rows = await db.execute_fetchall(
        "SELECT * FROM daily_stats ORDER BY date DESC LIMIT ?", (days,)
    )
    return [dict(r) for r in rows]


# ─── SETTINGS ─────────────────────────────────────────────────────────────────

async def get_setting(db: aiosqlite.Connection, key: str) -> str | None:
    rows = await db.execute_fetchall("SELECT value FROM settings WHERE key=?", (key,))
    return rows[0]["value"] if rows else None


async def get_all_settings(db: aiosqlite.Connection) -> dict:
    rows = await db.execute_fetchall("SELECT key, value FROM settings")
    return {r["key"]: r["value"] for r in rows}


async def set_setting(db: aiosqlite.Connection, key: str, value: str):
    await db.execute(
        "INSERT OR REPLACE INTO settings (key, value, updated_at) VALUES (?, ?, datetime('now'))",
        (key, value)
    )
    await db.commit()


async def get_today_reply_count(db: aiosqlite.Connection) -> int:
    today = datetime.utcnow().date().isoformat()
    rows = await db.execute_fetchall(
        "SELECT replies_sent FROM daily_stats WHERE date=?", (today,)
    )
    return rows[0]["replies_sent"] if rows else 0

"""
main.py — FastAPI backend principal
Routes : posts, réponses, scraping, settings, stats, logs
"""
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from loguru import logger
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv

load_dotenv("config/.env")

from backend.database import (
    init_db, get_db, get_posts, get_post, get_reply, get_replies,
    save_replies, update_reply, get_logs, get_daily_stats,
    get_all_settings, set_setting, get_setting, log_action
)
from backend.scraper import scrape_reddit
from backend.generator import generate_replies
from backend.poster import post_reply, check_reddit_auth
from backend.classifier import classify_post, score_label

# ─── LOGS ─────────────────────────────────────────────────────────────────────
Path("logs").mkdir(exist_ok=True)
logger.add(
    "logs/reddit_bot_{time:YYYY-MM-DD}.log",
    rotation="1 day", retention="14 days",
    level="DEBUG", format="{time:HH:mm:ss} | {level} | {message}"
)

scheduler = AsyncIOScheduler()


# ─── LIFESPAN ─────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    logger.info("🚀 Reddit Bot démarré")

    # Scheduler auto
    scheduler.add_job(scheduled_scrape, "interval", hours=4, id="auto_scrape", replace_existing=True)
    scheduler.start()

    yield

    scheduler.shutdown()
    logger.info("👋 Reddit Bot arrêté")


async def scheduled_scrape():
    async with get_db() as db:
        enabled = await get_setting(db, "auto_schedule")
        if enabled != "true":
            return
    logger.info("⏰ Scraping automatique planifié")
    await scrape_reddit()


# ─── APP ──────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Reddit Outreach Bot",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Servir le frontend
FRONTEND = Path(__file__).parent.parent / "frontend"
if FRONTEND.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND)), name="static")


# ─── MODÈLES ──────────────────────────────────────────────────────────────────

class ScrapeRequest(BaseModel):
    keywords: Optional[list[str]] = None
    max_age_hours: int = 24
    min_comments: int = 5

class GenerateRequest(BaseModel):
    post_id: str
    use_ai: bool = False

class UpdateReplyRequest(BaseModel):
    content: str

class PostRequest(BaseModel):
    reply_id: int
    simulate: Optional[bool] = None

class SettingsUpdate(BaseModel):
    settings: dict[str, str]

class ScrapeUrlRequest(BaseModel):
    url: str


# ─── ROUTES FRONTEND ──────────────────────────────────────────────────────────

@app.get("/")
async def serve_frontend():
    index = FRONTEND / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return JSONResponse({"message": "Reddit Outreach Bot API", "docs": "/docs"})


# ─── STATUS ───────────────────────────────────────────────────────────────────

@app.get("/api/status")
async def get_status():
    async with get_db() as db:
        settings = await get_all_settings(db)
        stats = await get_daily_stats(db, 1)
        today = stats[0] if stats else {}

    auth = await check_reddit_auth()

    return {
        "status": "running",
        "simulation_mode": settings.get("simulation_mode", "true") == "true",
        "reddit_auth": auth,
        "today": today,
        "settings": {
            "max_replies_per_day": settings.get("max_replies_per_day", "5"),
            "auto_schedule": settings.get("auto_schedule", "false"),
        }
    }


# ─── POSTS ────────────────────────────────────────────────────────────────────

@app.get("/api/posts")
async def list_posts(status: Optional[str] = None, limit: int = 100):
    async with get_db() as db:
        posts = await get_posts(db, status=status, limit=limit)
    # Enrichir
    for p in posts:
        p["tags"] = json.loads(p["tags"]) if isinstance(p["tags"], str) else p["tags"]
        p["score_label"] = score_label(p["opportunity_score"])
        if p["created_utc"]:
            p["created_human"] = datetime.utcfromtimestamp(p["created_utc"]).strftime("%d/%m %H:%M")
    return {"posts": posts, "total": len(posts)}


@app.get("/api/posts/{post_id}")
async def get_post_detail(post_id: str):
    async with get_db() as db:
        post = await get_post(db, post_id)
        if not post:
            raise HTTPException(404, "Post introuvable")
        replies = await get_replies(db, post_id)
    post["tags"] = json.loads(post["tags"]) if isinstance(post["tags"], str) else post["tags"]
    return {"post": post, "replies": replies}


@app.delete("/api/posts/{post_id}")
async def delete_post(post_id: str):
    async with get_db() as db:
        await db.execute("DELETE FROM posts WHERE id=?", (post_id,))
        await db.commit()
    return {"success": True}


# ─── SCRAPING ─────────────────────────────────────────────────────────────────

@app.post("/api/scrape")
async def trigger_scrape(req: ScrapeRequest, background_tasks: BackgroundTasks):
    """Lance le scraping en tâche de fond."""
    background_tasks.add_task(
        scrape_reddit,
        keywords=req.keywords,
        max_age_hours=req.max_age_hours,
        min_comments=req.min_comments,
    )
    return {"success": True, "message": "Scraping lancé en arrière-plan"}


@app.post("/api/scrape/sync")
async def trigger_scrape_sync(req: ScrapeRequest):
    """Lance le scraping de façon synchrone (attente du résultat)."""
    stats = await scrape_reddit(
        keywords=req.keywords,
        max_age_hours=req.max_age_hours,
        min_comments=req.min_comments,
    )
    return {"success": True, "stats": stats}


@app.post("/api/scrape/url")
async def scrape_url(req: ScrapeUrlRequest):
    from backend.scraper import scrape_single_post
    post = await scrape_single_post(req.url)
    if not post:
        raise HTTPException(400, "Impossible de scraper ce post")
    return {"success": True, "post": post}


# ─── GÉNÉRATION ───────────────────────────────────────────────────────────────

@app.post("/api/generate")
async def generate(req: GenerateRequest):
    async with get_db() as db:
        post = await get_post(db, req.post_id)
        if not post:
            raise HTTPException(404, "Post introuvable")
        affiliate_link = await get_setting(db, "affiliate_link")
        link_ratio = float(await get_setting(db, "link_ratio") or 0.4)

    post["tags"] = json.loads(post["tags"]) if isinstance(post["tags"], str) else post["tags"]

    # Décider si on inclut le lien selon le ratio configuré
    import random
    include_link = random.random() < link_ratio
    link = affiliate_link if include_link else None

    variants = await generate_replies(post, affiliate_link=link, use_ai=req.use_ai)

    async with get_db() as db:
        ids = await save_replies(db, req.post_id, variants)
        for i, v in enumerate(variants):
            v["id"] = ids[i]

    return {"success": True, "variants": variants}


# ─── RÉPONSES ─────────────────────────────────────────────────────────────────

@app.get("/api/replies/{post_id}")
async def list_replies(post_id: str):
    async with get_db() as db:
        replies = await get_replies(db, post_id)
    return {"replies": replies}


@app.put("/api/replies/{reply_id}")
async def edit_reply(reply_id: int, req: UpdateReplyRequest):
    async with get_db() as db:
        reply = await get_reply(db, reply_id)
        if not reply:
            raise HTTPException(404, "Réponse introuvable")
        await update_reply(db, reply_id, req.content)
    return {"success": True}


@app.post("/api/post")
async def post_to_reddit(req: PostRequest):
    """
    Poste une réponse sur Reddit.
    NÉCESSITE une action humaine consciente (clic sur le bouton).
    """
    result = await post_reply(req.reply_id, simulate=req.simulate)
    return result


# ─── SETTINGS ─────────────────────────────────────────────────────────────────

@app.get("/api/settings")
async def read_settings():
    async with get_db() as db:
        s = await get_all_settings(db)
    # Parser JSON fields
    for key in ["keywords", "subreddit_blacklist"]:
        if key in s:
            try:
                s[key] = json.loads(s[key])
            except Exception:
                pass
    return s


@app.post("/api/settings")
async def write_settings(req: SettingsUpdate):
    async with get_db() as db:
        for k, v in req.settings.items():
            # Sérialiser les listes
            if isinstance(v, list):
                v = json.dumps(v)
            await set_setting(db, k, str(v))
        # Mettre à jour le scheduler si nécessaire
        interval = int(await get_setting(db, "schedule_interval_hours") or 4)
        if scheduler.get_job("auto_scrape"):
            scheduler.reschedule_job("auto_scrape", trigger="interval", hours=interval)
    return {"success": True}


# ─── LOGS & STATS ─────────────────────────────────────────────────────────────

@app.get("/api/logs")
async def read_logs(limit: int = 200):
    async with get_db() as db:
        logs = await get_logs(db, limit)
    return {"logs": logs}


@app.get("/api/stats")
async def read_stats(days: int = 7):
    async with get_db() as db:
        stats = await get_daily_stats(db, days)
        # Totaux globaux
        rows = await db.execute_fetchall("SELECT COUNT(*) as n FROM posts")
        total_posts = rows[0]["n"] if rows else 0
        rows = await db.execute_fetchall("SELECT COUNT(*) as n FROM replies WHERE status='posted'")
        total_posted = rows[0]["n"] if rows else 0
        rows = await db.execute_fetchall("SELECT COUNT(*) as n FROM posts WHERE status='new'")
        pending = rows[0]["n"] if rows else 0

    return {
        "daily": stats,
        "totals": {
            "posts_scraped": total_posts,
            "replies_posted": total_posted,
            "pending_posts": pending,
        }
    }


@app.delete("/api/logs")
async def clear_logs():
    async with get_db() as db:
        await db.execute("DELETE FROM action_logs")
        await db.commit()
    return {"success": True}

"""
poster.py — Poster des réponses sur Reddit via PRAW
Mode SAFE :
  - délais aléatoires entre actions
  - limite journalière
  - mode simulation (aucun post réel)
  - validation humaine obligatoire avant envoi
"""
import os
import asyncio
import random
from loguru import logger
import praw
import praw.exceptions

from backend.database import (
    get_db, get_post, get_reply, mark_reply_posted,
    update_post_status, log_action, get_setting, get_today_reply_count
)
from backend.scraper import build_reddit_client


# ─── POSTER UNE RÉPONSE ───────────────────────────────────────────────────────

async def post_reply(reply_id: int, simulate: bool = None) -> dict:
    """
    Poste une réponse Reddit.
    Si simulate=True : ne poste pas réellement, marque comme simulé.
    Retourne : {"success": bool, "message": str, "comment_id": str|None}
    """
    async with get_db() as db:
        # Charger les données
        reply = await get_reply(db, reply_id)
        if not reply:
            return {"success": False, "message": f"Réponse {reply_id} introuvable"}

        post = await get_post(db, reply["post_id"])
        if not post:
            return {"success": False, "message": f"Post {reply['post_id']} introuvable"}

        if reply["status"] == "posted":
            return {"success": False, "message": "Cette réponse a déjà été postée"}

        # Mode simulation ?
        if simulate is None:
            sim_setting = await get_setting(db, "simulation_mode")
            simulate = sim_setting == "true"

        # Vérifier limite journalière
        max_daily = int(await get_setting(db, "max_replies_per_day") or 5)
        today_count = await get_today_reply_count(db)
        if today_count >= max_daily:
            msg = f"Limite journalière atteinte ({today_count}/{max_daily})"
            logger.warning(f"⛔ {msg}")
            return {"success": False, "message": msg}

        content = reply["content"]
        post_url = post["url"]

        # ── MODE SIMULATION ──
        if simulate:
            fake_id = f"sim_{reply_id}_{random.randint(1000, 9999)}"
            await mark_reply_posted(db, reply_id, fake_id)
            await update_post_status(db, post["id"], "replied")
            await log_action(db, "post_reply", post["id"],
                             f"[SIMULATION] comment_id={fake_id}")
            logger.info(f"🟡 [SIMULATION] Réponse {reply_id} marquée comme postée (pas réellement envoyée)")
            return {
                "success": True,
                "message": "[SIMULATION] Réponse simulée — aucun post réel",
                "comment_id": fake_id,
                "simulated": True,
            }

        # ── MODE RÉEL ──
        reddit = build_reddit_client()
        if not reddit:
            return {"success": False, "message": "Client Reddit non configuré"}

        # Vérifier qu'on est bien authentifié
        try:
            me = reddit.user.me()
            if me is None:
                return {"success": False, "message": "Reddit non authentifié — vérifier USERNAME/PASSWORD"}
        except Exception as e:
            return {"success": False, "message": f"Erreur auth Reddit : {e}"}

        # Délai aléatoire anti-détection
        min_d = int(await get_setting(db, "min_delay") or 45)
        max_d = int(await get_setting(db, "max_delay") or 180)
        delay = random.randint(min_d, max_d)
        logger.info(f"⏳ Délai aléatoire : {delay}s avant de poster…")
        await asyncio.sleep(delay)

        try:
            submission = reddit.submission(url=post_url)
            comment   = submission.reply(content)
            comment_id = comment.id

            await mark_reply_posted(db, reply_id, comment_id)
            await update_post_status(db, post["id"], "replied")
            await log_action(db, "post_reply", post["id"],
                             f"comment_id={comment_id}, url={post_url}")

            logger.info(f"✅ Réponse postée — comment ID: {comment_id}")
            return {
                "success": True,
                "message": f"Réponse postée avec succès (ID: {comment_id})",
                "comment_id": comment_id,
                "simulated": False,
            }

        except praw.exceptions.RedditAPIException as e:
            error_msg = str(e)
            await log_action(db, "error", post["id"], None, error_msg)
            logger.error(f"❌ Reddit API error : {error_msg}")

            # Gestion spécifique des erreurs communes
            if "RATELIMIT" in error_msg.upper():
                return {"success": False, "message": "Rate limit Reddit — réessayer dans quelques minutes"}
            elif "TOO_OLD" in error_msg.upper():
                return {"success": False, "message": "Post trop ancien pour recevoir des commentaires"}
            elif "THREAD_LOCKED" in error_msg.upper():
                return {"success": False, "message": "Thread verrouillé"}
            else:
                return {"success": False, "message": f"Erreur Reddit API : {error_msg}"}

        except Exception as e:
            error_msg = str(e)
            await log_action(db, "error", post["id"], None, error_msg)
            logger.error(f"❌ Erreur posting : {error_msg}")
            return {"success": False, "message": f"Erreur inattendue : {error_msg}"}


# ─── STATUT REDDIT ────────────────────────────────────────────────────────────

async def check_reddit_auth() -> dict:
    """Vérifie le statut d'authentification Reddit."""
    reddit = build_reddit_client()
    if not reddit:
        return {"authenticated": False, "username": None, "error": "Client non configuré"}
    try:
        me = reddit.user.me()
        if me:
            return {"authenticated": True, "username": str(me), "error": None}
        else:
            return {"authenticated": False, "username": None, "error": "Mode read-only (pas de credentials)"}
    except Exception as e:
        return {"authenticated": False, "username": None, "error": str(e)}

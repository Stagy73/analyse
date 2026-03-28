"""
scraper.py — Scraping Reddit via PRAW (API officielle)
Utilise l'API officielle Reddit pour respecter les rate limits.
PRAW gère automatiquement : OAuth2, rate limiting (60 req/min), backoff.
"""
import json
import asyncio
from datetime import datetime, timedelta, timezone
from loguru import logger
import praw
import praw.exceptions
from backend.database import get_db, upsert_post, log_action, get_setting, get_all_settings, update_post_classification


# ─── CLIENT PRAW ──────────────────────────────────────────────────────────────

def build_reddit_client(settings: dict = None) -> praw.Reddit | None:
    """Construit le client PRAW depuis les variables d'env ou settings DB."""
    import os
    from dotenv import load_dotenv
    load_dotenv("config/.env")

    client_id     = os.getenv("REDDIT_CLIENT_ID", "")
    client_secret = os.getenv("REDDIT_CLIENT_SECRET", "")
    user_agent    = os.getenv("REDDIT_USER_AGENT", "RedditBot/1.0")
    username      = os.getenv("REDDIT_USERNAME", "")
    password      = os.getenv("REDDIT_PASSWORD", "")

    if not client_id or client_id == "your_client_id":
        logger.warning("⚠️  REDDIT_CLIENT_ID non configuré — scraping désactivé")
        return None

    try:
        reddit = praw.Reddit(
            client_id=client_id,
            client_secret=client_secret,
            user_agent=user_agent,
            username=username if username else None,
            password=password if password else None,
            ratelimit_seconds=300,
        )
        # Test connexion
        _ = reddit.user.me()
        logger.info(f"✅ Reddit connecté en tant que : {username or 'read-only'}")
        return reddit
    except Exception as e:
        logger.warning(f"⚠️  Connexion Reddit échouée : {e}")
        # Mode read-only si pas de credentials
        try:
            reddit = praw.Reddit(
                client_id=client_id,
                client_secret=client_secret,
                user_agent=user_agent,
            )
            logger.info("✅ Reddit connecté en mode read-only")
            return reddit
        except Exception as e2:
            logger.error(f"❌ Impossible de créer le client Reddit : {e2}")
            return None


# ─── SCRAPER PRINCIPAL ────────────────────────────────────────────────────────

async def scrape_reddit(keywords: list[str] = None, max_age_hours: int = 24,
                        min_comments: int = 5, limit_per_keyword: int = 25,
                        blacklist: list[str] = None) -> dict:
    """
    Scrape Reddit pour les mots-clés donnés.
    Retourne un dict avec stats : {found, new, skipped, errors}
    """
    stats = {"found": 0, "new": 0, "skipped": 0, "errors": 0}
    blacklist = [s.lower() for s in (blacklist or [])]
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)

    async with get_db() as db:
        # Charger settings si pas de params
        if keywords is None:
            kw_raw = await get_setting(db, "keywords")
            keywords = json.loads(kw_raw) if kw_raw else ["casino", "no kyc"]
        if blacklist is None:
            bl_raw = await get_setting(db, "subreddit_blacklist")
            blacklist = json.loads(bl_raw) if bl_raw else []

        reddit = build_reddit_client()
        if not reddit:
            return {"error": "Client Reddit non configuré. Vérifier REDDIT_CLIENT_ID dans config/.env"}

        for keyword in keywords:
            logger.info(f"🔍 Scraping mot-clé : '{keyword}'")
            try:
                # Recherche Reddit Search (tous subreddits)
                submissions = reddit.subreddit("all").search(
                    keyword,
                    sort="new",
                    time_filter="day",
                    limit=limit_per_keyword,
                )

                for submission in submissions:
                    stats["found"] += 1

                    # Filtres
                    post_time = datetime.fromtimestamp(submission.created_utc, tz=timezone.utc)
                    if post_time < cutoff:
                        stats["skipped"] += 1
                        continue
                    if submission.num_comments < min_comments:
                        stats["skipped"] += 1
                        continue
                    if submission.subreddit.display_name.lower() in blacklist:
                        stats["skipped"] += 1
                        logger.debug(f"  Subreddit blacklisté : r/{submission.subreddit.display_name}")
                        continue
                    if submission.locked or submission.archived:
                        stats["skipped"] += 1
                        continue

                    # Préparer le post
                    post_data = {
                        "id":           submission.id,
                        "title":        submission.title[:500],
                        "body":         (submission.selftext or "")[:2000],
                        "subreddit":    submission.subreddit.display_name,
                        "url":          f"https://reddit.com{submission.permalink}",
                        "author":       str(submission.author) if submission.author else "[deleted]",
                        "score":        submission.score,
                        "num_comments": submission.num_comments,
                        "created_utc":  submission.created_utc,
                        "tags":         json.dumps([]),
                    }

                    is_new = await upsert_post(db, post_data)
                    if is_new:
                        stats["new"] += 1
                        await log_action(db, "scrape", submission.id, f"keyword={keyword}")
                        logger.info(f"  ✅ Nouveau post : [{submission.subreddit.display_name}] {submission.title[:60]}…")

                        # Classifier immédiatement
                        from backend.classifier import classify_post
                        intent, score, tags = classify_post(
                            submission.title, submission.selftext or "", keyword
                        )
                        await update_post_classification(db, submission.id, intent, score, tags)
                    else:
                        stats["skipped"] += 1

                # Délai poli entre mots-clés
                await asyncio.sleep(2)

            except praw.exceptions.RedditAPIException as e:
                stats["errors"] += 1
                logger.error(f"❌ Reddit API error pour '{keyword}': {e}")
                await log_action(db, "error", None, None, str(e))
                await asyncio.sleep(60)  # backoff

            except Exception as e:
                stats["errors"] += 1
                logger.error(f"❌ Erreur scraping '{keyword}': {e}")
                await log_action(db, "error", None, None, str(e))

    logger.info(f"📊 Scraping terminé : {stats}")
    return stats


# ─── SCRAPE POST UNIQUE ────────────────────────────────────────────────────────

async def scrape_single_post(post_url: str) -> dict | None:
    """Scrape un post Reddit unique depuis son URL."""
    async with get_db() as db:
        reddit = build_reddit_client()
        if not reddit:
            return None
        try:
            submission = reddit.submission(url=post_url)
            post_data = {
                "id":           submission.id,
                "title":        submission.title[:500],
                "body":         (submission.selftext or "")[:2000],
                "subreddit":    submission.subreddit.display_name,
                "url":          f"https://reddit.com{submission.permalink}",
                "author":       str(submission.author) if submission.author else "[deleted]",
                "score":        submission.score,
                "num_comments": submission.num_comments,
                "created_utc":  submission.created_utc,
                "tags":         json.dumps([]),
            }
            await upsert_post(db, post_data)
            from backend.classifier import classify_post
            intent, score, tags = classify_post(post_data["title"], post_data["body"], "")
            await update_post_classification(db, post_data["id"], intent, score, tags)
            return post_data
        except Exception as e:
            logger.error(f"scrape_single_post error: {e}")
            return None

"""
classifier.py — Détection d'intention et scoring des posts Reddit
Analyse le titre + body pour déterminer :
- intent : question / problem / recommendation / discussion
- opportunity_score : 0–100
- tags : liste de labels sémantiques
"""
import re
from loguru import logger


# ─── PATTERNS ─────────────────────────────────────────────────────────────────

INTENT_PATTERNS = {
    "question": [
        r"\?$", r"\bwhat\b", r"\bwhich\b", r"\bwhere\b", r"\bhow\b",
        r"\bwhy\b", r"\brecommend\b", r"\bsuggestion\b", r"\badvice\b",
        r"\bquel\b", r"\bcomment\b", r"\bpourquoi\b", r"\bconseil\b",
    ],
    "problem": [
        r"\bproblem\b", r"\bissue\b", r"\bbug\b", r"\bstuck\b", r"\bfail\b",
        r"\brefus\b", r"\bblock\b", r"\bscam\b", r"\bstol\b", r"\bhelp\b",
        r"\bproblème\b", r"\berreur\b", r"\bbloqué\b", r"\barnaqué\b",
        r"can't withdraw", r"won't let me", r"not working",
    ],
    "recommendation": [
        r"\bbest\b", r"\btop\b", r"\brated\b", r"\blegit\b", r"\btrusted\b",
        r"\breview\b", r"\bcompare\b", r"\bvs\b", r"\bmeilleur\b",
        r"\bfiable\b", r"\bavis\b",
    ],
    "discussion": [
        r"\bthink\b", r"\bopinion\b", r"\bdiscuss\b", r"\bshare\b",
        r"\bexperience\b", r"\bstory\b",
    ],
}

TAG_PATTERNS = {
    "KYC problem": [
        r"\bno.?kyc\b", r"\bkyc\b", r"\bverif\b", r"\bidentity\b",
        r"\bdocument\b", r"\bpassport\b", r"\bid.check\b",
    ],
    "Looking for casino": [
        r"\blooking for\b", r"\bneed a casino\b", r"\brecommend.*casino\b",
        r"\bbest casino\b", r"\btop casino\b", r"\bwhich casino\b",
        r"\bcherche.*casino\b", r"\bmeilleur.*casino\b",
    ],
    "Withdraw problem": [
        r"\bwithdraw\b", r"\bpayout\b", r"\bcashout\b", r"\bcash.out\b",
        r"\bretrait\b", r"\bpaiement\b", r"\bpas reçu\b",
    ],
    "Crypto question": [
        r"\bcrypto\b", r"\bbitcoin\b", r"\beth\b", r"\busdt\b",
        r"\bblockchain\b", r"\bwallet\b", r"\bdeposit crypto\b",
    ],
    "Bonus hunting": [
        r"\bbonus\b", r"\bfree.?spin\b", r"\bwelcome\b", r"\bpromo\b",
        r"\bno.?deposit\b", r"\bwager\b",
    ],
    "Casino safety": [
        r"\bscam\b", r"\blegit\b", r"\btrusted\b", r"\blicens\b",
        r"\bsafe\b", r"\brogue\b", r"\bfair\b",
    ],
}

# Subreddits à haute valeur pour notre niche
HIGH_VALUE_SUBREDDITS = {
    "gambling", "onlinegambling", "casinoadvice", "sportsbetting",
    "cryptocurrency", "defi", "ethfinance", "bitcoin",
    "personalfinance", "frugal",
}
LOW_VALUE_SUBREDDITS = {
    "askreddit", "memes", "funny", "gaming", "pics",
}


# ─── CLASSIFIEUR ──────────────────────────────────────────────────────────────

def _match_patterns(text: str, patterns: list[str]) -> bool:
    text_lower = text.lower()
    for p in patterns:
        if re.search(p, text_lower):
            return True
    return False


def classify_post(title: str, body: str, matched_keyword: str = "") -> tuple[str, int, list[str]]:
    """
    Retourne (intent, opportunity_score 0–100, tags[])
    """
    full_text = f"{title} {body}".strip()

    # 1. Intent
    intent = "discussion"
    for intent_name, patterns in INTENT_PATTERNS.items():
        if _match_patterns(full_text, patterns):
            intent = intent_name
            break

    # 2. Tags
    tags = []
    for tag, patterns in TAG_PATTERNS.items():
        if _match_patterns(full_text, patterns):
            tags.append(tag)

    # 3. Score
    score = 0

    # Intent value
    intent_scores = {"question": 35, "problem": 40, "recommendation": 30, "discussion": 10}
    score += intent_scores.get(intent, 10)

    # Tags bonus
    score += min(len(tags) * 10, 30)

    # Keyword match direct
    if matched_keyword and matched_keyword.lower() in full_text.lower():
        score += 10

    # Subreddit bonus/malus
    subreddit_match = re.search(r"r/(\w+)", full_text.lower())
    if subreddit_match:
        sr = subreddit_match.group(1)
        if sr in HIGH_VALUE_SUBREDDITS:
            score += 15
        elif sr in LOW_VALUE_SUBREDDITS:
            score -= 10

    # Plafond
    score = max(0, min(score, 100))

    logger.debug(f"classify: intent={intent}, score={score}, tags={tags}")
    return intent, score, tags


def score_label(score: int) -> str:
    if score >= 70:
        return "🔥 Haute"
    elif score >= 40:
        return "⚡ Moyenne"
    else:
        return "❄️ Faible"

"""
generator.py — Génération de réponses Reddit
Génère 3 variantes par post :
  - "clean"  : sans lien, naturelle, utile
  - "subtle" : avec lien discret
  - "expert" : longue, authoritative, avec contexte
Supporte : templates natifs + Claude API (optionnel)
"""
import os
import json
import random
import re
from loguru import logger
from backend.classifier import TAG_PATTERNS


# ─── TEMPLATES PAR INTENT / TAG ───────────────────────────────────────────────

TEMPLATES = {
    "KYC problem": {
        "clean": [
            """That's a frustrating situation — KYC requirements have gotten stricter across the board lately.

A few things that usually help:
- Make sure your documents are high-res (not a phone screenshot of a screenshot)
- Check that your address on file matches your ID exactly
- Some platforms take 3–5 business days even after submission

If they're still dragging their feet after a week, a chargeback dispute through your payment provider is a valid option. Have you tried reaching their live chat yet?""",

            """KYC delays are unfortunately super common right now. Regulators pushed a lot of platforms to tighten up their verification this year.

Quick things to check:
- Is your document still valid / not expired?
- Some sites require a utility bill dated within 90 days for address proof
- Try a different browser or clear cache before re-uploading

Most legit platforms resolve it within 72h once the docs are correctly submitted.""",
        ],
        "subtle": [
            """Yeah KYC verification has been a nightmare for a lot of people lately. The stricter regulations hit smaller platforms especially hard.

Some platforms actually don't require KYC at all for crypto withdrawals under certain thresholds — it depends heavily on their licensing jurisdiction. If you're just looking to play without the hassle, there are legitimate options built around that model.

In the meantime for your current issue: contact their support via email (not just chat) and explicitly reference the regulatory requirement timeline — that sometimes gets things moving faster.""",

            """Annoying but unfortunately standard now. A lot of players have been switching to crypto-native casinos for this exact reason — {LINK}

For your immediate situation though: document the entire process with timestamps and screenshots. If they're taking over 7 days with no communication, that's grounds for a formal complaint with their licensing authority (usually Malta MGA or Curaçao).""",
        ],
        "expert": [
            """KYC (Know Your Customer) delays are one of the biggest friction points in online gambling right now, and you're definitely not alone.

**Why this happens:**
Most platforms outsourced their KYC to third-party services (Jumio, Onfido, etc.) which have automated systems that can reject perfectly valid documents for minor reasons — lighting, angle, JPEG compression artifacts.

**Practical steps:**
1. Re-submit with a PDF scan rather than a photo if possible
2. Ensure your selfie (if required) is taken in natural light, no glasses
3. For address proof — a bank statement works better than a utility bill for most systems
4. Email support@[platform] directly with subject "KYC verification delay — account [username]" — tickets get prioritized over chat

**What the platform is legally required to do:**
Under most licensing frameworks (MGA, UKGC), they must complete verification within 72h of receiving complete documents, or they're in violation. Referencing this in your email often accelerates things significantly.

**If all else fails:**
Raise a dispute with their licensing authority. The MGA complaint form is here: https://www.mga.org.mt/player-support/complaints/

Hope this helps — what platform are you dealing with specifically?""",
        ],
    },

    "Looking for casino": {
        "clean": [
            """Depends a lot on what you're prioritizing — bonuses, game variety, withdrawal speed, or crypto support?

For crypto-friendly options with fast payouts, look for platforms licensed in Curaçao or Malta that specifically advertise "no KYC for crypto." Withdrawal speed is usually the best indicator of platform legitimacy — anything over 24h is a yellow flag.

What's your main game? Slots, table games, or live dealer?""",

            """Good timing to ask — the market has gotten a lot more competitive in the last year with a bunch of new platforms launching.

Key things I'd evaluate:
- Licensing (not all Curaçao licenses are equal — check if they're sub-licensed)
- RTP transparency (legit platforms publish game RTPs)  
- Withdrawal limits and processing time
- Crypto options if that matters to you

What region are you in? Some platforms are geo-restricted.""",
        ],
        "subtle": [
            """Lots of options depending on your criteria. I've been keeping track of which platforms have solid withdrawal records and fair terms — {LINK}

The main thing I look for: does the casino publish their license number AND let you verify it directly on the regulator's website? If they're cagey about that, skip it.

What's your deposit method — fiat or crypto?""",
        ],
        "expert": [
            """Great question — choosing the right platform in 2024 takes a bit more research than it used to. Here's the framework I use:

**Tier 1 indicators (non-negotiable):**
- Valid gambling license with verifiable license number (MGA > Curaçao > others)
- Published RTP for slot games (house edge transparency)
- Independent auditor (eCOGRA, iTech Labs, GLI)
- Clear withdrawal policy with no vague "processing" language

**Tier 2 (nice to have):**
- Crypto support (faster withdrawals, often no KYC for small amounts)
- Responsible gambling tools (deposit limits, self-exclusion)
- Live dealer lobby with multiple software providers
- 24/7 support with actual human agents

**Red flags to avoid:**
- Bonuses with wagering requirements over 40x
- "Pending" withdrawal periods longer than 48h
- No physical mailing address or only a PO box
- Reviews that are all 5-star with zero negative feedback

For crypto gamblers specifically, platforms that integrate blockchain-verifiable provably fair games are a step above — you can mathematically verify the outcome wasn't rigged.

What's your budget range and preferred games? Happy to narrow it down further.""",
        ],
    },

    "Withdraw problem": {
        "clean": [
            """Withdrawal delays are one of the most common issues and unfortunately most platforms have gotten worse about this, not better.

First thing to check: is there a pending verification or a document they've requested that you might have missed? Sometimes they send an email that ends up in spam.

Second: what's the withdrawal method? Crypto is almost always faster. Card withdrawals can take 3–7 business days even after the casino processes them.""",
        ],
        "subtle": [
            """Withdrawal issues are the #1 complaint I see in gambling communities. Usually it's one of three things: pending KYC, a bonus wagering requirement still active, or the platform is just slow/understaffed.

If you're dealing with this regularly, some platforms are genuinely better designed for fast crypto payouts — {LINK}

For your current situation: email them with a formal withdrawal request referencing your account ID and the date you submitted. Paper trail matters if you need to escalate.""",
        ],
        "expert": [
            """Withdrawal problems have a few distinct causes and each has a different fix:

**1. KYC hold:** Check your email (including spam) for any verification requests. Until KYC is approved, most platforms will hold all withdrawals. Fix: complete verification proactively.

**2. Bonus wagering lock:** If you claimed a bonus, there's usually a wagering requirement. Withdrawals are often blocked until it's cleared. Fix: check your account balance vs. "bonus balance" in settings.

**3. Payment processing delay:** Legitimate platforms process within 24h internally. After that it's your bank/payment provider. Fix: try requesting a crypto withdrawal instead — typically 1–4h.

**4. Platform is actually stalling (rare but happens):** Signs — they keep asking for the same documents, keep changing the story, chat agents give different answers. Fix: formal written complaint via email, then escalate to their licensing authority.

**Nuclear option:** If you're in the EU, a chargeback request for your deposits combined with a complaint to the licensing authority usually gets rapid attention.

Which of these scenarios sounds closest to yours?""",
        ],
    },

    "Crypto question": {
        "clean": [
            """Crypto deposits at casinos are usually pretty straightforward but there are a few things to watch out for.

Make sure you're sending to the right network — a lot of platforms support USDT on multiple chains (ERC-20, TRC-20, BEP-20) and sending to the wrong one can lose funds.

Also: always do a small test deposit first with any new platform, regardless of how legit they look.""",
        ],
        "subtle": [
            """Crypto gambling has come a long way — most decent platforms now support BTC, ETH, USDT and some even LTC or XRP.

The main advantage beyond privacy is speed: crypto withdrawals typically clear in under an hour vs. 3–5 days for cards. Some platforms built specifically around crypto payments also have more relaxed KYC policies — {LINK}

What coin are you looking to use?""",
        ],
        "expert": [
            """Crypto in online gambling has some specific nuances worth knowing:

**Deposits:**
- Most platforms require 1–6 blockchain confirmations before crediting
- BTC: 1 confirmation (~10 min), ETH: 12 confirmations (~3 min), USDT varies by chain
- Use TRC-20 USDT for cheapest fees, ETH for widest compatibility

**Withdrawals:**
- Crypto withdrawals bypass traditional banking rails, so limits are often higher and speed is faster
- Some platforms don't require KYC for crypto withdrawals under certain thresholds
- Watch for withdrawal minimums — some set them at 0.001 BTC which is significant

**Tax consideration (varies by country):**
- In most jurisdictions, gambling winnings in crypto are still taxable income
- Keep records of your deposit/withdrawal values in fiat at time of transaction

**Security:**
- Never share your wallet seed phrase with anyone, including "platform support"
- Verify the deposit address every time — clipboard malware exists

Anything specific you're trying to figure out?""",
        ],
    },

    "default": {
        "clean": [
            """Interesting question — happy to share what I know about this.

The landscape has changed a lot in the past year or two. There's a lot more variety in terms of platforms and options, but also more variation in quality.

What specifically are you trying to figure out? I can give more targeted info.""",

            """Good topic to bring up here. 

My experience: doing your own research matters a lot in this space because recommendations can be very biased (affiliate marketing is huge in gambling). Independent review sites with verified player complaints are usually more reliable than "top 10" lists.

What's the core thing you're trying to solve?""",
        ],
        "subtle": [
            """Worth doing some research before committing anywhere — {LINK}

The short version: prioritize withdrawal track record and licensing over bonus size. A big welcome bonus with terrible withdrawal terms is worse than no bonus at all.

What's your main concern — security, game selection, or payment options?""",
        ],
        "expert": [
            """This is a topic I've spent a fair amount of time researching, so happy to break it down.

The online gambling space is unfortunately full of both genuinely good options and platforms that look legitimate but have serious issues with payouts or fairness.

**The due diligence checklist I use:**
1. Verify the license independently (don't just trust what the site claims)
2. Check for recent complaints on Casinomeister, AskGamblers, or Reddit itself
3. Test customer support before depositing — ask a specific question and judge the response
4. Read the bonus T&C word for word — wagering requirements, game restrictions, max cashout
5. Look for RTP information on their slots

**Red flags that are often missed:**
- "Instant" withdrawals that actually have a 48–72h "pending" period
- Support that only operates Mon–Fri business hours
- No verifiable physical address

Happy to go deeper on any specific aspect of this.""",
        ],
    },
}


# ─── LINK INJECTION ───────────────────────────────────────────────────────────

def _inject_link(text: str, link: str, anchor: str = None) -> str:
    """Remplace {LINK} par le lien formaté, ou l'insère naturellement."""
    if "{LINK}" in text:
        display = anchor or link
        return text.replace("{LINK}", f"[this resource]({link})" if anchor is None else f"[{anchor}]({link})")
    return text


def _pick_template(intent: str, tags: list, variant: str) -> str:
    """Choisit le template le plus approprié."""
    # Chercher le tag le plus spécifique en premier
    for tag in tags:
        if tag in TEMPLATES and variant in TEMPLATES[tag]:
            options = TEMPLATES[tag][variant]
            return random.choice(options)

    # Fallback intent-based
    intent_map = {
        "question": "Looking for casino",
        "problem": "Withdraw problem",
    }
    cat = intent_map.get(intent, "default")
    if cat in TEMPLATES and variant in TEMPLATES[cat]:
        return random.choice(TEMPLATES[cat][variant])

    return random.choice(TEMPLATES["default"].get(variant, TEMPLATES["default"]["clean"]))


# ─── GÉNÉRATION PRINCIPALE ────────────────────────────────────────────────────

async def generate_replies(post: dict, affiliate_link: str = None, use_ai: bool = False) -> list[dict]:
    """
    Génère 3 variantes de réponse pour un post.
    Retourne: [{"variant": str, "content": str, "has_link": bool}]
    """
    title  = post.get("title", "")
    body   = post.get("body", "")
    intent = post.get("intent", "question")
    tags   = json.loads(post.get("tags", "[]")) if isinstance(post.get("tags"), str) else post.get("tags", [])

    logger.info(f"Génération réponses pour post {post['id']} — intent={intent}, tags={tags}")

    if use_ai and os.getenv("OPENAI_API_KEY"):
        try:
            variants = await _generate_with_ai(title, body, intent, tags, affiliate_link)
            if variants:
                return variants
        except Exception as e:
            logger.warning(f"AI generation failed, fallback to templates: {e}")

    # Templates
    clean_text  = _pick_template(intent, tags, "clean")
    subtle_text = _pick_template(intent, tags, "subtle")
    expert_text = _pick_template(intent, tags, "expert")

    if affiliate_link:
        subtle_text = _inject_link(subtle_text, affiliate_link, "some platforms I've reviewed")

    return [
        {"variant": "clean",  "content": clean_text,  "has_link": False},
        {"variant": "subtle", "content": subtle_text,  "has_link": bool(affiliate_link and "{LINK}" in _pick_template(intent, tags, "subtle"))},
        {"variant": "expert", "content": expert_text,  "has_link": False},
    ]


async def _generate_with_ai(title: str, body: str, intent: str, tags: list,
                             affiliate_link: str = None) -> list[dict] | None:
    """Génère via OpenAI API si disponible."""
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    system = """You are an experienced online casino and crypto gambling community member.
Write helpful, genuine Reddit comments that don't sound like marketing.
Style: conversational, specific, adds real value, human tone, no hype words.
Never start with "Great question!" or "As an AI". Be direct and useful."""

    link_instruction = f"\n\nVariant 2 should naturally mention: {affiliate_link}" if affiliate_link else ""

    prompt = f"""Reddit post:
Title: {title}
Body: {body[:500]}
Intent: {intent}, Tags: {', '.join(tags) or 'general'}

Generate 3 reply variants as JSON array:
[
  {{"variant": "clean", "content": "...", "has_link": false}},
  {{"variant": "subtle", "content": "...", "has_link": {str(bool(affiliate_link)).lower()}}},
  {{"variant": "expert", "content": "...", "has_link": false}}
]
{link_instruction}
Return ONLY the JSON array, no markdown."""

    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        max_tokens=1500,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    )

    text = response.choices[0].message.content.strip()
    # Strip markdown fences if any
    text = re.sub(r"```json|```", "", text).strip()
    return json.loads(text)

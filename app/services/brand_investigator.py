"""The brand engine (Engine 2): a private investigator for the agent's real estate career.

It starts the moment they sign in with Facebook and runs in the background while the sign-up
checks run. It looks them up (their Facebook Page, Instagram, website, a web search, their
brokerage's site, the state license lookup, YouTube, Zillow, Realtor.com), then writes their
brand kit straight onto My Brand. No brand form; nothing to type.

Rules this file keeps (docs/engines/engine-2-brain.md, sections 4-6):

* Facts that print on posts are never guessed: phone, license numbers, brokerage, the legal line.
  Each needs a source. Missing stays missing (and is asked for when they start a campaign).
* Style can be a judgement (colours, fonts, voice), and anything chosen rather than found is
  marked so the agent can confirm it.
* Their own logo leads; the local office, never the national mark alone; real Google Fonts only.
* Positive only: politics, rants and anything negative never shape the voice.
* Persona, not personal information: nothing about health, religion, politics, family or home.
* The agent's own edits always win and survive Research again.
"""

from __future__ import annotations

import html
import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.db.session import Event, SessionLocal, User

log = logging.getLogger("resmara.brand_investigator")

# What has to be in the kit before a campaign can be built. These print on every post, or are the
# account a campaign posts to, so a campaign waits until each one is entered - either found by the
# investigation or typed on My Brand. Everything else (website, markets, broker licence, logo,
# headshot, colours, fonts, voice) is optional: the agent can say they don't have it, and nothing
# asks again.
REQUIRED_FACTS = ("agent", "email", "phone", "license", "brokerage", "instagram")
# What a Facebook sign-up with no email on the account is given at registration
# (app/api/facebook_login.py). It cannot receive mail, so it never satisfies "email".
FACEBOOK_PLACEHOLDER_EMAIL_DOMAIN = "@facebook.resmara.invalid"
# Fields the build prints on posts: found with a source, or left empty. Never guessed.
POST_FACTS = ("phone", "license", "company", "brokerLicense")
# Fields the agent can edit; an edited field is never overwritten by Research again.
KIT_FIELDS = ("agent", "title", "phone", "email", "website", "license", "company", "brokerage", "brokerLicense",
              "market", "palette", "fonts", "voice", "voiceOfClient", "use", "avoid", "signoff",
              "logoUrl", "headshotUrl", "instagram", "ownTag")
PERSONAL_WORDS = re.compile(
    r"\b(wife|husband|son|daughter|kids?|children|grandkids?|church|faith|god|pray|prayer|cancer|"
    r"diagnos\w*|illness|politic\w*|democrat\w*|republican\w*|trump|biden|divorce\w*)\b", re.I)
GOOGLE_FONTS_SAFE = {
    "Playfair Display", "Jost", "Montserrat", "Lora", "Cormorant Garamond", "Inter", "Poppins",
    "Libre Baskerville", "Raleway", "Open Sans", "Lato", "Merriweather", "DM Serif Display",
    "DM Sans", "Nunito Sans", "Source Sans 3", "Roboto", "Work Sans", "Crimson Pro", "Marcellus",
    "Cinzel", "Josefin Sans", "Karla", "Manrope", "EB Garamond", "Prata", "Bodoni Moda", "Oswald",
    "Archivo", "Outfit", "Plus Jakarta Sans", "Space Grotesk", "Fraunces", "Spectral", "Mulish",
}

INVESTIGATOR_PROMPT = """You are a private investigator hired to learn everything about one real estate
agent's career, so a marketing studio can build their brand kit. USE WEB SEARCH. Look them up on:
their Facebook Page, their Instagram, their website, a Google search on their name and market, their
brokerage's site (the LOCAL office), the state real estate license lookup, YouTube, Zillow and
Realtor.com. Make sure every result is really them: match their name, photo, market and license.

AGENT: {agent}
FACEBOOK PAGE: {page}
PAGE CATEGORY: {category}
PAGE ABOUT: {about}
PAGE PHONE: {phone}
PAGE WEBSITE: {website}
PAGE ADDRESS: {address}
INSTAGRAM: {instagram}
THEIR WEBSITE TEXT (may be empty): {site_text}

RULES
- WHO YOU ARE LOOKING AT: first decide whether the footprint you found is really this real estate
  agent. Match the name, photo, market and website. If it belongs to someone else, or to a
  business that is not a real estate agent, set identity accordingly and leave every fact that
  prints on a post empty. Style may still be taken from their own business's site and socials.
- Facts that print on posts are NEVER guessed: phone, the agent's license number, the brokerage
  name, the broker's license number, the areas served. Give each only with the URL you found it
  on; the license number must come from the state license lookup when you can reach it. Unknown
  stays "".
- The brokerage is the local office the agent actually works at, never the national mark alone.
  Names that appear in these instructions are formatting examples, never answers: never report a
  brokerage, agent, market or license you did not find on a source for THIS person.
- A field is a value, not a comment. Put areas served as a short list of places only ("Redding,
  Shasta Lake and Anderson"). Never write a verdict, a caveat, a note or "not found" inside a
  field; if something could not be verified, say it once in note.
- Instagram is a handle only (@name), never a link.
- Their own logo first (a URL), then the brokerage lockup. Never put a brokerage logo in place of theirs.
- Colours: from their own website first, then their own graphics, then the brokerage's brand (hex).
- Fonts: a headline and a body font, both real Google Fonts, chosen to fit them.
- POSITIVE ONLY: skip politics, complaints, rants, arguments, anything angry, mocking, divisive or
  sarcastic, and innuendo. Look only for how they help people, what they're proud of, how they
  celebrate clients and their community. If most of what they post is negative or political, build
  the voice from their professional pages and listings only, warm and neutral.
- PERSONA, NOT PERSONAL: never mention family members, children, home life, health, religion or
  politics, even if public.

Return ONLY one JSON object with these keys:
identity ("same person" | "different person" | "not a real estate agent"), note (empty, or one
plain sentence saying what you could not verify), agent (their name as they market it), title
(e.g. "REALTOR®"), phone, phone_source, email,
website, license, license_source, company, company_source, brokerLicense, brokerLicense_source,
market (areas served, short), instagram, logoUrl, logo_source, headshotUrl, colors (array of hex,
up to 5, primary first), colors_from ("their website" | "their graphics" | "brokerage"),
fonts (array of 2 Google Font names: headline, body), voiceOfClient (80 to 120 words, plain words,
describing the agent the way a colleague would brief a copywriter: personality, what it's like to
work with them, the community and areas, their main clients, how they talk online, what to stay
away from), voice (one short line), use (3 to 5 phrases they really use), avoid (3 to 5 things to
avoid), signoff (their sign-off, or ""), sources (array of {{"title": short name, "url": url}} for
every place you looked that had something on them)."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _clean(value: Any, limit: int = 400) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _hex(value: Any) -> Optional[str]:
    v = str(value or "").strip()
    if re.fullmatch(r"#?[0-9a-fA-F]{6}", v):
        return ("#" + v.lstrip("#")).upper()
    return None


# Text that belongs in a note, never in a field. A model once typed "no verified real estate
# market found" into Markets you serve and a whole caution into Voice of the client, and the kit
# shipped it as if the agent had written it.
VERDICT_TEXT = re.compile(
    r"\b(verif\w*|unverified|not a real estate|no real estate|could ?n[o']?t find|could not find|"
    r"claim\w*|disclaimer|important (?:note|verification)|as an ai)\b", re.I)
# A license number is only a fact when it came from an official lookup, not a profile page.
LICENSE_SOURCE = re.compile(r"(\.gov\b|license|licens)", re.I)


def field_value(value: Any, limit: int = 400) -> str:
    """A field holds a value. Anything that reads like a judgement stays out of it."""
    v = _clean(value, limit)
    return "" if not v or VERDICT_TEXT.search(v) else v


def place_list(value: Any) -> str:
    """Areas served as places, not a sentence; a caveat after a semicolon is not a place."""
    v = _clean(value, 200)
    if not v:
        return ""
    head = re.split(r"[;|]", v)[0]
    if head and not VERDICT_TEXT.search(head):
        return _clean(head, 120)
    return ""


def handle(value: Any) -> str:
    """@name, not a link: the Instagram box shows a handle and the post writer expects one."""
    v = _clean(value, 200)
    m = re.search(r"instagram\.com/([A-Za-z0-9._]+)", v)
    if m:
        return m.group(1)
    v = v.lstrip("@").strip("/ ")
    return v if re.fullmatch(r"[A-Za-z0-9._]{1,40}", v) else ""


def scrub_verdict(text: str) -> tuple:
    """Drop sentences that judge the research instead of describing the agent. -> (kept, dropped)"""
    parts = re.split(r"(?<=[.!?])\s+", text or "")
    kept = [p for p in parts if p and not VERDICT_TEXT.search(p)]
    dropped = [p for p in parts if p and VERDICT_TEXT.search(p)]
    return " ".join(kept).strip(), " ".join(dropped).strip()


def scrub_personal(text: str) -> str:
    """Persona only: drop any sentence that names family, health, faith or politics."""
    parts = re.split(r"(?<=[.!?])\s+", text or "")
    return " ".join(p for p in parts if p and not PERSONAL_WORDS.search(p)).strip()


def legal_lines(kit: Dict[str, Any]) -> List[str]:
    """The closing line on every post: name, phone, license, brokerage, Equal Housing."""
    out = []
    who = " · ".join(x for x in [kit.get("agent"), kit.get("phone")] if x)
    if who:
        out.append(who)
    if kit.get("license"):
        out.append(f"License #{kit['license']}")
    company = kit.get("company") or kit.get("brokerage")
    if company:
        out.append(company + (f" · License #{kit['brokerLicense']}" if kit.get("brokerLicense") else ""))
    out.append("Equal Housing Opportunity")
    return out


def instagram_of(kit: Dict[str, Any]) -> str:
    """The Instagram account this kit posts to.

    A handle is what the post writer wants, and My Brand stores one in ``instagram``. A kit that only
    carries a profile link in ``brandLink`` (or a link pasted into the Instagram box) still counts, so
    an account connected before the handle was required is never asked for it again.
    """
    found = handle(kit.get("instagram"))
    if found:
        return found
    link = str(kit.get("brandLink") or "")
    return handle(link) if "instagram.com" in link.lower() else ""


def missing_post_facts(kit: Dict[str, Any]) -> List[str]:
    """What + Campaign asks for before building (section 6a).

    The required six are name, email, phone, license number, brokerage and Instagram: every one
    either prints on the post's contact line, is how a lead reaches the agent, or is an account the
    campaign posts to. A required fact the agent has marked as absent is still missing - there is no
    "I don't have a phone number" - while the optional fields (website, markets, broker licence) never
    appear here at all.
    """
    aliases = {"brokerage": ("company", "brokerage")}
    out = []
    for key in REQUIRED_FACTS:
        if key == "instagram":
            if not instagram_of(kit):
                out.append(key)
            continue
        value = next((kit.get(k) for k in aliases.get(key, (key,)) if kit.get(k)), None)
        text = str(value or "").strip()
        # A Facebook sign-up with no email on the account gets a placeholder address that cannot
        # receive anything: that is a missing email, not one to print on a listing page.
        if key == "email" and text.lower().endswith(FACEBOOK_PLACEHOLDER_EMAIL_DOMAIN):
            text = ""
        if not text:
            out.append(key)
    return out


# --------------------------------------------------------------------------- reading
async def site_text(url: str) -> str:
    """The text of their own website's home page, for the investigator to read."""
    url = (url or "").strip()
    if not url:
        return ""
    if not url.startswith("http"):
        url = "https://" + url
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True,
                                     headers={"User-Agent": "Mozilla/5.0 (Resmara brand research)"}) as client:
            r = await client.get(url)
        if r.status_code >= 400:
            return ""
        raw = r.text[:400_000]
    except Exception:  # noqa: BLE001 - an unreachable site is just one fewer source
        return ""
    raw = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw)
    head_colors = " ".join(sorted(set(re.findall(r"#[0-9a-fA-F]{6}\b", raw)))[:20])
    text = html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw))
    return _clean(text, 6000) + (f" COLOURS SEEN IN THE PAGE CODE: {head_colors}" if head_colors else "")


def meta_facts(db, user: User) -> Dict[str, Any]:
    """What the Meta connection already read off their Page (Engine 1 Part C hands it over)."""
    from app.services import meta_engine
    conn = meta_engine.connection_for(db, user.id)
    info = dict((conn.page_info if conn else None) or {})
    return {
        "agent": user.name or (conn.fb_user_name if conn else "") or "",
        "page": (conn.page_name if conn else "") or "",
        "category": info.get("category") or "",
        "about": info.get("about") or "",
        "phone": info.get("phone") or "",
        "website": info.get("website") or "",
        "address": info.get("single_line_address") or "",
        "instagram": (conn.ig_username if conn else "") or "",
        "page_picture": (conn.page_picture if conn else "") or "",
        "email": user.email if not getattr(user, "needs_email", False) else "",
    }


# --------------------------------------------------------------------------- the social audit
SOCIAL_AUDIT_SYSTEM = """You study one real estate agent's own recent social posts (images and captions) for a
marketing studio. Report only what you can see. POSITIVE ONLY: skip politics, complaints, rants, anything
negative, divisive or sarcastic. PERSONA, NOT PERSONAL: never mention family, children, health, religion or
politics. Reply with ONE JSON object:
{"posting": "how often and what they post about, one line", "best": "what gets the most response, one line",
 "voice": "how they write: tone, phrases they repeat, sign-off, emoji habits, one or two lines",
 "look": "their graphics and photo style: colours, lettering, layouts, one line",
 "own_logo": true|false, "hashtags": ["tags they repeat"], "signoff": "their sign-off or empty"}"""


async def social_posts(db, user: User, *, client=None) -> Dict[str, Any]:
    """The agent's own last 30 Instagram posts and recent Page posts, read with their own Meta
    connection (Engine 2, section 2: Facebook Page and Instagram come first). Empty when they only
    have a personal profile: Meta doesn't let apps read those."""
    from app.services import meta_engine
    conn = meta_engine.connection_for(db, user.id)
    out: Dict[str, Any] = {"instagram": [], "page": []}
    if conn is None:
        return out
    base = settings.graph_base
    owns = client is None
    client = client or httpx.AsyncClient(timeout=20)
    try:
        token = conn.page_access_token or conn.access_token or ""
        if conn.ig_user_id and token:
            try:
                r = await client.get(f"{base}/{conn.ig_user_id}/media", params={
                    "fields": "caption,media_type,media_url,thumbnail_url,timestamp,like_count,comments_count",
                    "limit": 30, "access_token": token})
                for m in (r.json() or {}).get("data") or []:
                    out["instagram"].append({"caption": _clean(m.get("caption"), 600),
                                             "image": m.get("thumbnail_url") or m.get("media_url") or "",
                                             "likes": m.get("like_count"), "comments": m.get("comments_count"),
                                             "at": m.get("timestamp")})
            except Exception:  # noqa: BLE001 - one source fewer
                pass
        if conn.page_id and conn.page_access_token:
            try:
                r = await client.get(f"{base}/{conn.page_id}/posts", params={
                    "fields": "message,created_time,full_picture", "limit": 25,
                    "access_token": conn.page_access_token})
                for m in (r.json() or {}).get("data") or []:
                    if m.get("message") or m.get("full_picture"):
                        out["page"].append({"caption": _clean(m.get("message"), 600),
                                            "image": m.get("full_picture") or "", "at": m.get("created_time")})
            except Exception:  # noqa: BLE001
                pass
    finally:
        if owns:
            await client.aclose()
    return out


async def social_audit(posts: Dict[str, Any]) -> Dict[str, Any]:
    """A vision AI studies their recent images and captions (the Boost "social audit")."""
    from app.services import llm
    items = (posts.get("instagram") or []) + (posts.get("page") or [])
    if not items or not llm.llm_available():
        return {}
    lines = []
    for i, m in enumerate(items[:40], 1):
        stats = ""
        if m.get("likes") is not None:
            stats = f" ({m.get('likes')} likes, {m.get('comments') or 0} comments)"
        lines.append(f"{i}. {m.get('at') or ''}{stats}: {scrub_personal(m.get('caption') or '')[:300]}")
    images = [m["image"] for m in items if m.get("image")][:8]
    try:
        text = await llm.chat_text(SOCIAL_AUDIT_SYSTEM, "THEIR RECENT POSTS:\n" + "\n".join(lines),
                                   model=settings.OPENAI_MODEL_VISION or settings.OPENAI_MODEL,
                                   images=images, max_completion_tokens=600, timeout=60.0)
        found = llm._json_object(text) or {}
    except Exception as exc:  # noqa: BLE001
        log.info("social audit failed: %s", exc)
        return {}
    return {k: (scrub_personal(str(v))[:400] if isinstance(v, str) else v) for k, v in found.items()
            if k in ("posting", "best", "voice", "look", "own_logo", "hashtags", "signoff")}


# --------------------------------------------------------------------------- building
def assemble(found: Dict[str, Any], facts: Dict[str, Any]) -> Dict[str, Any]:
    """The investigator's answer + Meta's facts -> the brand kit in My Brand's shape."""
    sources: List[List[str]] = []
    fact_sources: Dict[str, str] = {}

    # Whose record is this? If the search met someone else, or a business that is not a real estate
    # agent, none of that person's facts may become this kit's facts. Style may still come from
    # their own brand, so the colours, fonts and voice survive a wrong-identity search.
    identity = _clean(found.get("identity"), 40).lower()
    same_person = identity in ("", "same", "same person", "this agent")
    note = field_value(found.get("note"), 300)
    if not same_person:
        found = {k: v for k, v in found.items() if k in (
            "identity", "note", "colors", "colors_from", "fonts", "voice", "use", "avoid", "signoff",
            "logoUrl", "voiceOfClient", "sources", "headshotUrl", "title")}
        note = note or ("The footprint found belongs to another business, not a verified real estate "
                        "agent, so the facts that print on posts were left blank.")

    def fact(key: str, value: Any, source: Any) -> str:
        v = _clean(value, 160)
        src = _clean(source, 300)
        if key in POST_FACTS and v and not src:
            return ""  # a fact that prints on posts with no source is a guess: left empty
        if key in ("license", "brokerLicense") and v and not LICENSE_SOURCE.search(src):
            return ""  # a profile page is not a license lookup
        if v and src:
            fact_sources[key] = src
        return v

    kit: Dict[str, Any] = {}
    kit["identity"] = identity or "unknown"
    kit["agent"] = (field_value(found.get("agent"), 120) if same_person else "") or facts.get("agent") or ""
    kit["title"] = _clean(found.get("title"), 60)
    page_phone = facts.get("phone")
    kit["phone"] = fact("phone", found.get("phone") or page_phone,
                        found.get("phone_source") or ("Your Facebook Page" if page_phone else ""))
    kit["email"] = _clean(found.get("email"), 120) or facts.get("email") or ""
    kit["website"] = _clean(found.get("website"), 200) or facts.get("website") or ""
    kit["license"] = fact("license", found.get("license"), found.get("license_source"))
    kit["company"] = fact("company", found.get("company"), found.get("company_source"))
    kit["brokerage"] = kit["company"]  # My Brand's name for it
    kit["brokerLicense"] = fact("brokerLicense", found.get("brokerLicense"), found.get("brokerLicense_source"))
    kit["market"] = place_list(found.get("market"))
    kit["instagram"] = handle(found.get("instagram")) or handle(facts.get("instagram"))
    kit["logoUrl"] = _clean(found.get("logoUrl"), 500)
    kit["headshotUrl"] = _clean(found.get("headshotUrl"), 500) or facts.get("page_picture") or ""

    colors = [c for c in (_hex(x) for x in (found.get("colors") or [])) if c][:5]
    roles = ["Primary", "Accent", "Text", "Tint", "Page"]
    kit["palette"] = [[roles[i], c] for i, c in enumerate(colors)]
    fonts = [_clean(f, 60) for f in (found.get("fonts") or []) if _clean(f, 60)]
    fonts = [f for f in fonts if f in GOOGLE_FONTS_SAFE or re.fullmatch(r"[A-Za-z0-9 ]{3,40}", f)][:2]
    kit["fonts"] = fonts if len(fonts) == 2 else ["Playfair Display", "Jost"]

    raw_voice, dropped = scrub_verdict(_clean(found.get("voiceOfClient"), 1200))
    voc = scrub_personal(raw_voice)
    kit["voiceOfClient"] = voc
    kit["voice"] = field_value(scrub_personal(_clean(found.get("voice"), 200)), 200)
    kit["use"] = [_clean(x, 80) for x in (found.get("use") or [])[:12]
                  if _clean(x, 80) and not PERSONAL_WORDS.search(str(x)) and not VERDICT_TEXT.search(str(x))][:5]
    kit["avoid"] = [field_value(x, 80) for x in (found.get("avoid") or [])[:12]]
    kit["avoid"] = [x for x in kit["avoid"] if x][:5]
    kit["signoff"] = field_value(found.get("signoff"), 120)
    if dropped:
        note = note or _clean(dropped, 300)  # the caution the model wrote is a note, not the voice
    kit["theme"] = "Match my brand"
    kit["legal"] = legal_lines(kit)

    for s in found.get("sources") or []:
        if isinstance(s, dict) and s.get("title"):
            sources.append([_clean(s.get("title"), 60), _clean(s.get("url"), 200)])
    if facts.get("page"):
        sources.insert(0, ["Facebook Page", facts["page"]])
    if facts.get("instagram"):
        sources.insert(1, ["Instagram", "@" + facts["instagram"]])
    kit["sources"] = sources[:12]
    kit["factSources"] = fact_sources
    # Chosen rather than found: the agent confirms these on My Brand.
    kit["chosen"] = [k for k in ("palette", "fonts", "voiceOfClient", "voice") if kit.get(k)]
    if found.get("colors_from"):
        kit["coloursFrom"] = _clean(found.get("colors_from"), 40)
    if note:
        kit["note"] = note
    kit["missing"] = missing_post_facts(kit)
    return kit


def _blank(value: Any) -> bool:
    """Empty as the page sees it: nothing typed, an empty list, an empty dict, or None."""
    return value is None or (isinstance(value, str) and not value.strip()) or value in ([], {})


def merge(existing: Dict[str, Any], fresh: Dict[str, Any]) -> Dict[str, Any]:
    """The agent's changes always win and survive Research again."""
    existing = dict(existing or {})
    edited = set(existing.get("edited") or [])
    out = dict(existing)
    for k, v in fresh.items():
        if k in edited:
            continue
        # A blank from this run must not erase what an earlier run found. This is how My Brand's
        # Instagram / brand section came back empty while the system had already identified the
        # handle: the second investigation returned "" for it and overwrote the found value.
        if _blank(v) and not _blank(existing.get(k)):
            continue
        out[k] = v
    out["edited"] = sorted(edited)
    # One brokerage, two names for it: whichever the agent set wins for both.
    mine = existing.get("brokerage") if "brokerage" in edited else existing.get("company") if "company" in edited else None
    if mine:
        out["company"] = out["brokerage"] = mine
    out["legal"] = legal_lines(out)
    out["missing"] = missing_post_facts(out)
    return out


def fact_confidence(kit: Dict[str, Any], found: Dict[str, Any], facts: Dict[str, Any]) -> Dict[str, str]:
    """Engine 2, section 3: each fact is "confirmed" (two places agree, or the state license lookup),
    "found once", or "not found"."""
    out: Dict[str, str] = {}
    page_text = " ".join(str(facts.get(k) or "") for k in ("about", "phone", "website", "address")).lower()
    for key in ("phone", "license", "company", "brokerLicense", "email", "website"):
        value = str(kit.get(key) or "").strip()
        if not value:
            out[key] = "not found"
            continue
        src = str((kit.get("factSources") or {}).get(key) or "").lower()
        digits = re.sub(r"\D", "", value)
        on_page = bool(value.lower() in page_text or (digits and len(digits) >= 6 and digits in re.sub(r"\D", "", page_text)))
        lookup = key in ("license", "brokerLicense") and any(w in src for w in ("dre.ca.gov", "license", "licens", ".gov"))
        out[key] = "confirmed" if (lookup or (on_page and src and "facebook" not in src)) else "found once"
    return out


async def investigate(db, user: User) -> Dict[str, Any]:
    """Look the agent up and return their kit. Never raises for a missing source."""
    from app.services import llm
    facts = meta_facts(db, user)
    text = await site_text(facts.get("website") or "")
    audit = await social_audit(await social_posts(db, user))
    found: Dict[str, Any] = {}
    note = ""
    if llm.llm_available():
        prompt = INVESTIGATOR_PROMPT.format(
            agent=facts["agent"] or "unknown", page=facts["page"] or "none", category=facts["category"] or "",
            about=_clean(facts["about"], 800), phone=facts["phone"] or "", website=facts["website"] or "none",
            address=facts["address"] or "", instagram=("@" + facts["instagram"]) if facts["instagram"] else "none",
            site_text=_clean(text, 4000))
        if audit:
            prompt += ("\n\nTHEIR OWN RECENT POSTS, STUDIED (use this first for the voice, the sign-off, what they "
                       "post about and their look): " + json.dumps(audit)[:2500])
        try:
            reply = await llm.responses_text(prompt, model=settings.research_model, reasoning_effort="low",
                                             tools=[{"type": "web_search"}])
            found = llm._json_object(reply) or {}
        except Exception as exc:  # noqa: BLE001 - a failed search still leaves Meta's facts
            note = f"The web search didn't answer ({type(exc).__name__}); built from your Facebook Page."
    else:
        note = "Built from your Facebook Page; the web investigation runs once the AI is configured."
    kit = assemble(found if isinstance(found, dict) else {}, facts)
    if audit:
        # What their own posts show (section 2, "What it works out": posting habits and voice).
        kit["postingHabits"] = audit.get("posting") or ""
        kit["bestPosts"] = audit.get("best") or ""
        if audit.get("signoff") and not kit.get("signoff"):
            kit["signoff"] = _clean(audit["signoff"], 80)
        kit["socialAudit"] = {"look": audit.get("look") or "",
                              "own_logo": bool(audit.get("own_logo"))}
    kit["confidence"] = fact_confidence(kit, found if isinstance(found, dict) else {}, facts)
    d = _now()
    kit["researched"] = f"{d.day} {d.strftime('%b %Y')}"
    if note:
        kit["note"] = note
    return kit


async def build_for_user(user_id: int, *, reason: str = "signup") -> Dict[str, Any]:
    """Background job: investigate and save the kit on My Brand. Own session; never raises."""
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            return {}
        current = dict(user.brand or {})
        if not (current.get("build") or {}).get("finished") and not current.get("edited"):
            if getattr(user, "is_test", False):
                # The sample/demo account's kit is placeholder data, not the agent's typing. The
                # 1 Dec meeting named this as the thing that could mask other failures: the
                # pre-filled "Dustin Foster" brand kept coming back because the first
                # investigation treated every filled field as the agent's own edit. On a test
                # account those values are replaceable, so a real investigation overwrites them.
                current["edited"] = []
            else:
                # A kit the agent typed before the brand engine existed is theirs: every filled
                # field counts as their own edit, so the first investigation only fills what's empty.
                current["edited"] = [k for k in KIT_FIELDS if current.get(k) not in (None, "", [], {})]
        current["build"] = {"status": "running", "started": _now().isoformat(), "reason": reason}
        user.brand = current
        db.commit()
        _started = _now()
        try:
            kit = await investigate(db, user)
            merged = merge(user.brand or {}, kit)
            merged["build"] = {"status": "done", "finished": _now().isoformat(), "reason": reason,
                               "seconds": round((_now() - _started).total_seconds(), 1)}
            user.brand = merged
            db.add(Event(user_id=user.id, event_type="brand_built",
                         payload={"reason": reason, "missing": merged.get("missing"),
                                  "seconds": merged["build"]["seconds"],
                                  "sources": len(merged.get("sources") or [])}))
        except Exception as exc:  # noqa: BLE001
            log.warning("brand build failed for user %s: %s", user_id, exc)
            failed = dict(user.brand or {})
            failed["build"] = {"status": "failed", "finished": _now().isoformat(), "reason": reason,
                               "seconds": round((_now() - _started).total_seconds(), 1)}
            user.brand = failed
        db.commit()
        return dict(user.brand or {})
    finally:
        db.close()


# What the page says while the build runs. A flat "about a minute" was a guess; the honest number is
# what the last few builds actually took. Kept as a median so one slow build does not inflate it.
BRAND_BUILD_DEFAULT_SECONDS = 75


def typical_build_seconds(db=None, limit: int = 20) -> int:
    """The median duration of recent brand builds that finished, in seconds."""
    if db is None:
        return BRAND_BUILD_DEFAULT_SECONDS
    try:
        rows = (db.query(Event.payload)
                .filter(Event.event_type == "brand_built")
                .order_by(Event.id.desc()).limit(limit).all())
        seen = []
        for (payload,) in rows:
            p = payload if isinstance(payload, dict) else {}
            try:
                v = float(p.get("seconds") or 0)
            except (TypeError, ValueError):
                continue
            if 1 < v < 900:
                seen.append(v)
        if not seen:
            return BRAND_BUILD_DEFAULT_SECONDS
        seen.sort()
        mid = seen[len(seen) // 2]
        return max(20, int(round(mid)))
    except Exception:  # noqa: BLE001 - an estimate never breaks the page
        return BRAND_BUILD_DEFAULT_SECONDS


def build_status(user: User, db=None) -> Dict[str, Any]:
    brand = dict(user.brand or {})
    build: Dict[str, Any] = dict(brand.get("build") or {"status": "not_started"})
    if build.get("status") == "running":
        # How long is left, from the last builds rather than from hope: elapsed is measured from
        # this build's own start, and the total is the median of the finished ones.
        typical = typical_build_seconds(db)
        build["typical_seconds"] = typical
        try:
            started = datetime.fromisoformat(str(build.get("started") or ""))
            elapsed = (_now() - started).total_seconds()
            # Once it runs past the median it is "finishing up", never a countdown that goes negative.
            build["eta_seconds"] = max(0, int(round(typical - elapsed)))
            build["elapsed_seconds"] = max(0, int(round(elapsed)))
        except (TypeError, ValueError):
            build["eta_seconds"] = typical
    return {"build": build, "brand": brand,
            "missing": missing_post_facts(brand)}

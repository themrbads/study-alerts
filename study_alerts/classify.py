"""Turn raw items into Study objects and decide which subscribers each one fits.

Subscriber regions are "US", "UK" or "CA". A US subscriber may add a state, e.g. "US:TX",
to also get in-person User Interviews studies in that state; without one, those are skipped.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import datetime

MIN_PAY_USD = 5.0

US_STATES = {
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN",
    "IA", "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH",
    "NJ", "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT",
    "VT", "VA", "WA", "WV", "WI", "WY",
}
CA_PROVINCES = {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"}

# Abbreviations are case-sensitive so the pronoun "us" never counts as the US.
RE_US_ABBR = re.compile(r"(?<![A-Za-z])(US|USA|U\.S\.A?\.?)(?![A-Za-z])")
RE_US = re.compile(r"\b(united states|america|american|us-based|north america)\b", re.I)
RE_UK_ABBR = re.compile(r"(?<![A-Za-z])(UK|U\.K\.)(?![A-Za-z])")
RE_UK = re.compile(r"\b(united kingdom|great britain|britain|british|england|scotland|wales|london|europe|european)\b", re.I)
RE_CA = re.compile(
    r"\b(canada|canadian|north america|ontario|quebec|british columbia|alberta|manitoba|"
    r"nova scotia|toronto|vancouver|montreal|calgary|ottawa|edmonton)\b",
    re.I,
)
RE_GLOBAL = re.compile(r"\b(worldwide|world-wide|globally|international(ly)?|any country|all countries|anywhere)\b", re.I)
# Any other country named means the post is probably limited to it.
RE_OTHER = re.compile(
    r"\b(singapore|australia|new zealand|india|germany|france|netherlands|ireland|philippines|"
    r"malaysia|japan|korea|brazil|mexico|south africa|nigeria|pakistan|hong kong|italy|spain|"
    r"sweden|norway|denmark|finland|poland)\b",
    re.I,
)

RE_MONEY = re.compile(
    r"(?:(?:US|CA|C|A)?\$|£|€)\s?\d+(?:,\d{3})*(?:\.\d+)?(?:\s?(?:k|USD|CAD|GBP)\b)?"
    r"|\b\d+(?:,\d{3})*(?:\.\d+)?\s?(?:USD|CAD|GBP|dollars|pounds)\b",
    re.I,
)
RE_PAID_WORDS = re.compile(r"\b(gift ?cards?|compensat\w*|paid|payment|stipend|reimburs\w*|earn)\b", re.I)
RE_RAFFLE = re.compile(r"\b(raffle|draw|chance to win|giveaway|lottery|sweepstakes?)\b", re.I)
RE_EVERYONE = re.compile(r"\b(each|every|per|all) (participant|person|respondent|completion)\b|\bguaranteed\b", re.I)

ENGLISH_HINTS = {
    "the", "and", "you", "your", "for", "to", "of", "with", "we", "are", "in", "on", "looking",
    "people", "share", "who", "about", "study", "help", "how", "what", "a", "is", "here", "at",
    "see", "be", "or", "if", "this", "will", "our", "more", "get", "survey", "paid", "participants",
    "adults", "wanted", "needed", "research", "focus", "group", "earn",
}


@dataclass
class Study:
    key: str                 # stable id, e.g. "ui:472250" or "rd:1abcde"
    title: str
    url: str
    pay_text: str
    source: str
    duration: str = ""
    kind: str = ""
    location: str | None = None   # User Interviews in-person location; None for remote
    countries: set[str] = field(default_factory=set)   # US / UK / CA / GLOBAL / OTHER
    deadline: str | None = None
    snippet: str = ""
    links: list[str] = field(default_factory=list)   # direct survey / apply links, best first
    posted: int | None = None    # unix time the study was posted

    @property
    def stated(self) -> bool:
        return bool(self.countries)

    @property
    def in_person(self) -> bool:
        return bool(self.location) and self.location.lower() != "multiple locations"

    @property
    def title_key(self) -> str:
        return re.sub(r"[^a-z0-9]+", " ", self.title.lower()).strip()


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


def _is_english(text: str) -> bool:
    words = re.findall(r"[a-zA-Z']+", text.lower())
    hints = sum(w in ENGLISH_HINTS for w in words)
    return hints >= 2 or (hints >= 1 and len(words) < 15)


# Hosts that are the survey itself (not a panel sign-up page or a referral link).
RE_DIRECT_SURVEY = re.compile(
    r"(qualtrics\.|redcap|alchemer\.|surveygizmo\.|surveymonkey\.|docs\.google\.com/forms|forms\.gle|"
    r"jotform\.|questionpro\.|limesurvey\.|forms\.office\.com|forms\.cloud\.microsoft|decipherinc\.com|"
    r"voxco\.com|typeform\.com|smartsurvey\.co\.uk|onlinesurveys\.ac\.uk|sawtoothsoftware|surveyjs|"
    r"cognitoforms\.com|formstack\.com|surveyplanet\.com|zohopublic\.com/.*/form|pollfish\.com)",
    re.I,
)
# Links in Telegram posts that are never the survey: the channel's own guide, groups and chats.
RE_NOT_SURVEY = re.compile(r"^https?://([^/]*\.)?(t\.me|telegram\.(me|org)|telegra\.ph|wa\.me|whatsapp\.com|"
                           r"instagram\.com|facebook\.com|youtube\.com|youtu\.be|x\.com|twitter\.com)\b", re.I)
# Ads dressed up as surveys (loans, gift-card shops, crypto, betting).
RE_JUNK_HOST = re.compile(r"loan|giftcard|airdrop|crypto|casino|\bbet|forex|invest", re.I)
RE_SURVEY_POST = re.compile(r"\b(survey|study|studies|focus group|interview|research|questionnaire)\b", re.I)
RE_PROMO = re.compile(r"\b(vpn|airdrop|subscription|slots?|dm me|whatsapp|private group|testimon\w*|guide)\b", re.I)

RE_URL = re.compile(r"https?://[^\s)\]>\"'*<]+")


def extract_links(*texts: str, limit: int = 3) -> list[str]:
    """Non-Reddit links in the order they appear, deduped. Undoes Reddit's markdown escapes."""
    out: list[str] = []
    for text in texts:
        for m in RE_URL.finditer(text or ""):
            url = m.group(0).replace("\\", "").rstrip(".,;:!?")
            host = re.sub(r"^https?://", "", url).split("/")[0].lower()
            if any(h in host for h in ("reddit.com", "redd.it", "imgur.com")) or url in out:
                continue
            out.append(url)
    return out[:limit]


def _demarkdown(text: str) -> str:
    """Reddit markdown to plain text: [label](url) -> label, drop ** / __ and escapes."""
    text = re.sub(r"\[([^\]]*)\]\((https?://[^)]+)\)",
                  lambda m: m.group(1) if m.group(1) and m.group(1) != m.group(2) else "", text)
    text = re.sub(r"\*\*|__|\\(?=[_*\[\]()#>-])", "", text)
    text = re.sub(r"(^|\s)[*•-]\s+", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def _iso_to_unix(value: str | None) -> int | None:
    try:
        return int(datetime.fromisoformat(value).timestamp()) if value else None
    except ValueError:
        return None


def _snippet(text: str, n: int = 220) -> str:
    return text[:n] + ("…" if len(text) > n else "")


def detect_countries(text: str) -> set[str]:
    found: set[str] = set()
    if RE_US_ABBR.search(text) or RE_US.search(text):
        found.add("US")
    if RE_UK_ABBR.search(text) or RE_UK.search(text):
        found.add("UK")
    if RE_CA.search(text):
        found.add("CA")
    if RE_GLOBAL.search(text):
        found.add("GLOBAL")
    if RE_OTHER.search(text):
        found.add("OTHER")
    return found


def location_region(location: str | None) -> tuple[str | None, str | None]:
    """'Irvine, CA' -> ('US', 'CA'); 'Toronto, ON' -> ('CA', 'ON'); else (None, None)."""
    if not location:
        return None, None
    m = re.search(r",\s*([A-Z]{2})\b", location)
    if m:
        code = m.group(1)
        if code in US_STATES:
            return "US", code
        if code in CA_PROVINCES:
            return "CA", code
        return None, None
    c = detect_countries(location) - {"GLOBAL", "OTHER"}
    return (next(iter(c)), None) if len(c) == 1 else (None, None)


def pay_from_text(text: str) -> str | None:
    """The first money amount in the text, or None. Raffle-only posts return None."""
    m = RE_MONEY.search(text)
    if m:
        window = text[max(0, m.start() - 80): m.end() + 80]
        if RE_RAFFLE.search(window) and not RE_EVERYONE.search(window):
            return None
        return m.group(0).strip()
    if RE_PAID_WORDS.search(text) and not RE_RAFFLE.search(text):
        return "Paid (amount in post)"
    return None


def from_user_interviews(raw: dict) -> Study | None:
    a = raw.get("attributes") or {}
    if a.get("noIncentive") or a.get("isPrivate"):
        return None
    title = (a.get("publicTitle") or "").strip()
    desc = _clean(a.get("publicDescription") or "")
    if not title or not _is_english(f"{title} {desc[:400]}"):
        return None
    try:
        pay = float(a.get("participantCompensationAmount") or 0)
    except (TypeError, ValueError):
        pay = 0.0
    pay_text = f"${pay:,.0f}" if pay == int(pay) else f"${pay:,.2f}"
    code = a.get("accessCode")
    if (a.get("compensationCurrency") or "USD") != "USD" or pay < MIN_PAY_USD or not code:
        return None
    return Study(
        key=f"ui:{raw['id']}",
        title=title,
        url=f"https://www.userinterviews.com/projects/{code}/apply",
        pay_text=pay_text,
        source="User Interviews",
        duration=(a.get("estimatedTime") or "").strip(),
        kind=(a.get("studyTypeName") or "").strip(),
        location=a.get("locationShortString"),
        countries=detect_countries(f"{title} {desc}"),
        deadline=a.get("applicationDeadlineAt"),
        snippet=_snippet(desc),
        posted=_iso_to_unix(raw.get("_posted_at")),
    )


def from_reddit(raw: dict) -> Study | None:
    if raw.get("removed_by_category") or raw.get("stickied") or raw.get("over_18"):
        return None
    title = _clean(raw.get("title") or "")
    body = _clean(raw.get("selftext") or "")
    if body in ("[removed]", "[deleted]"):
        body = ""
    text = f"{title} {body}"
    if not title or not _is_english(text[:600]):
        return None
    pay = pay_from_text(text)
    if not pay:
        return None
    sub = raw.get("subreddit") or ""
    outbound = raw.get("url_overridden_by_dest") or (raw.get("url") if not raw.get("is_self") else "")
    in_person = bool(re.search(r"\bin[- ]person\b", text, re.I))
    # Only posts that link straight to a survey form; panel sign-ups and referral links are dropped.
    links = [u for u in extract_links(outbound or "", raw.get("selftext") or "", limit=10) if RE_DIRECT_SURVEY.search(u)]
    if not links:
        return None
    return Study(
        key=f"rd:{raw['id']}",
        title=title,
        url=f"https://www.reddit.com{raw.get('permalink') or ''}",
        pay_text=pay,
        source=f"r/{sub}",
        kind="In person, check the location" if in_person else "",
        countries=detect_countries(text),
        snippet=_snippet(_demarkdown(body)),
        posted=int(raw["created_utc"]) if raw.get("created_utc") else None,
        links=links[:3],
    )


def from_telegram(raw: dict) -> Study | None:
    """Posts like 'NEW SURVEY USA $25 / CLICK HERE' from public survey channels."""
    text = raw.get("text") or ""
    head = " ".join(text.strip().splitlines()[:3])
    if not RE_SURVEY_POST.search(head):
        return None
    links = [u for u in raw.get("urls") or [] if u.startswith("http") and not RE_NOT_SURVEY.match(u)
             and not RE_JUNK_HOST.search(u.split("/")[2] if u.count("/") >= 2 else u)]
    links = list(dict.fromkeys(links))
    if not links:
        return None
    countries = detect_countries(head) - {"GLOBAL"}
    if not countries:
        return None                      # these channels always name the country; skip if not
    pay = pay_from_text(head) or pay_from_text(text)
    if not pay:
        return None
    first = " ".join(text.strip().splitlines()[:1]).strip()
    # The rest of the post is mostly the channel's own promo; keep only lines about the study.
    notes = [ln.strip() for ln in text.splitlines()[1:]
             if ln.strip() and not RE_PROMO.search(ln) and not RE_URL.search(ln)
             and not re.fullmatch(r"(click here|👇+|⬇️+)", ln.strip(), re.I)]
    return Study(
        key=f"tg:{raw['id']}",
        title=first[:150] or "New survey",
        url=links[0],
        pay_text=pay,
        source=f"@{raw.get('channel')}",
        countries=countries,
        snippet=_snippet(" ".join(notes), 160),
        posted=raw.get("date"),
        links=links[:3],
    )


def parse(item: dict) -> Study | None:
    if item["source"] == "user_interviews":
        return from_user_interviews(item["raw"])
    if item["source"] == "reddit":
        return from_reddit(item["raw"])
    if item["source"] == "telegram":
        return from_telegram(item["raw"])
    return None


def fits(study: Study, region: str) -> bool:
    """Whether a subscriber with region 'US', 'US:TX', 'UK' or 'CA' should get this study."""
    country, _, state = region.upper().partition(":")
    if study.in_person:
        loc_country, loc_state = location_region(study.location)
        return loc_country == country and bool(state) and loc_state == state
    if country in study.countries or "GLOBAL" in study.countries:
        return True
    if not study.stated:
        # No country named: these sources are mostly US, so send to the US only.
        return country == "US"
    return False


def eligibility_line(study: Study) -> str:
    if study.in_person:
        return f"In person: {study.location}"
    if not study.stated:
        return "Country not stated (mostly US). The screener will check."
    if "GLOBAL" in study.countries:
        return "Open internationally."
    names = {"US": "US", "UK": "UK/Europe", "CA": "Canada"}
    listed = ", ".join(names[c] for c in ("US", "UK", "CA") if c in study.countries)
    return f"Mentions {listed}."

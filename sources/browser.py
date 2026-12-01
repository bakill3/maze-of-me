"""Local browser history (Chrome, Edge, Brave, Firefox), boiled down to a small summary.

Opt-in: set BROWSER_HISTORY=true in .env. Nothing leaves this machine, and even
locally we never store full URLs: only domains, YouTube video titles, search
phrases and a few counts. Anything touching sensitive topics (adult content,
health, self-harm, sexuality, religion, money, legal trouble) or containing an
email address or phone number is dropped before it's stored.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import sqlite3
import tempfile
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from utils.logs import describe

log = logging.getLogger(__name__)

DEFAULT_ENABLED = False  # browser history is personal: off unless the player turns it on
DAYS = 30
TOP_SITES = 15
TOP_VIDEOS = 20
MAX_SEARCHES = 25
MAX_NIGHT_SEARCHES = 8
NIGHT_HOURS = range(0, 5)  # 00:00 to 04:59 local time
REWATCH_GAP = timedelta(minutes=10)  # reloads of the same video within this gap count once

# Chromium browsers keep one History file per profile under these folders (inside %LOCALAPPDATA%).
CHROMIUM_VENDORS = {
    "Chrome": Path("Google") / "Chrome" / "User Data",
    "Edge": Path("Microsoft") / "Edge" / "User Data",
    "Brave": Path("BraveSoftware") / "Brave-Browser" / "User Data",
}
CHROMIUM_EPOCH = datetime(1601, 1, 1, tzinfo=UTC)

# --- Sensitive-topic filter -------------------------------------------------------------
# Domains containing any of these fragments are dropped.
SENSITIVE_DOMAIN_PARTS = [
    # adult
    "porn", "xvideos", "xhamster", "xnxx", "redtube", "youporn", "onlyfans", "chaturbate", "stripchat",
    "brazzers", "spankbang", "hentai", "rule34", "fansly", "livejasmin", "camsoda", "erome",
    # dating / sexuality
    "grindr", "tinder", "bumble", "okcupid", "badoo", "match.com", "hinge.co",
    # health
    "webmd", "mayoclinic", "healthline", "drugs.com", "nhs.uk", "medlineplus", "psychologytoday",
    "betterhelp", "talkspace", "sns24", "cuf.pt", "lusiadas",
    # money
    "bank", "banco", "paypal", "revolut", "wise.com", "klarna", "creditkarma", "santander", "millenniumbcp",
    "cgd.pt", "caixa", "montepio", "novobanco", "activobank", "moey", "bpi.pt", "unicre", "cofidis",
    "coinbase", "binance", "kraken", "portaldasfinancas", "irs.gov", "hmrc",
    # legal
    "citius", "lawyer", "attorney",
    # religion
    "jw.org", "biblegateway", "quran", "churchofjesuschrist",
]

# Words (and word stems) that make a title, search or domain sensitive. Matched at the start
# of a word, so "sex" catches "sexual" but not "Essex".
SENSITIVE_WORDS = [
    # adult
    "porn", "nsfw", "nude", "nudes", "naked", "sex", "escort", "hentai", "fetish", "erotic", "camgirl",
    "onlyfans", "boobs", "horny",
    # health / medical
    "symptom", "diagnos", "disease", "cancer", "tumor", "tumour", "diabet", "herpes", "chlamydia", "pregnan",
    "abortion", "miscarriage", "therap", "psychiatr", "psycholog", "depress", "anxiety", "panic attack",
    "autis", "bipolar", "schizo", "eating disorder", "anorexi", "bulimi", "medication", "prescription",
    "pharmac", "antidepress", "sertraline", "prozac", "xanax", "ritalin", "rehab", "addict", "overdose",
    "clinic", "hospital", "chemo", "insulin", "infection", "pain in", "doença", "doenca", "sintoma", "médico",
    "medico", "farmácia", "farmacia", "ansiedade", "depressão", "depressao", "gravidez", "grávida", "gravida",
    # grief
    "funeral", "memorial service", "cemetery", "burial", "obituar", "velório", "velorio",
    "dentist", "doctor appointment", "doctor's appointment", "consulta médica", "consulta medica",
    # self-harm
    "suicid", "self harm", "self-harm", "selfharm", "kill myself", "end my life", "want to die", "cutting",
    "suicídio", "automutila",
    # sexuality / dating
    "lesbian", "bisexual", "transgender", "queer", "lgbt", "coming out", "dating", "grindr", "tinder",
    # religion
    "church", "mosque", "synagogue", "bible", "quran", "koran", "torah", "religio", "islam", "muslim",
    "christian", "catholic", "jesus", "allah", "atheis", "hindu", "buddhis", "jewish", "mormon", "jehovah",
    "igreja", "católic", "catolic",
    # money
    "bank", "banco", "loan", "debt", "mortgage", "credit card", "credit score", "overdraft", "salary",
    "payday", "tax return", "invoice", "paypal", "revolut", "bitcoin", "dívida", "divida", "empréstimo",
    "emprestimo", "crédito", "credito", "salário", "salario", "finanças", "financas",
    # legal
    "lawyer", "attorney", "lawsuit", "arrest", "criminal record", "police report", "divorce", "custody",
    "advogado", "tribunal", "processo judicial", "divórcio", "divorcio", "polícia", "policia",
]
# Short words that would cause false alarms as stems ("stdout"), so they must match whole.
# A following ":" doesn't count as a word end either, so C++'s "std::vector" stays allowed.
SENSITIVE_WHOLE_WORDS = [
    "xxx", "milf", "std", "stds", "hiv", "aids", "ocd", "ptsd", "adhd", "rash", "lump", "gay", "pray",
    "prayer", "prayers", "deus", "crypto", "irs", "court", "courts", "bail", "dui", "sued", "multa", "multas",
]
_WORDS_RE = re.compile(
    r"(?<!\w)(?:(?:" + "|".join(re.escape(w) for w in SENSITIVE_WORDS) + r")"
    r"|(?:" + "|".join(re.escape(w) for w in SENSITIVE_WHOLE_WORDS) + r")(?![\w:]))",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(r"\+?\d[\d\s().-]{7,}\d")


def enabled() -> bool:
    """Read BROWSER_HISTORY each time, so tests (and the player) can flip it without a restart."""
    value = os.getenv("BROWSER_HISTORY")
    if value is None:
        return DEFAULT_ENABLED
    return value.strip().lower() in {"1", "true", "yes", "on"}


def is_sensitive(text: str) -> bool:
    """True if a domain, title or search touches a topic we promised never to keep."""
    if not text:
        return False
    low = text.lower()
    if _EMAIL_RE.search(low):
        return True
    # 9+ digits in a row (spaces and dashes allowed) looks like a phone number; dates only have 8.
    if any(sum(c.isdigit() for c in m.group()) >= 9 for m in _PHONE_RE.finditer(low)):
        return True
    if any(part in low for part in SENSITIVE_DOMAIN_PARTS):
        return True
    return bool(_WORDS_RE.search(low))


# --- Finding and reading the databases -----------------------------------------------------
def find_databases() -> list[tuple[str, Path]]:
    """Every history database on this machine, as ("chromium" | "firefox", path)."""
    found: list[tuple[str, Path]] = []
    local = os.getenv("LOCALAPPDATA")
    if local:
        for rel in CHROMIUM_VENDORS.values():
            root = Path(local) / rel
            if not root.is_dir():
                continue
            for profile in [root / "Default", *sorted(root.glob("Profile *"))]:
                if (profile / "History").is_file():
                    found.append(("chromium", profile / "History"))
    roaming = os.getenv("APPDATA")
    if roaming:
        for db in sorted((Path(roaming) / "Mozilla" / "Firefox" / "Profiles").glob("*/places.sqlite")):
            found.append(("firefox", db))
    return found


def _query(db: Path, sql: str, params: tuple) -> list[tuple]:
    """Run a query against a copy of the database (the original is locked while the browser runs)."""
    with tempfile.TemporaryDirectory(prefix="mazeofme-") as tmp:
        copy = Path(tmp) / db.name
        shutil.copy2(db, copy)
        # Recent visits may still sit in the write-ahead log, so bring it along when present.
        for suffix in ("-wal", "-journal"):
            side = db.with_name(db.name + suffix)
            if side.is_file():
                shutil.copy2(side, copy.with_name(copy.name + suffix))
        try:
            conn = sqlite3.connect(f"{copy.as_uri()}?mode=ro", uri=True)
            try:
                return conn.execute(sql, params).fetchall()
            finally:
                conn.close()
        except sqlite3.OperationalError:
            # A WAL database can refuse read-only mode; it's our private copy, so open it normally.
            conn = sqlite3.connect(copy)
            try:
                return conn.execute(sql, params).fetchall()
            finally:
                conn.close()


def read_chromium(db: Path, since: datetime) -> list[tuple[str, str, datetime]]:
    """(url, title, local time) for every visit since `since`. Chromium counts microseconds from 1601."""
    start = int((since - CHROMIUM_EPOCH).total_seconds() * 1_000_000)
    rows = _query(db, "SELECT urls.url, urls.title, visits.visit_time FROM visits "
                      "JOIN urls ON visits.url = urls.id WHERE visits.visit_time >= ?", (start,))
    return [(url or "", title or "", (CHROMIUM_EPOCH + timedelta(microseconds=ts)).astimezone())
            for url, title, ts in rows if ts]


def read_firefox(db: Path, since: datetime) -> list[tuple[str, str, datetime]]:
    """Same as read_chromium, for Firefox (microseconds since the Unix epoch)."""
    start = int(since.timestamp() * 1_000_000)
    rows = _query(db, "SELECT p.url, p.title, v.visit_date FROM moz_historyvisits v "
                      "JOIN moz_places p ON v.place_id = p.id WHERE v.visit_date >= ?", (start,))
    return [(url or "", title or "", datetime.fromtimestamp(ts / 1_000_000, UTC).astimezone())
            for url, title, ts in rows if ts]


# --- Turning visits into a summary -------------------------------------------------------
def _domain(host: str) -> str:
    host = (host or "").lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def _search_query(host: str, path: str, query: dict[str, list[str]]) -> str:
    """The search phrase if this is a Google, Bing or DuckDuckGo search page, else ""."""
    is_search = (
        (re.match(r"^(www\.)?google\.[a-z.]+$", host) and path == "/search")
        or (host.endswith("bing.com") and path == "/search")
        or (host.endswith("duckduckgo.com") and path in ("/", ""))
    )
    if not is_search:
        return ""
    return " ".join((query.get("q") or [""])[0].split())


def _video_title(title: str) -> str:
    title = re.sub(r"^\(\d+\)\s*", "", title.strip())  # "(3) Title" = unread notifications
    return re.sub(r"\s*-\s*YouTube$", "", title).strip()


def summarize(visits: Iterable[tuple[str, str, datetime]], now: datetime | None = None) -> dict:
    """Boil raw visits (url, title, local time) down to the compact, filtered summary we store."""
    sites: Counter[str] = Counter()
    hours: Counter[int] = Counter()
    video_counts: Counter[str] = Counter()
    video_titles: dict[str, str] = {}
    video_last: dict[str, datetime] = {}
    searches: list[tuple[datetime, str]] = []
    total = 0

    for url, title, when in sorted(visits, key=lambda v: v[2]):
        try:
            parts = urlsplit(url)
        except ValueError:
            continue
        if parts.scheme not in ("http", "https") or not parts.hostname:
            continue
        host = parts.hostname.lower()
        domain = _domain(host)
        total += 1
        hours[when.hour] += 1
        if "." in domain and not re.fullmatch(r"[\d.]+", domain) and not is_sensitive(domain):
            sites[domain] += 1

        query = parse_qs(parts.query)
        phrase = _search_query(host, parts.path, query)
        if phrase and not is_sensitive(phrase):
            searches.append((when, phrase))

        if domain in ("youtube.com", "m.youtube.com") and parts.path == "/watch":
            vid = (query.get("v") or [""])[0]
            name = _video_title(title)
            if not vid:
                continue
            if name:
                video_titles[vid] = name
            last = video_last.get(vid)
            if last is None or when - last > REWATCH_GAP:
                video_counts[vid] += 1
            video_last[vid] = when

    newest_first: list[str] = []
    seen: set[str] = set()
    for _when, phrase in sorted(searches, key=lambda s: s[0], reverse=True):
        if phrase.lower() not in seen:
            seen.add(phrase.lower())
            newest_first.append(phrase)

    night_searches: list[str] = []
    for when, phrase in sorted(searches, key=lambda s: s[0], reverse=True):
        if when.hour in NIGHT_HOURS and phrase.lower() not in {x.lower() for x in night_searches}:
            night_searches.append(phrase)

    watched: Counter[str] = Counter()
    for vid, count in video_counts.items():
        name = video_titles.get(vid, "")
        if name and name.lower() != "youtube" and not is_sensitive(name):
            watched[name] += count

    night = sum(n for h, n in hours.items() if h in NIGHT_HOURS)
    return {
        "top_sites": [{"domain": d, "visits": n} for d, n in sites.most_common(TOP_SITES)],
        "youtube_watched": [{"title": t, "count": n} for t, n in watched.most_common(TOP_VIDEOS)],
        "searches": newest_first[:MAX_SEARCHES],
        "night_searches": night_searches[:MAX_NIGHT_SEARCHES],
        "night_share": round(night / total, 3) if total else 0.0,
        "busiest_hour": hours.most_common(1)[0][0] if hours else None,
        "total_visits": total,
        "fetched_at": (now or datetime.now(UTC)).isoformat(),
    }


def collect(now: datetime | None = None) -> dict:
    """Read every browser's last 30 days and summarise. Returns {} if there's nothing (or it fails)."""
    now = now or datetime.now(UTC)
    since = now - timedelta(days=DAYS)
    visits: list[tuple[str, str, datetime]] = []
    try:
        databases = find_databases()
    except OSError as exc:
        log.warning("Couldn't look for browser history: %s", describe(exc))
        return {}
    for kind, db in databases:
        reader = read_chromium if kind == "chromium" else read_firefox
        try:
            visits += reader(db, since)
        except (OSError, sqlite3.Error) as exc:
            log.warning("Couldn't read %s history at %s: %s", kind, db.parent.name, describe(exc))
    if not visits:
        return {}
    try:
        return summarize(visits, now)
    except Exception as exc:  # noqa: BLE001 - odd data must never break the game
        log.warning("Couldn't summarise browser history: %s", describe(exc))
        return {}

import concurrent.futures
import email.utils
import hashlib
import re
import threading
import time
from datetime import datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from config import TAVILY_API_KEY
from schemas import SourceRecord
from core.time import JAKARTA_TZ, jakarta_now

client = None
_WEB_AGENT_LOCK = threading.RLock()
_SOURCE_REGISTRY = {}
_SEARCH_CACHE: dict[str, dict] = {}
_SEARCH_METRICS = {
    "api_calls": 0,
    "cache_hits": 0,
    "total_queries": 0,
}
_LAST_SEARCH_TRACE: dict[str, int] = {
    "raw_count": 0,
    "dropped_future": 0,
    "dropped_stale": 0,
    "dropped_advertorial": 0,
    "dropped_syndicated": 0,
    "kept_count": 0,
}
SEARCH_CACHE_TTL_SECONDS = 1800  # 30 minutes
MAX_SEARCH_CACHE_ENTRIES = 200

DEFAULT_DOMAIN_DENYLIST = [
    "tiktok.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "facebook.com",
    "threads.net",
    "youtube.com",
    "reddit.com",
    "medium.com",
    "kompasiana.com",
    "wordpress.com",
    "blogspot.com",
    "quora.com",
    "pinterest.com",
    "t.me",
    "telegram.me",
    "wikipedia.org",
    "scribd.com",
]


def is_domain_allowed(url: str, denylist: list[str] = None) -> bool:
    """Filter out social media and low-credibility platforms."""
    if not url:
        return True
    try:
        domain = urlparse(url).netloc.lower()
        if not domain:
            return True
        deny = denylist if denylist is not None else DEFAULT_DOMAIN_DENYLIST
        for blocked in deny:
            if domain == blocked or domain.endswith("." + blocked):
                return False
        return True
    except Exception:
        return True


TRUSTED_FINANCIAL_DOMAINS = [
    "idx.co.id",
    "bi.go.id",
    "ojk.go.id",
    "kemenkeu.go.id",
    "bps.go.id",
    "esdm.go.id",
    "bisnis.com",
    "kontan.co.id",
    "cnbcindonesia.com",
    "idnfinancials.com",
    "investor.id",
    "katadata.co.id",
    "bloombergtechnoz.com",
    "emitennews.com",
    "bareksa.com",
    "indopremier.com",
    "reuters.com",
    "bloomberg.com",
    "ft.com",
    "wsj.com",
    "investing.com",
    "tradingeconomics.com",
    "nikkei.com",
    "marketwatch.com",
    "cnbc.com",
    "finance.yahoo.com",
]

_ID_EN_MONTH_MAP = {
    "januari": 1, "january": 1, "jan": 1,
    "februari": 2, "february": 2, "feb": 2,
    "maret": 3, "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "mei": 5, "may": 5,
    "juni": 6, "june": 6, "jun": 6,
    "juli": 7, "july": 7, "jul": 7,
    "agustus": 8, "august": 8, "aug": 8, "agu": 8,
    "september": 9, "sep": 9, "sept": 9,
    "oktober": 10, "october": 10, "oct": 10, "okt": 10,
    "november": 11, "nov": 11,
    "desember": 12, "december": 12, "dec": 12, "des": 12,
}


def get_domain_trust_tier(url: str) -> str:
    """Return 'trusted' for Tier-1 financial/regulator domains, else 'standard'."""
    if not url:
        return "standard"
    try:
        domain = urlparse(url).netloc.lower()
        for trusted in TRUSTED_FINANCIAL_DOMAINS:
            if domain == trusted or domain.endswith("." + trusted):
                return "trusted"
    except Exception:
        pass
    return "standard"


def extract_all_dates_from_text(text: str) -> list[datetime]:
    """Extract all explicit calendar dates (YYYY-MM-DD, DD Month YYYY, Month DD YYYY) from text."""
    if not text:
        return []
    found: list[datetime] = []
    for iso_m in re.finditer(r"\b(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b", text):
        try:
            found.append(datetime(int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3))))
        except ValueError:
            pass
    month_names = "|".join(_ID_EN_MONTH_MAP.keys())
    for dm_m in re.finditer(rf"\b([0-3]?\d)\s+({month_names})\s+(20\d{{2}})\b", text, re.IGNORECASE):
        try:
            found.append(datetime(int(dm_m.group(3)), _ID_EN_MONTH_MAP[dm_m.group(2).lower()], int(dm_m.group(1))))
        except (ValueError, KeyError):
            pass
    for md_m in re.finditer(rf"\b({month_names})\s+([0-3]?\d),?\s+(20\d{{2}})\b", text, re.IGNORECASE):
        try:
            found.append(datetime(int(md_m.group(3)), _ID_EN_MONTH_MAP[md_m.group(1).lower()], int(md_m.group(2))))
        except (ValueError, KeyError):
            pass
    return found


def extract_date_from_text(text: str) -> datetime | None:
    """Return the most recent explicit calendar date in article title/body, or None."""
    dates = extract_all_dates_from_text(text)
    return max(dates) if dates else None


def get_source_registry() -> dict:
    with _WEB_AGENT_LOCK:
        return _SOURCE_REGISTRY.copy()


def clear_source_registry() -> None:
    with _WEB_AGENT_LOCK:
        _SOURCE_REGISTRY.clear()


def get_search_metrics() -> dict:
    """Return metrics on Tavily API calls and cache hits."""
    with _WEB_AGENT_LOCK:
        return _SEARCH_METRICS.copy()


def get_last_search_trace() -> dict:
    """Return traceability counts from the most recent search filtering pass."""
    with _WEB_AGENT_LOCK:
        return _LAST_SEARCH_TRACE.copy()


def _record_search_trace(stats: dict[str, int]) -> None:
    with _WEB_AGENT_LOCK:
        _LAST_SEARCH_TRACE.clear()
        _LAST_SEARCH_TRACE.update(stats)


def clear_search_cache() -> None:
    """Clear cached search results and reset registry and metrics."""
    with _WEB_AGENT_LOCK:
        _SEARCH_CACHE.clear()
        _SEARCH_METRICS["api_calls"] = 0
        _SEARCH_METRICS["cache_hits"] = 0
        _SEARCH_METRICS["total_queries"] = 0
        for k in list(_LAST_SEARCH_TRACE.keys()):
            _LAST_SEARCH_TRACE[k] = 0


_ADVERTORIAL_URL_PATTERNS = (
    "/advertorial/",
    "/sponsored/",
    "/lifestyle/",
    "/hiburan/",
    "/seleb/",
    "/bola/",
    "/sports/",
    "/otomotif/",
    "/wisata/",
    "/kuliner/",
)

_ADVERTORIAL_TEXT_RE = re.compile(
    r"\b(?:advertorial|sponsored\s+content|info\s+produk|jadwal\s+sholat|"
    r"ramalan\s+zodiak|prakiraan\s+cuaca|lirik\s+lagu|resep\s+masakan|"
    r"sinopsis\s+film|prediksi\s+skor)\b",
    re.IGNORECASE,
)

_PROMPT_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?", re.IGNORECASE),
    re.compile(r"\bsystem\s+prompt\b", re.IGNORECASE),
    re.compile(r"\byou\s+are\s+now\b", re.IGNORECASE),
    re.compile(r"<\|im_start\|>|<\|im_end\|>|\[INST\]|\[/INST\]", re.IGNORECASE),
)

_PORTAL_SUFFIX_RE = re.compile(
    r"(?:\s*[-|–—]\s*(?:cnbc\s+indonesia|kontan(?:\.co\.id)?|bisnis(?:\.com)?|"
    r"kompas(?:\.com)?|detik(?:\s*finance|\.com)?|antara(?:\s*news)?|idx\s*channel|"
    r"reuters|bloomberg(?:\s*technoz)?|investing\.com|yahoo\s*finance|investor\.id)\s*)+$",
    re.IGNORECASE,
)

_PORTAL_PREFIX_RE = re.compile(
    r"^(?:bisnis\.com|kontan\.co\.id|cnbc\s+indonesia|kompas\.com|antaranews)\s*[-|:–—]\s*",
    re.IGNORECASE,
)

_DEDUP_STOPWORDS = frozenset({
    "yang", "dan", "di", "ke", "dari", "pada", "untuk", "dengan", "ini", "itu",
    "akan", "bisa", "juga", "oleh", "atas", "dalam", "saat", "kini", "telah",
    "the", "and", "for", "with", "from", "into", "that", "this", "over", "after",
    "hari", "pada", "sebagai", "terhadap", "karena", "namun", "tetapi", "hingga",
})

_MACRO_SCOPE_RE = re.compile(
    r"\b(?:ihsg|bi\s*rate|bi-rate|bank\s+indonesia|the\s+fed|fomc|usd/?idr|"
    r"rupiah|inflasi|suku\s+bunga|apbn|gdp|pdb|dana\s+asing|foreign\s+flow|"
    r"net\s+buy|net\s+sell|komoditas|batu\s+bara|newcastle|cpo|nikel|"
    r"minyak\s+mentah|brent|emas)\b",
    re.IGNORECASE,
)

_EMITEN_SCOPE_RE = re.compile(
    r"\b(?:pt\.?\s+[a-z]|tbk|emiten|saham|dividen|rupsi|rups|laba\s+bersih|ipo)\b",
    re.IGNORECASE,
)

_TRACKING_PARAMS = frozenset({
    "fbclid", "gclid", "igshid", "mc_cid", "mc_eid", "ref", "source",
})


def parse_published_at_wib(raw_date: str | None) -> datetime | None:
    """Parse ISO-8601 or RFC-2822 publication timestamps strictly into Asia/Jakarta (WIB)."""
    if not raw_date:
        return None
    s = str(raw_date).strip()
    if not s:
        return None
    # Handle pure date YYYY-MM-DD deterministically as midnight WIB
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        try:
            d = datetime.strptime(s, "%Y-%m-%d")
            return d.replace(tzinfo=JAKARTA_TZ)
        except ValueError:
            return None
    # ISO-8601 (convert aware offsets including Z to JAKARTA_TZ)
    try:
        iso_candidate = s[:-1] + "+00:00" if s.endswith("Z") else s
        dt = datetime.fromisoformat(iso_candidate)
        return dt.astimezone(JAKARTA_TZ) if dt.tzinfo is not None else dt.replace(tzinfo=JAKARTA_TZ)
    except ValueError:
        pass
    # RFC-2822 fallback (common in RSS/news feeds)
    try:
        dt = email.utils.parsedate_to_datetime(s)
        if dt is None:
            return None
        return dt.astimezone(JAKARTA_TZ) if dt.tzinfo is not None else dt.replace(tzinfo=JAKARTA_TZ)
    except Exception:
        return None


def is_advertorial_or_irrelevant(title: str, content: str, url: str = "") -> bool:
    """Reject advertorials, sponsored content, clickbait, and non-market lifestyle pages."""
    url_lower = (url or "").lower()
    if any(seg in url_lower for seg in _ADVERTORIAL_URL_PATTERNS):
        return True
    combined = f"{title or ''} {content or ''}"
    return bool(_ADVERTORIAL_TEXT_RE.search(combined))


def sanitize_scraped_text(text: str, max_len: int = 800) -> str:
    """Strip HTML/scripts, neutralize prompt-injection strings, and block markdown heading spoofing."""
    if not text:
        return ""
    cleaned = str(text)
    cleaned = re.sub(r"<script\b[^>]*>.*?</script>", " ", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<style\b[^>]*>.*?</style>", " ", cleaned, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    for pat in _PROMPT_INJECTION_PATTERNS:
        cleaned = pat.sub("[filtered]", cleaned)
    # Prevent fake markdown section headers (e.g. "### 1. Overall IHSG") from breaking extraction
    cleaned = re.sub(r"(?:^|(?<=\n)|(?<=\s))#{1,6}\s+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if max_len and len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip()
    return cleaned


def _normalize_article_url(url: str) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
        query_pairs = [
            (k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=False)
            if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
        ]
        normalized = parsed._replace(
            scheme=parsed.scheme.lower(),
            netloc=parsed.netloc.lower().removeprefix("www."),
            path=parsed.path.rstrip("/"),
            query=urlencode(sorted(query_pairs)),
            fragment="",
        )
        return urlunparse(normalized)
    except Exception:
        return url.strip().lower()


def _normalize_title_tokens(title: str) -> tuple[set[str], set[tuple[str, ...]]]:
    t = (title or "").lower().strip()
    t = _PORTAL_PREFIX_RE.sub("", t)
    t = _PORTAL_SUFFIX_RE.sub("", t)
    t = re.sub(r"[^a-z0-9\s]", " ", t)
    words = [w for w in t.split() if len(w) >= 2 and w not in _DEDUP_STOPWORDS]
    token_set = set(words)
    shingles = {tuple(words[i:i + 3]) for i in range(max(0, len(words) - 2))}
    return token_set, shingles


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def _article_sort_priority(article: dict) -> tuple[int, float]:
    url = str(article.get("url") or "")
    trust_rank = 0 if get_domain_trust_tier(url) == "trusted" else 1
    pub_dt = article.get("_pub_dt") or parse_published_at_wib(
        article.get("published_date") or article.get("published_at")
    )
    ts = pub_dt.timestamp() if pub_dt is not None else float("inf")
    return (trust_rank, ts)


def deduplicate_syndicated_articles(
    articles: list[dict],
    similarity_threshold: float = 0.62,
) -> tuple[list[dict], int]:
    """Collapse syndicated copies of the same press release across portals into canonical articles."""
    canonical_entries: list[dict] = []
    dropped = 0

    for raw in articles:
        item = dict(raw)
        item.setdefault("syndication_count", 1)
        norm_url = _normalize_article_url(item.get("url", ""))
        tokens, shingles = _normalize_title_tokens(item.get("title", ""))

        matched_idx = None
        for idx, existing in enumerate(canonical_entries):
            ex_url, ex_tokens, ex_shingles, ex_art = existing["key"]
            if norm_url and ex_url and norm_url == ex_url:
                matched_idx = idx
                break
            tok_sim = _jaccard(tokens, ex_tokens)
            shingle_sim = _jaccard(shingles, ex_shingles) if (shingles and ex_shingles) else 0.0
            if tok_sim >= similarity_threshold or (len(shingles) >= 3 and shingle_sim >= 0.45):
                matched_idx = idx
                break

        if matched_idx is not None:
            dropped += 1
            existing_art = canonical_entries[matched_idx]["article"]
            combined_count = int(existing_art.get("syndication_count", 1)) + int(item.get("syndication_count", 1))
            if _article_sort_priority(item) < _article_sort_priority(existing_art):
                item["syndication_count"] = combined_count
                canonical_entries[matched_idx] = {
                    "article": item,
                    "key": (norm_url, tokens, shingles, item),
                }
            else:
                existing_art["syndication_count"] = combined_count
        else:
            canonical_entries.append({
                "article": item,
                "key": (norm_url, tokens, shingles, item),
            })

    return [e["article"] for e in canonical_entries], dropped


def classify_news_scope(title: str, content: str) -> str:
    """Separate macro/IHSG news from single-emiten news deterministically."""
    combined = f"{title or ''} {content or ''}"
    if _MACRO_SCOPE_RE.search(combined):
        return "macro_ihsg"
    if _EMITEN_SCOPE_RE.search(combined):
        return "single_emiten"
    return "general"


def prepare_news_articles(
    raw_results: list[dict],
    as_of_wib: datetime | None = None,
    max_age_hours: int = 48,
) -> tuple[list[dict], dict[str, int]]:
    """Apply strict causal cutoff (zero look-ahead), advertorial filtering, dedup, and sanitization."""
    if as_of_wib is None:
        cutoff_upper = jakarta_now()
    elif as_of_wib.tzinfo is not None:
        cutoff_upper = as_of_wib.astimezone(JAKARTA_TZ)
    else:
        cutoff_upper = as_of_wib.replace(tzinfo=JAKARTA_TZ)

    cutoff_lower = cutoff_upper - timedelta(hours=max_age_hours)
    cutoff_day_naive = cutoff_lower.replace(tzinfo=None).replace(hour=0, minute=0, second=0, microsecond=0)

    stats = {
        "raw_count": len(raw_results or []),
        "dropped_future": 0,
        "dropped_stale": 0,
        "dropped_advertorial": 0,
        "dropped_syndicated": 0,
        "kept_count": 0,
    }

    candidates: list[dict] = []
    for raw in raw_results or []:
        if not isinstance(raw, dict):
            continue
        url = str(raw.get("url") or "")
        if not is_domain_allowed(url):
            stats["dropped_advertorial"] += 1
            continue

        raw_title = str(raw.get("title") or "")
        raw_content = str(raw.get("content") or raw.get("summary") or "")
        if is_advertorial_or_irrelevant(raw_title, raw_content, url=url):
            stats["dropped_advertorial"] += 1
            continue

        raw_pub = raw.get("published_date") or raw.get("published_at")
        pub_dt = parse_published_at_wib(raw_pub)
        freshness_status = "fresh"
        freshness_days = None

        if pub_dt is not None:
            if pub_dt > cutoff_upper:
                stats["dropped_future"] += 1
                continue
            freshness_days = max((cutoff_upper - pub_dt).days, 0)
            if pub_dt < cutoff_lower:
                stats["dropped_stale"] += 1
                continue
        else:
            freshness_status = "unknown"

        title_dates = extract_all_dates_from_text(raw_title)
        body_dates = extract_all_dates_from_text(f"{raw_title} {raw_content}")
        if freshness_status == "unknown":
            latest_body_date = max(body_dates) if body_dates else None
            if latest_body_date is not None:
                if latest_body_date > cutoff_upper.replace(tzinfo=None):
                    stats["dropped_future"] += 1
                    continue
                if latest_body_date < cutoff_day_naive:
                    stats["dropped_stale"] += 1
                    continue
                raw_pub = latest_body_date.strftime("%Y-%m-%d")
                pub_dt = latest_body_date.replace(tzinfo=JAKARTA_TZ)
                freshness_days = max((cutoff_upper - pub_dt).days, 0)
                freshness_status = "fresh"
        else:
            if title_dates and max(title_dates) < cutoff_day_naive:
                stats["dropped_stale"] += 1
                continue
            if body_dates:
                latest_body_date = max(body_dates)
                has_hist_ref = bool(
                    re.search(
                        r"\b(?:sejak|dibanding|dibandingkan|rekor|tertinggi|terendah|yoy|year-on-year|tahun\s+lalu|since)\b",
                        f"{raw_title} {raw_content}",
                        re.IGNORECASE,
                    )
                )
                if (cutoff_day_naive - latest_body_date).days > 30 and not has_hist_ref:
                    stats["dropped_stale"] += 1
                    continue

        clean_title = sanitize_scraped_text(raw_title, max_len=240)
        clean_content = sanitize_scraped_text(raw_content, max_len=800)
        if not clean_title and not clean_content:
            stats["dropped_advertorial"] += 1
            continue

        candidates.append({
            **raw,
            "title": clean_title,
            "content": clean_content,
            "url": url,
            "published_at": pub_dt.isoformat(timespec="seconds") if pub_dt is not None else (raw_pub or None),
            "freshness_status": freshness_status,
            "freshness_days": freshness_days,
            "trust_tier": get_domain_trust_tier(url),
            "scope": classify_news_scope(clean_title, clean_content),
            "_pub_dt": pub_dt,
        })

    deduped, dropped_synd = deduplicate_syndicated_articles(candidates)
    for item in deduped:
        item.pop("_pub_dt", None)
    stats["dropped_syndicated"] = dropped_synd
    stats["kept_count"] = len(deduped)
    return deduped, stats


def _get_client():
    global client
    with _WEB_AGENT_LOCK:
        if client is None:
            from tavily import TavilyClient
            client = TavilyClient(api_key=TAVILY_API_KEY)
        return client


def _source_id(url: str, title: str) -> str:
    raw = f"{url}|{title}".encode("utf-8", errors="ignore")
    return f"src_{hashlib.sha1(raw).hexdigest()[:10]}"


def _compute_cache_key(query: str, days: int, max_results: int) -> str:
    normalized = query.strip().lower()
    raw = f"{normalized}|{days}|{max_results}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _tavily_search_with_retry(search_client, query: str, max_results: int, days: int, max_retries: int = 2):
    last_exc = None
    for attempt in range(max_retries + 1):
        try:
            try:
                return search_client.search(query, max_results=max_results, days=days, topic="news")
            except TypeError:
                return search_client.search(query, max_results=max_results, days=days)
        except Exception as exc:
            last_exc = exc
            msg = str(exc).lower()
            is_transient = any(tok in msg for tok in ("timeout", "timed out", "429", "500", "502", "503", "504", "connection"))
            if not is_transient or attempt >= max_retries:
                raise
            time.sleep(0.4 * (2 ** attempt))
    raise last_exc


def search_web_records(
    query: str,
    days: int = 1,
    category: str = "web",
    max_results: int = 7,
    as_of_wib: datetime | None = None,
) -> list[SourceRecord]:
    now = as_of_wib.astimezone(JAKARTA_TZ) if (as_of_wib is not None and as_of_wib.tzinfo is not None) else (
        as_of_wib.replace(tzinfo=JAKARTA_TZ) if as_of_wib is not None else jakarta_now()
    )
    use_cache = as_of_wib is None
    cache_key = _compute_cache_key(query, days, max_results)

    # 1. Check TTL cache for identical live queries within the session
    with _WEB_AGENT_LOCK:
        _SEARCH_METRICS["total_queries"] += 1
        entry = _SEARCH_CACHE.get(cache_key) if use_cache else None
        if entry and (now - entry["timestamp"]).total_seconds() < SEARCH_CACHE_TTL_SECONDS:
            _SEARCH_METRICS["cache_hits"] += 1
            cached_records = []
            for r in entry["records"]:
                _SOURCE_REGISTRY[r.id] = {
                    "title": r.title,
                    "url": r.url,
                    "published_at": r.published_at,
                    "category": category,
                    "freshness_status": getattr(r, "freshness_status", "fresh"),
                    "trust_tier": getattr(r, "trust_tier", "standard"),
                }
                cached_records.append(SourceRecord(
                    id=r.id,
                    category=category,
                    title=r.title,
                    url=r.url,
                    published_at=r.published_at,
                    retrieved_at=r.retrieved_at,
                    summary=r.summary,
                    freshness_days=r.freshness_days,
                    freshness_status=getattr(r, "freshness_status", "fresh"),
                    trust_tier=getattr(r, "trust_tier", "standard"),
                ))
            return cached_records
        # 2. Cache miss -> reserve API metric and obtain client, then search outside lock
        _SEARCH_METRICS["api_calls"] += 1
        search_client = _get_client()

    results = _tavily_search_with_retry(search_client, query, max_results=max_results, days=days)
    raw_items = results.get("results", []) if isinstance(results, dict) else []
    cleaned_articles, trace_stats = prepare_news_articles(
        raw_items,
        as_of_wib=now,
        max_age_hours=max(24, days * 24),
    )
    _record_search_trace(trace_stats)

    retrieved_at = now.isoformat(timespec="seconds")
    records = []
    local_registry_entries = {}

    for article in cleaned_articles:
        url = article.get("url", "")
        title = article.get("title", "")
        pub = article.get("published_at")
        freshness_status = article.get("freshness_status", "fresh")
        freshness_days = article.get("freshness_days")
        trust_tier = article.get("trust_tier", "standard")
        sid = _source_id(url, title)
        local_registry_entries[sid] = {
            "title": title,
            "url": url,
            "published_at": pub,
            "category": category,
            "freshness_status": freshness_status,
            "trust_tier": trust_tier,
            "scope": article.get("scope", "general"),
            "syndication_count": article.get("syndication_count", 1),
        }
        records.append(SourceRecord(
            id=sid,
            category=category,
            title=title,
            url=url,
            published_at=pub,
            retrieved_at=retrieved_at,
            summary=article.get("content", ""),
            freshness_days=freshness_days,
            freshness_status=freshness_status,
            trust_tier=trust_tier,
        ))

    records.sort(key=lambda r: (0 if getattr(r, "trust_tier", "standard") == "trusted" else 1, 0 if r.freshness_status == "fresh" else 1))
    with _WEB_AGENT_LOCK:
        _SOURCE_REGISTRY.update(local_registry_entries)
        if use_cache:
            expired = [
                k for k, v in _SEARCH_CACHE.items()
                if (now - v["timestamp"]).total_seconds() >= SEARCH_CACHE_TTL_SECONDS
            ]
            for k in expired:
                _SEARCH_CACHE.pop(k, None)
            while len(_SEARCH_CACHE) >= MAX_SEARCH_CACHE_ENTRIES:
                oldest = min(_SEARCH_CACHE.items(), key=lambda item: item[1]["timestamp"])[0]
                _SEARCH_CACHE.pop(oldest, None)
            _SEARCH_CACHE[cache_key] = {
                "timestamp": now,
                "records": list(records),
            }

    return records


def format_source_records(records: list[SourceRecord]) -> str:
    output = []
    for record in records:
        freshness_label = f"freshness: {record.freshness_status}" if record.freshness_status != "fresh" else f"{record.freshness_days}d ago"
        trust_badge = "TRUSTED" if getattr(record, "trust_tier", "standard") == "trusted" else "STANDARD"
        date_display = record.published_at if record.published_at else "date unknown"
        output.append(
            f"[{date_display} | {freshness_label} | {trust_badge}] {record.title}\n"
            f"{record.summary}\n"
            f"Source: {record.url}\n"
            f"Source ID: {record.id}\n"
        )
    return "\n".join(output)


def search_web(query: str, days: int = 1, as_of_wib: datetime | None = None) -> str:
    try:
        records = search_web_records(query, days=days, as_of_wib=as_of_wib)
        output = format_source_records(records)
        return output if output else "No fresh results found for today."
    except Exception as e:
        print(f"  [web_agent] search_web error: {e}")
        return f"Search data temporarily unavailable: {e}"


def search_multiple(queries: dict, days: int = 1, as_of_wib: datetime | None = None) -> dict:
    results = {}

    def fetch(category, query):
        print(f"  [web_agent] searching: {category}")
        try:
            records = search_web_records(query, days=days, category=category, as_of_wib=as_of_wib)
            fmt = format_source_records(records)
            return category, fmt if fmt else "No fresh results found for today.", get_last_search_trace()
        except Exception as e:
            return category, f"Search failed: {e}", {
                "raw_count": 0,
                "dropped_future": 0,
                "dropped_stale": 0,
                "dropped_advertorial": 0,
                "dropped_syndicated": 0,
                "kept_count": 0,
            }

    agg_trace = {
        "raw_count": 0,
        "dropped_future": 0,
        "dropped_stale": 0,
        "dropped_advertorial": 0,
        "dropped_syndicated": 0,
        "kept_count": 0,
    }
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(fetch, cat, q) for cat, q in queries.items()]
        for future in concurrent.futures.as_completed(futures):
            cat, res, trace = future.result()
            results[cat] = res
            for k in agg_trace:
                agg_trace[k] += int(trace.get(k, 0))
    _record_search_trace(agg_trace)

    return results

import hashlib
import re
import threading
from datetime import datetime, timedelta
from urllib.parse import urlparse

from config import TAVILY_API_KEY
from schemas import SourceRecord
from core.time import jakarta_now

client = None
_WEB_AGENT_LOCK = threading.RLock()
_SOURCE_REGISTRY = {}
_SEARCH_CACHE: dict[str, dict] = {}
_SEARCH_METRICS = {
    "api_calls": 0,
    "cache_hits": 0,
    "total_queries": 0,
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


def clear_search_cache() -> None:
    """Clear cached search results and reset registry and metrics."""
    with _WEB_AGENT_LOCK:
        _SEARCH_CACHE.clear()
        _SEARCH_METRICS["api_calls"] = 0
        _SEARCH_METRICS["cache_hits"] = 0
        _SEARCH_METRICS["total_queries"] = 0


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


def search_web_records(
    query: str,
    days: int = 1,
    category: str = "web",
    max_results: int = 7,
) -> list[SourceRecord]:
    cache_key = _compute_cache_key(query, days, max_results)
    now = jakarta_now()

    # 1. Check TTL cache for identical queries within the session
    with _WEB_AGENT_LOCK:
        _SEARCH_METRICS["total_queries"] += 1
        entry = _SEARCH_CACHE.get(cache_key)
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

    try:
        results = search_client.search(query, max_results=max_results, days=days, topic="news")
    except TypeError:
        results = search_client.search(query, max_results=max_results, days=days)

    cutoff = now - timedelta(days=days)
    retrieved_at = now.isoformat(timespec="seconds")
    records = []
    local_registry_entries = {}

    for result in results.get("results", []):
        url = result.get("url", "")
        if not is_domain_allowed(url):
            continue

        pub = result.get("published_date", "")
        freshness_days = None
        freshness_status = "fresh"

        if not pub:
            freshness_status = "unknown"
        else:
            try:
                pub_date = datetime.fromisoformat(pub.replace("Z", "+00:00").replace("+00:00", ""))
                pub_date = pub_date.replace(tzinfo=None)
                freshness_days = max((now.replace(tzinfo=None) - pub_date).days, 0)
                if pub_date < cutoff.replace(tzinfo=None):
                    freshness_status = "stale"
                    continue
            except Exception:
                freshness_status = "unknown"

        title = result.get("title", "")
        content_text = result.get("content", "")
        trust_tier = get_domain_trust_tier(url)
        cutoff_day = cutoff.replace(tzinfo=None).replace(hour=0, minute=0, second=0, microsecond=0)
        title_dates = extract_all_dates_from_text(title)
        body_dates = extract_all_dates_from_text(f"{title} {content_text}")

        if freshness_status == "unknown":
            latest_body_date = max(body_dates) if body_dates else None
            if latest_body_date is not None:
                if latest_body_date < cutoff_day:
                    freshness_status = "stale"
                    continue
                pub = latest_body_date.strftime("%Y-%m-%d")
                freshness_days = max((now.replace(tzinfo=None) - latest_body_date).days, 0)
                freshness_status = "fresh"
        else:
            # Guard against old articles re-crawled with a fresh published_date without false-rejecting historical comparisons.
            if title_dates and max(title_dates) < cutoff_day:
                freshness_status = "stale"
                continue
            if body_dates:
                latest_body_date = max(body_dates)
                has_hist_ref = bool(
                    re.search(
                        r"\b(?:sejak|dibanding|dibandingkan|rekor|tertinggi|terendah|yoy|year-on-year|tahun\s+lalu|since)\b",
                        f"{title} {content_text}",
                        re.IGNORECASE,
                    )
                )
                if (cutoff_day - latest_body_date).days > 30 and not has_hist_ref:
                    freshness_status = "stale"
                    continue
        sid = _source_id(url, title)
        local_registry_entries[sid] = {
            "title": title,
            "url": url,
            "published_at": pub or None,
            "category": category,
            "freshness_status": freshness_status,
            "trust_tier": trust_tier,
        }
        records.append(SourceRecord(
            id=sid,
            category=category,
            title=title,
            url=url,
            published_at=pub or None,
            retrieved_at=retrieved_at,
            summary=result.get("content", ""),
            freshness_days=freshness_days,
            freshness_status=freshness_status,
            trust_tier=trust_tier,
        ))

    records.sort(key=lambda r: (0 if getattr(r, "trust_tier", "standard") == "trusted" else 1, 0 if r.freshness_status == "fresh" else 1))
    with _WEB_AGENT_LOCK:
        _SOURCE_REGISTRY.update(local_registry_entries)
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


def search_web(query: str, days: int = 1) -> str:
    try:
        records = search_web_records(query, days=days)
        output = format_source_records(records)
        return output if output else "No fresh results found for today."
    except Exception as e:
        print(f"  [web_agent] search_web error: {e}")
        return f"Search data temporarily unavailable: {e}"


import concurrent.futures

def search_multiple(queries: dict, days: int = 1) -> dict:
    results = {}
    
    def fetch(category, query):
        print(f"  [web_agent] searching: {category}")
        try:
            records = search_web_records(query, days=days, category=category)
            fmt = format_source_records(records)
            return category, fmt if fmt else "No fresh results found for today."
        except Exception as e:
            return category, f"Search failed: {e}"

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(fetch, cat, q) for cat, q in queries.items()]
        for future in concurrent.futures.as_completed(futures):
            cat, res = future.result()
            results[cat] = res

    return results

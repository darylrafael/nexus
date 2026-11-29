import pytest
from unittest.mock import MagicMock

from core.calendar import (
    load_idx_holidays,
    is_idx_trading_day,
    get_holiday_reason,
    get_last_trading_day,
)
from data_sources.provider import (
    YahooMarketDataProvider,
    LicensedMarketDataProvider,
)
import agents.web_agent as wa


# ── 1. IDX Trading Holiday Calendar ──────────────────────────────────────────

def test_idx_holiday_calendar_detection():
    holidays = load_idx_holidays()
    assert len(holidays) > 0
    assert "2026-01-01" in holidays
    assert "2026-08-17" in holidays

    # New Year 2026 (Thursday) is a holiday
    assert is_idx_trading_day("2026-01-01") is False
    assert get_holiday_reason("2026-01-01") is not None

    # Weekend (Saturday: 2026-10-10) is not a trading day
    assert is_idx_trading_day("2026-10-10") is False
    assert "Saturday" in get_holiday_reason("2026-10-10")

    # Regular trading day: Thursday 2026-10-08
    assert is_idx_trading_day("2026-10-08") is True
    assert get_holiday_reason("2026-10-08") is None


def test_idx_last_trading_day_resolution():
    # If reference is Monday 2026-01-05, last trading day should be Friday 2026-01-02
    last_trading = get_last_trading_day("2026-01-05")
    assert last_trading == "2026-01-02"

    # Friday 2026-01-02: 2026-01-01 is holiday, so last trading day before Friday 2026-01-02 is Wednesday 2025-12-31
    last_before_jan2 = get_last_trading_day("2026-01-02")
    assert last_before_jan2 == "2025-12-31"


# ── 2. MarketDataProvider Licensing Boundaries ───────────────────────────────

def test_market_data_provider_licensing_and_public_mode_guard(monkeypatch):
    provider = YahooMarketDataProvider()
    assert provider.personal_use_only is True
    assert provider.provider_name == "YahooFinance"

    # Default / personal mode -> no error checking guard
    monkeypatch.setenv("NEXUS_PUBLIC_MODE", "false")
    provider._check_public_mode_guard()

    # Public mode enabled -> must raise RuntimeError refusing unlicensed scraping
    monkeypatch.setenv("NEXUS_PUBLIC_MODE", "true")
    with pytest.raises(RuntimeError) as exc_info:
        provider._check_public_mode_guard()
    assert "restricted to personal/research use only" in str(exc_info.value)

    # Licensed provider
    licensed = LicensedMarketDataProvider()
    assert licensed.personal_use_only is False
    assert licensed.provider_name == "LicensedEnterpriseFeed"


# ── 3. Web Agent Domain Filtering & Freshness ────────────────────────────────

def test_web_agent_domain_filtering(monkeypatch):
    wa.clear_search_cache()

    now_str = wa.jakarta_now().isoformat()
    mock_client = MagicMock()
    mock_client.search.return_value = {
        "results": [
            {
                "title": "Legitimate News Article",
                "url": "https://market.bisnis.com/read/20261008/ihsg-menguat",
                "content": "IHSG ditutup menguat",
                "published_date": now_str,
            },
            {
                "title": "Unverified Social Rumor",
                "url": "https://www.tiktok.com/@trader_xyz/video/12345",
                "content": "Saham ini bakal terbang",
                "published_date": now_str,
            },
            {
                "title": "Twitter Thread",
                "url": "https://x.com/analyst/status/67890",
                "content": "Rumor IHSG",
                "published_date": now_str,
            },
            {
                "title": "Report Without Date",
                "url": "https://idx.co.id/press/123",
                "content": "Pengumuman bursa",
                "published_date": "",
            }
        ]
    }
    monkeypatch.setattr(wa, "_get_client", lambda: mock_client)

    records = wa.search_web_records("IHSG", days=1, category="macro")

    # TikTok and X.com must be filtered out
    urls = [r.url for r in records]
    assert "https://market.bisnis.com/read/20261008/ihsg-menguat" in urls
    assert "https://idx.co.id/press/123" in urls
    assert not any("tiktok.com" in u for u in urls)
    assert not any("x.com" in u for u in urls)

    # Missing date must be flagged as freshness_status="unknown"
    idx_rec = next(r for r in records if "idx.co.id" in r.url)
    assert idx_rec.freshness_status == "unknown"

    formatted = wa.format_source_records(records)
    assert "date unknown" in formatted


def test_yahoo_market_data_provider_usdidr_and_foreign_flow_contracts(monkeypatch):
    import data_sources.market_data as md
    import data_sources.news as news_mod

    monkeypatch.setenv("NEXUS_PUBLIC_MODE", "false")
    provider = YahooMarketDataProvider()

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "chart": {
            "result": [
                {
                    "indicators": {"quote": [{"close": [15800.0, 15850.0]}]},
                    "meta": {"previousClose": 15800.0},
                }
            ]
        }
    }
    monkeypatch.setattr(md.requests, "get", lambda *a, **kw: mock_resp)
    fx_res = provider.get_usdidr_rate(target_date="2026-10-08")
    assert fx_res["usdidr"] == 15850.0
    assert fx_res["rupiah_signal"] == "Weakened"

    monkeypatch.setattr(
        news_mod,
        "search_text_with_sources",
        lambda *a, **kw: (
            "Pada perdagangan 8 Oktober 2026 investor asing mencatatkan net buy sebesar Rp 450 miliar di pasar reguler.",
            ["SRC_FF_1"],
        ),
    )
    ff_res = provider.get_foreign_flow(target_date="2026-10-08")
    assert ff_res["status"] == "ok"
    assert ff_res["signal"] == "Stagnant"
    assert ff_res["evidence_ids"] == ["SRC_FF_1"]


def test_web_agent_trust_tiering_and_stale_body_date_rejection(monkeypatch):
    wa.clear_search_cache()
    now_str = wa.jakarta_now().isoformat()
    mock_client = MagicMock()
    mock_client.search.return_value = {
        "results": [
            {
                "title": "Standard Portal News",
                "url": "https://portalberita.id/market/ihsg",
                "content": "IHSG bergerak stabil.",
                "published_date": now_str,
            },
            {
                "title": "Official Reuters Report",
                "url": "https://www.reuters.com/markets/asia/idx-2026",
                "content": "Indonesian equities gained.",
                "published_date": now_str,
            },
            {
                "title": "Stale Article Reindexed Today",
                "url": "https://kontan.co.id/news/ihsg-2024",
                "content": "Pada perdagangan 12 Januari 2024 IHSG ditutup menguat.",
                "published_date": now_str,
            },
            {
                "title": "Blocked Opinion Blog",
                "url": "https://kompasiana.com/opini-saham/123",
                "content": "Opini pribadi saham",
                "published_date": now_str,
            },
        ]
    }
    monkeypatch.setattr(wa, "_get_client", lambda: mock_client)

    records = wa.search_web_records("IHSG", days=2, category="macro")
    urls = [r.url for r in records]
    # Kompasiana blog and 2024 body-date article must be rejected
    assert not any("kompasiana.com" in u for u in urls)
    assert not any("ihsg-2024" in u for u in urls)
    # Trusted Reuters domain must be sorted before standard portal
    assert len(records) == 2
    assert records[0].trust_tier == "trusted"
    assert "reuters.com" in records[0].url
    assert records[1].trust_tier == "standard"


def test_web_agent_preserves_fresh_article_with_historical_reference(monkeypatch):
    wa.clear_search_cache()
    now_str = wa.jakarta_now().isoformat()
    mock_client = MagicMock()
    mock_client.search.return_value = {
        "results": [
            {
                "title": "IHSG Rebound Tajam Hari Ini",
                "url": "https://market.bisnis.com/read/20261023/ihsg-rebound",
                "content": "IHSG mencatatkan penguatan tertinggi sejak 15 September 2026 setelah dana asing kembali masuk.",
                "published_date": now_str,
            }
        ]
    }
    monkeypatch.setattr(wa, "_get_client", lambda: mock_client)

    records = wa.search_web_records("IHSG", days=1, category="macro")
    assert len(records) == 1
    assert records[0].title == "IHSG Rebound Tajam Hari Ini"
def test_search_multiple_thread_safety_and_registry_isolation(monkeypatch):
    """Concurrent search_multiple safely updates metrics/registry and clear_source_registry resets per-run state."""
    import agents.web_agent as wa

    wa.clear_search_cache()
    wa.clear_source_registry()

    class DummyClient:
        def search(self, query, max_results=7, days=1, topic="news"):
            return {
                "results": [
                    {
                        "url": f"https://www.kontan.co.id/news/{abs(hash(query)) % 10000}",
                        "title": f"Update {query[:20]}",
                        "content": f"Market note for {query}",
                        "published_date": wa.jakarta_now().strftime("%Y-%m-%dT06:00:00"),
                    }
                ]
            }

    monkeypatch.setattr(wa, "_get_client", lambda: DummyClient())
    queries = {f"cat_{i}": f"IHSG katalis sektor {i}" for i in range(6)}
    res = wa.search_multiple(queries, days=1)

    assert len(res) == 6
    reg = wa.get_source_registry()
    metrics = wa.get_search_metrics()
    assert len(reg) == 6
    assert metrics["total_queries"] == 6
    assert metrics["api_calls"] == 6

    wa.clear_source_registry()
    assert wa.get_source_registry() == {}
    wa.clear_search_cache()

"""
tests/test_phase2_flow_strict.py

Tests for Phase 2 data integrity in foreign flow:
- Indonesian date parsing as D/M (10/6/2026 is June 10, not October 6).
- Strict mode requiring explicit matching date.
- Rp1T threshold (252.65B = Stagnant).
"""
import pytest
from utils.flow import classify_foreign_flow, canonicalize_flow


def test_indonesian_dm_date_rejection():
    # An article from 10 June 2026 must be REJECTED when target is 6 October 2026 (2026-10-06)
    text_june = "Pada perdagangan Rabu (10/6/2026), investor asing mencatatkan net buy Rp 1.5 triliun di pasar reguler."
    result = classify_foreign_flow(text_june, target_date_str="2026-10-06", strict=True)
    assert result["signal"] == "Unknown"
    assert result["reason"] in ("date_mismatch_rejected", "no_matching_date")


def test_strict_mode_requires_matching_date():
    # Text without any explicit date must be rejected under strict=True
    text_no_date = "Investor asing mencatatkan net buy Rp 2.5 triliun di seluruh pasar."
    result = classify_foreign_flow(text_no_date, target_date_str="2026-10-06", strict=True)
    assert result["signal"] == "Unknown"
    assert result["reason"] == "no_matching_date"


def test_rp1t_threshold_stagnant():
    # Rp 252.65 miliar net buy (< Rp1 Triliun) must be Stagnant, NOT Accumulation
    text = "Asing mencatatkan beli bersih Rp 252,65 miliar pada perdagangan Selasa (6/10/2026)."
    result = classify_foreign_flow(text, target_date_str="2026-10-06", strict=True)
    assert result["signal"] == "Stagnant"
    assert result["net_trillion"] == pytest.approx(0.25265, rel=1e-3)


def test_rp1t_threshold_accumulation():
    # Rp 1.45 triliun net buy (>= Rp1 Triliun) is Accumulation
    text = "Asing membukukan beli bersih Rp 1,45 triliun pada perdagangan Selasa (6/10/2026)."
    result = classify_foreign_flow(text, target_date_str="2026-10-06", strict=True)
    assert result["signal"] == "Accumulation"
    assert result["net_trillion"] == pytest.approx(1.45, rel=1e-3)


def test_canonicalize_flow():
    assert canonicalize_flow("Stagnant/Sideways") == "Stagnant"
    assert canonicalize_flow("Stagnant") == "Stagnant"
    assert canonicalize_flow("Net Buy / Inflow") == "Accumulation"
    assert canonicalize_flow("Net Sell / Outflow") == "Distribution"
    assert canonicalize_flow(None) == "Unknown"
def test_rp_miliar_thousands_separator_normalized():
    """Rp 1.250 miliar must normalize to Rp 1.25T, not Rp 1.25B (1000x undercount)."""
    res1 = classify_foreign_flow(
        "IHSG ditutup menguat dengan investor asing net buy Rp 1.250 miliar pada perdagangan 15 Oct 2026.",
        target_date_str="2026-10-15",
        strict=True,
    )
    assert res1["signal"] == "Accumulation"
    assert res1["net_trillion"] == pytest.approx(1.25, rel=1e-3)

    res2 = classify_foreign_flow(
        "Asing mencatat net sell Rp 2.500 milyar pada sesi 15 Oct 2026.",
        target_date_str="2026-10-15",
        strict=True,
    )
    assert res2["signal"] == "Distribution"
    assert res2["net_trillion"] == pytest.approx(-2.5, rel=1e-3)


def test_multi_article_bundle_picks_valid_day_t_article():
    """A Day-(T-1) article in the same Tavily bundle must not poison a valid Day-T article."""
    bundle = (
        "[2026-10-14 | bisnis.com] Ringkasan Kemarin: "
        "Published 14 Oct 2026: Investor asing mencatat net sell Rp 900 miliar.\n"
        "[2026-10-15 | kontan.co.id] Foreign Flow Hari Ini: "
        "Published 15 Oct 2026: Investor asing membukukan net buy Rp 1.250 miliar di BEI."
    )
    res = classify_foreign_flow(bundle, target_date_str="2026-10-15", strict=True)
    assert res["signal"] == "Accumulation"
    assert res["net_trillion"] == pytest.approx(1.25, rel=1e-3)
    assert res["matched_date"] == "2026-10-15"


def test_wrapper_header_does_not_mask_stale_body_date():
    """Wrapper [target_date | src] or Retrieved: header must not fake freshness if body date is older."""
    text = (
        "[2026-10-15T17:00:00 | example.com] Laporan 10 Oct 2026 asing net buy Rp 1.5 triliun."
    )
    res = classify_foreign_flow(text, target_date_str="2026-10-15", strict=True)
    assert res["signal"] == "Unknown"
    assert res["reason"] == "date_mismatch_rejected"


def test_rejects_midday_sesi1_and_gross_turnover_figures():
    """Midday Sesi I articles and gross turnover/buy figures must never become Accumulation."""
    sesi1_text = (
        "Published 30 Nov 2026: IHSG Sesi I Ditutup Menguat 0,97%. "
        "Nilai transaksi mencapai Rp6,14 triliun hingga siang hari. "
        "Investor asing mencatatkan pembelian bersih (net foreign buy) Rp243,17 miliar di seluruh pasar."
    )
    res_strict = classify_foreign_flow(sesi1_text, target_date_str="2026-11-30", strict=True)
    assert res_strict["signal"] == "Unknown"
    assert res_strict["reason"] == "midday_session_rejected"

    gross_buy_only = (
        "Published 09 Nov 2026: Total pembelian asing mencapai Rp1,72 triliun, "
        "sementara penjualan asing Rp1,62 triliun."
    )
    res_gross = classify_foreign_flow(gross_buy_only, target_date_str="2026-11-09", strict=True)
    assert res_gross["signal"] == "Unknown"

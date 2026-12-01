import re
from typing import Any, Optional


MONTH_MAP = {
    "januari": 1, "january": 1, "jan": 1,
    "februari": 2, "february": 2, "feb": 2,
    "maret": 3, "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "mei": 5, "may": 5,
    "juni": 6, "june": 6, "jun": 6,
    "juli": 7, "july": 7, "jul": 7,
    "agustus": 8, "august": 8, "agt": 8, "agu": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "oktober": 10, "october": 10, "okt": 10, "oct": 10,
    "november": 11, "nov": 11,
    "desember": 12, "december": 12, "des": 12, "dec": 12,
}
INDONESIAN_MONTH_MAP = MONTH_MAP  # Backwards compatibility alias


def canonicalize_flow(signal: str | None) -> str:
    """Canonicalize flow signals to standard labels: Accumulation, Distribution, Stagnant, Unknown."""
    if not signal:
        return "Unknown"
    s = str(signal).strip().lower()
    if any(k in s for k in ["sideways", "stagnant", "netral", "flat"]):
        return "Stagnant"
    if any(k in s for k in ["accumulation", "akumulasi", "inflow", "net buy", "beli bersih", "bullish"]):
        return "Accumulation"
    if any(k in s for k in ["distribution", "distribusi", "outflow", "net sell", "jual bersih", "bearish"]):
        return "Distribution"
    return "Unknown"


def _parse_target_ymd(target_date_str: str) -> tuple[int | None, int | None, int | None]:
    iso_match = re.search(r"(\d{4})-(\d{2})-(\d{2})", target_date_str)
    if iso_match:
        return int(iso_match.group(1)), int(iso_match.group(2)), int(iso_match.group(3))
    text_date_m = re.search(r"(\d{1,2})\s+([a-zA-Z]+)\s+(\d{4})", target_date_str)
    if text_date_m:
        day = int(text_date_m.group(1))
        month = MONTH_MAP.get(text_date_m.group(2).lower())
        year = int(text_date_m.group(3))
        return year, month, day
    return None, None, None


def _verify_target_date(
    text: str,
    target_date_str: Optional[str],
    strict: bool = False,
) -> tuple[bool, str, Optional[str]]:
    """Verify text refers to the target date. In strict mode, an explicit matching date is required."""
    if not target_date_str or not text:
        return (not strict, "no_target_date" if strict else "ok", None)

    # If target_date is not a valid IDX trading day, refuse flow classification
    from core.calendar import is_idx_trading_day
    try:
        if not is_idx_trading_day(target_date_str):
            return False, "non_trading_target_date", None
    except Exception:
        pass

    text_lower = text.lower()
    target_year, target_month, target_day = _parse_target_ymd(target_date_str)

    if not target_month or not target_day or not target_year:
        return (not strict, "unparseable_target_date" if strict else "ok", None)

    explicit_match_found = False
    matched_date_str: Optional[str] = None
    body_mismatch_date: Optional[str] = None

    # Ignore wrapper ISO timestamp like [2026-10-08T17:00:00 | ...] when checking article body dates
    # unless no other date appears in body; strip leading metadata bracket if present for body date verification
    body_for_date_check = re.sub(r"^(?:Retrieved:[^\n]*\s+|\[[^\]]*\]\s*)+", "", text.strip())

    # 1. Slash / dash numeric dates (Indonesian Day/Month/Year, e.g. 10/6/2026 = 10 June)
    for dm in re.finditer(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", body_for_date_check):
        d = int(dm.group(1))
        m = int(dm.group(2))
        y = int(dm.group(3))
        found_date = f"{y:04d}-{m:02d}-{d:02d}"
        if y == target_year and d == target_day and m == target_month:
            explicit_match_found = True
            matched_date_str = found_date
        else:
            body_mismatch_date = body_mismatch_date or found_date

    # 2. ISO dates YYYY-MM-DD in article body
    for iso_m in re.finditer(r"\b(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b", body_for_date_check):
        y, m, d = int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3))
        found_date = f"{y:04d}-{m:02d}-{d:02d}"
        if y == target_year and m == target_month and d == target_day:
            explicit_match_found = True
            matched_date_str = found_date
        else:
            body_mismatch_date = body_mismatch_date or found_date

    # 3. Textual dates: "6 Oktober 2026" / "6 October" / "Senin (10 Agustus 2026)"
    for tdm in re.finditer(r"\b(\d{1,2})\s+([a-zA-Z]+)(?:\s+(\d{4}))?\b", body_for_date_check):
        d_val = int(tdm.group(1))
        m_word = tdm.group(2).lower()
        y_val = int(tdm.group(3)) if tdm.group(3) else target_year
        if m_word in MONTH_MAP:
            m_val = MONTH_MAP[m_word]
            found_date = f"{y_val:04d}-{m_val:02d}-{d_val:02d}"
            if y_val == target_year and d_val == target_day and m_val == target_month:
                explicit_match_found = True
                matched_date_str = found_date
            elif y_val != target_year or m_val != target_month or d_val != target_day:
                target_month_names = [k for k, v in MONTH_MAP.items() if v == target_month and len(k) > 3]
                if not any(tm in text_lower for tm in target_month_names) or d_val != target_day or y_val != target_year:
                    body_mismatch_date = body_mismatch_date or found_date

    # 4. English Month DD, YYYY: "October 8, 2026"
    for mdm in re.finditer(r"\b([a-zA-Z]+)\s+(\d{1,2}),?\s+(20\d{2})\b", body_for_date_check):
        m_word = mdm.group(1).lower()
        d_val = int(mdm.group(2))
        y_val = int(mdm.group(3))
        if m_word in MONTH_MAP:
            m_val = MONTH_MAP[m_word]
            found_date = f"{y_val:04d}-{m_val:02d}-{d_val:02d}"
            if y_val == target_year and d_val == target_day and m_val == target_month:
                explicit_match_found = True
                matched_date_str = found_date
            else:
                body_mismatch_date = body_mismatch_date or found_date

    if body_mismatch_date and not explicit_match_found:
        return False, "date_mismatch_rejected", body_mismatch_date

    # If a slash date in a single article contradicts AND no matching target date exists -> rejected above.
    # If BOTH a matching date and another date appear (e.g. "naik sejak 5 Oktober" on 6 Oktober article),
    # allow if the explicit match is not contradicted by an earlier slash/publish mismatch when explicit_match_found is False.
    if body_mismatch_date and re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", body_for_date_check):
        # Preserve strict rejection if numeric D/M/Y date mismatched without explicit matching D/M/Y
        slash_matchesTarget = any(
            int(dm.group(1)) == target_day and int(dm.group(2)) == target_month and int(dm.group(3)) == target_year
            for dm in re.finditer(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", body_for_date_check)
        )
        if not slash_matchesTarget and not explicit_match_found:
            return False, "date_mismatch_rejected", body_mismatch_date

    if strict and not explicit_match_found:
        # Check header ISO publish date ONLY when body had zero dates (neither match nor mismatch)
        header_m = re.match(r"^\[([^\]]+)\]", text.strip())
        if header_m and not body_mismatch_date:
            iso_h = re.search(r"\b(20\d{2})-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b", header_m.group(1))
            if iso_h:
                h_y, h_m, h_d = int(iso_h.group(1)), int(iso_h.group(2)), int(iso_h.group(3))
                h_date = f"{h_y:04d}-{h_m:02d}-{h_d:02d}"
                if h_y == target_year and h_m == target_month and h_d == target_day:
                    return True, "verified", h_date
                return False, "date_mismatch_rejected", h_date
        return False, "no_matching_date", matched_date_str

    return True, "verified", (matched_date_str or f"{target_year:04d}-{target_month:02d}-{target_day:02d}")


def _classify_single_foreign_flow(
    text: str,
    target_date_str: Optional[str] = None,
    threshold_trillion: float = 1.0,
    strict: bool = False,
) -> dict[str, Any]:
    if not text or not isinstance(text, str):
        return {
            "signal": "Unknown",
            "net_trillion": None,
            "raw_figure": None,
            "reason": "empty_input",
            "matched_date": None,
            "target_date": target_date_str,
        }

    is_valid_date, date_reason, matched_date = _verify_target_date(text, target_date_str, strict=strict)
    if not is_valid_date:
        return {
            "signal": "Unknown",
            "net_trillion": None,
            "raw_figure": None,
            "reason": date_reason,
            "matched_date": matched_date,
            "target_date": target_date_str,
        }

    # Reject midday / Sesi I snapshots when strict closing attribution is required
    midday_re = re.compile(
        r"\b(?:sesi\s*(?:i|1|pertama)|jeda\s+siang|hingga\s+siang|tengah\s+hari|siang\s+hari|paruh\s+pertama)\b",
        re.IGNORECASE,
    )
    if strict and midday_re.search(text):
        return {
            "signal": "Unknown",
            "net_trillion": None,
            "raw_figure": None,
            "reason": "midday_session_rejected",
            "matched_date": matched_date,
            "target_date": target_date_str,
        }

    dir_alts = (
        r"net\s+foreign\s+buy|net\s+foreign\s+sell|"
        r"net\s+buy|beli\s+bersih|pembelian\s+bersih|inflow|akumulasi|"
        r"net\s+sell|jual\s+bersih|penjualan\s+bersih|outflow|distribusi"
    )
    pattern = (
        rf"(?P<direction>{dir_alts})"
        r"[^\d\n\r]{0,35}?"
        r"(?:rp\.?|idr)\s*(?P<amount>\d+(?:[.,]\d+)*)\s*(?P<unit>triliun|trillion|miliar|milyar|billion|[tmb])\b"
    )

    matches = list(re.finditer(pattern, text, re.IGNORECASE))
    if not matches:
        pattern_rev = (
            r"(?:rp\.?|idr)\s*(?P<amount>\d+(?:[.,]\d+)*)\s*(?P<unit>triliun|trillion|miliar|milyar|billion|[tmb])\b"
            r"[^\n\r]{0,30}?"
            rf"(?P<direction>{dir_alts})"
        )
        matches = list(re.finditer(pattern_rev, text, re.IGNORECASE))

    gross_turnover_re = re.compile(
        r"(?:nilai\s+transaksi|total\s+transaksi|total\s+pembelian|total\s+penjualan|volume\s+transaksi|kapitalisasi|market\s+cap)\s*(?:mencapai|sebesar|tercatat|asing)?\s*$",
        re.IGNORECASE,
    )
    matches = [
        m for m in matches
        if not gross_turnover_re.search(text[max(0, m.start() - 45):m.start()])
    ]

    if not matches:
        return {
            "signal": "Unknown",
            "net_trillion": None,
            "raw_figure": None,
            "reason": "no_flow_figure_found",
            "matched_date": matched_date,
            "target_date": target_date_str,
        }

    def _parse_match_to_trillion(m_obj: Any) -> tuple[float, str, str, str]:
        d_str = m_obj.group("direction") or ""
        raw_amt = m_obj.group("amount")
        u_str = m_obj.group("unit").lower()
        if "." in raw_amt and "," in raw_amt:
            amt_str = raw_amt.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(?:\.\d{3}){2,}", raw_amt):
            amt_str = raw_amt.replace(".", "")
        elif re.fullmatch(r"\d{1,3}\.\d{3}", raw_amt) and u_str in ["miliar", "milyar", "billion", "m", "b"]:
            # Indonesian thousands separator: "Rp 1.250 miliar" = 1250 miliar = 1.25T (never 0.00125T)
            amt_str = raw_amt.replace(".", "")
        else:
            amt_str = raw_amt.replace(",", ".")

        if not d_str:
            span_s = max(0, m_obj.start() - 50)
            span_e = min(len(text), m_obj.end() + 50)
            surr = text[span_s:span_e].lower()
            if any(w in surr for w in ["net sell", "jual bersih", "outflow", "distribusi"]):
                d_str = "net sell"
            elif any(w in surr for w in ["net buy", "beli bersih", "inflow", "akumulasi"]):
                d_str = "net buy"

        try:
            r_num = float(amt_str)
        except ValueError:
            return 0.0, "Unknown", amt_str, u_str

        if u_str in ["triliun", "trillion", "t"]:
            amt_t = r_num
        elif u_str in ["miliar", "milyar", "billion", "m", "b"]:
            amt_t = r_num / 1000.0
        else:
            amt_t = r_num

        is_s = any(w in d_str.lower() for w in ["sell", "jual", "outflow", "distribusi"])
        signed_t = -amt_t if is_s else amt_t
        dir_label = "Sell" if is_s else "Buy"
        return round(signed_t, 4), dir_label, amt_str, u_str

    parsed_matches = []
    text_lower = text.lower()
    for m in matches:
        signed_val, dir_lbl, amt_str, u_str = _parse_match_to_trillion(m)
        surround = text_lower[max(0, m.start() - 60):min(len(text_lower), m.end() + 60)]
        is_reg = any(k in surround for k in ["pasar reguler", "regular market", "papan reguler"])
        is_nego = any(k in surround for k in ["pasar negosiasi", "seluruh pasar", "all market", "total pasar", "pasar tunai", "crossing"])
        parsed_matches.append({
            "match": m,
            "net_trillion": signed_val,
            "direction": dir_lbl,
            "raw_figure": f"{amt_str} {u_str}",
            "is_regular": is_reg,
            "is_nego": is_nego,
        })

    reg_entries = [p for p in parsed_matches if p["is_regular"]]
    nego_entries = [p for p in parsed_matches if p["is_nego"] and not p["is_regular"]]

    divergence_alert = None
    if reg_entries and nego_entries:
        reg_net = reg_entries[0]["net_trillion"]
        nego_net = nego_entries[0]["net_trillion"]
        if nego_net > 0 and reg_net < 0:
            divergence_alert = f"DIVERGENCE: Net buy didorong crossing pasar negosiasi ({nego_entries[0]['raw_figure']}), namun pasar reguler net sell ({reg_entries[0]['raw_figure']})."
        elif reg_net > 0 and nego_net < 0:
            divergence_alert = f"DIVERGENCE: Pasar reguler net buy ({reg_entries[0]['raw_figure']}), namun seluruh pasar net sell akibat negosiasi."

    selected = reg_entries[0] if reg_entries else parsed_matches[0]
    net_signed_trillion = selected["net_trillion"]
    dir_str = selected["direction"]
    amount_str = selected["raw_figure"].split()[0]
    unit_str = selected["raw_figure"].split()[1] if len(selected["raw_figure"].split()) > 1 else ""

    if abs(net_signed_trillion) < threshold_trillion:
        signal = "Stagnant"
    elif net_signed_trillion >= threshold_trillion:
        signal = "Accumulation"
    else:
        signal = "Distribution"

    is_negotiated = any(k in text_lower for k in ["pasar negosiasi", "seluruh pasar", "all market", "total pasar", "pasar tunai"])
    is_regular_explicit = any(k in text_lower for k in ["pasar reguler", "regular market", "papan reguler"])
    market_scope = "all_market" if (is_negotiated and not is_regular_explicit) else "regular"

    return {
        "signal": signal,
        "net_trillion": round(net_signed_trillion, 4),
        "raw_figure": f"{amount_str} {unit_str}".strip(),
        "direction": dir_str,
        "market_scope": market_scope,
        "is_all_market": (market_scope == "all_market"),
        "regular_net_trillion": reg_entries[0]["net_trillion"] if reg_entries else (net_signed_trillion if market_scope == "regular" else None),
        "all_market_net_trillion": nego_entries[0]["net_trillion"] if nego_entries else (net_signed_trillion if market_scope == "all_market" else None),
        "divergence_alert": divergence_alert,
        "reason": "classified_successfully",
        "matched_date": matched_date,
        "target_date": target_date_str,
    }


def _split_formatted_article_bundle(text: str) -> list[str]:
    """Split concatenated format_source_records() bundles into individual article blocks."""
    cleaned = re.sub(r"\nSource IDs:\s*.*$", "", text.strip(), flags=re.MULTILINE).strip()
    blocks = [b.strip() for b in re.split(r"(?=^\[[^\]]+\]\s)", cleaned, flags=re.MULTILINE) if b.strip()]
    return blocks if len(blocks) > 1 else [text]


def classify_foreign_flow_records(
    records: list[Any],
    target_date_str: Optional[str] = None,
    threshold_trillion: float = 1.0,
    strict: bool = True,
) -> dict[str, Any]:
    """Evaluate SourceRecord items individually, preferring the first verified TRUSTED match."""
    first_failure = None
    for rec in records or []:
        block_text = (
            f"[{getattr(rec, 'published_at', None) or 'date unknown'}] {getattr(rec, 'title', '')}\n"
            f"{getattr(rec, 'summary', '')}"
        )
        res = _classify_single_foreign_flow(
            block_text,
            target_date_str=target_date_str,
            threshold_trillion=threshold_trillion,
            strict=strict,
        )
        if res.get("signal") != "Unknown":
            return res
        if first_failure is None or (res.get("reason") == "date_mismatch_rejected" and first_failure.get("reason") != "date_mismatch_rejected"):
            first_failure = res

    return first_failure or {
        "signal": "Unknown",
        "net_trillion": None,
        "raw_figure": None,
        "reason": "empty_input",
        "matched_date": None,
        "target_date": target_date_str,
    }


def classify_foreign_flow(
    text: str,
    target_date_str: Optional[str] = None,
    threshold_trillion: float = 1.0,
    strict: bool = False,
) -> dict[str, Any]:
    """Parse a Rupiah foreign flow figure and sign, applying the Rp1T threshold.

    When passed a multi-article bundle from format_source_records(), evaluates
    each article independently so one stale sidebar date does not discard valid
    same-day articles.
    """
    if not text or not isinstance(text, str):
        return _classify_single_foreign_flow(text, target_date_str, threshold_trillion, strict)

    blocks = _split_formatted_article_bundle(text)
    if len(blocks) == 1:
        return _classify_single_foreign_flow(blocks[0], target_date_str, threshold_trillion, strict)

    first_failure = None
    for block in blocks:
        res = _classify_single_foreign_flow(block, target_date_str, threshold_trillion, strict)
        if res.get("signal") != "Unknown":
            return res
        if first_failure is None or (res.get("reason") == "date_mismatch_rejected" and first_failure.get("reason") != "date_mismatch_rejected"):
            first_failure = res

    return first_failure or _classify_single_foreign_flow("", target_date_str, threshold_trillion, strict)

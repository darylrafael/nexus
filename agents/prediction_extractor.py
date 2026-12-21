import re
import json
from dataclasses import asdict

from schemas import MarketPrediction


from utils.flow import classify_foreign_flow


def _extract_section_text(text: str, section_num: int) -> str:
    """Extract strictly the text of section_num without bleeding into subsequent sections."""
    pattern = rf"###\s*{section_num}\.(.*?)(?=###\s*\d+\.|\Z)"
    match = re.search(pattern, text, re.DOTALL)
    return match.group(1) if match else ""


def _extract_signal_confidence(text: str, section_num: int) -> tuple[str | None, int | None, str | None]:
    section = _extract_section_text(text, section_num)
    if not section:
        return None, None, None

    impact_m = re.search(r"(?:Market Impact|Arah|Signal|Sentimen|Proyeksi)\s*[:*]*\s*(Bullish|Bearish|Neutral|Mixed)", section, re.IGNORECASE)
    conf_m = re.search(r"Confidence\s*[:*]*\s*(\d+)", section, re.IGNORECASE)

    if not impact_m:
        return None, None, None

    raw_signal = impact_m.group(1).capitalize()
    normalized_signal = "Neutral" if raw_signal in ["Mixed", "Neutral"] else raw_signal
    if normalized_signal not in ["Bullish", "Bearish", "Neutral"]:
        return None, None, None

    conf = max(0, min(100, int(conf_m.group(1)))) if conf_m else None
    return normalized_signal, conf, raw_signal


def _extract_overall_ihsg(text: str) -> tuple[str, int | None, str]:
    section_weights = {1: 1.25, 2: 1.0, 3: 1.0, 4: 0.75}
    signals, confs, raw_signals = [], [], []
    bullish_w = 0.0
    bearish_w = 0.0
    weighted_conf_sum = 0.0
    conf_weight_sum = 0.0

    for i in range(1, 5):
        s, c, raw_s = _extract_signal_confidence(text, i)
        if s is not None:
            signals.append(s)
            raw_signals.append(raw_s)
            eff_c = float(c) if c is not None else 50.0
            w = section_weights.get(i, 1.0) * max(0.1, eff_c / 100.0)
            if c is not None:
                confs.append(c)
                weighted_conf_sum += float(c) * w
                conf_weight_sum += w
            if s == "Bullish":
                bullish_w += w
            elif s == "Bearish":
                bearish_w += w

    if not signals:
        return "Insufficient Data", None, "Insufficient Data"

    if conf_weight_sum > 0:
        avg_conf: int | None = max(0, min(100, int(round(weighted_conf_sum / conf_weight_sum))))
    elif confs:
        avg_conf = max(0, min(100, int(round(sum(confs) / len(confs)))))
    else:
        avg_conf = None

    if bullish_w > bearish_w + 1e-9:
        overall = "Bullish"
        raw_overall = "Bullish"
    elif bearish_w > bullish_w + 1e-9:
        overall = "Bearish"
        raw_overall = "Bearish"
    else:
        overall = "Neutral"
        raw_overall = "Mixed" if ("Mixed" in raw_signals or (bullish_w > 0 and bearish_w > 0)) else "Neutral"

    return overall, avg_conf, raw_overall


def _extract_foreign_flow(text: str, target_date_str: str | None = None) -> tuple[str, str]:
    section = _extract_section_text(text, 5)
    if not section:
        return "Unknown", ""

    net_match = re.search(r"Net Buy/Sell.*?:(.*?)(?:\n|$)", section, re.IGNORECASE)
    net_raw = net_match.group(1).strip() if net_match else ""

    signal_match = re.search(r"Signal.*?:(.*?)(?:\n|$)", section, re.IGNORECASE)
    signal_stated = signal_match.group(1).strip() if signal_match else ""

    flow_result = classify_foreign_flow(section, target_date_str=target_date_str)
    if flow_result["signal"] != "Unknown":
        signal = flow_result["signal"]
    elif signal_stated:
        st_lower = signal_stated.lower()
        if "accumulation" in st_lower or "net buy" in st_lower:
            signal = "Accumulation"
        elif "distribution" in st_lower or "net sell" in st_lower:
            signal = "Distribution"
        else:
            signal = "Stagnant"
    else:
        signal = "Unknown"

    return signal, net_raw


def _extract_sector_block(text: str) -> tuple:
    match = re.search(r"###\s*6\.(.*?)(?:---|###\s*7\.)", text, re.DOTALL)
    if not match:
        return [], [], []
    section = match.group(1)

    def _clean_sector(s: str) -> str:
        s = s.strip().replace('*', '').replace('[', '').replace(']', '').strip()
        s = re.sub(r'[:\–\—\-]+$', '', s).strip()
        return s

    def _get(label: str) -> list:
        block = re.search(
            rf"\*\*{label}:\*\*(.*?)(?=\*\*(?:Bullish|Bearish|Neutral):|$)",
            section, re.DOTALL | re.IGNORECASE
        )
        if not block:
            return []
        sectors = []
        for line in block.group(1).splitlines():
            line = line.strip()
            if not line.startswith("-"):
                continue
            m = re.match(r"^-\s+(?:\[|\*\*)?([^:\—\–]+?)(?:\]|\*\*)?\s*:\s*(.*)$", line)
            if not m:
                m = re.match(r"^-\s+(?:\[|\*\*)?([^:\—\–]+?)(?:\]|\*\*)?\s+[—–]\s*(.*)$", line)
            if m:
                clean = _clean_sector(m.group(1))
                if clean:
                    sectors.append(clean)
            else:
                raw = line.lstrip("-").strip()
                colon_idx = raw.find(":")
                if colon_idx != -1:
                    clean = _clean_sector(raw[:colon_idx])
                    if clean:
                        sectors.append(clean)
        return sectors

    return _get("Bullish"), _get("Bearish"), _get("Neutral")


from collections import Counter

_IDX_TICKERS_CACHE: set[str] | None = None

TICKER_STOPLIST = {
    "IHSG", "FROM", "DATA", "WITH", "THIS", "THAT", "EACH", "ONLY",
    "THAN", "WHEN", "THEN", "OPEN", "HIGH", "WILL", "ALSO", "INTO",
    "MORE", "MOST", "NEXT", "BEEN", "HAVE", "WERE", "BULL", "BEAR",
    "BANK", "FLOW", "DROP", "RATE", "REAL", "NETT", "SELL", "NEWS",
    "ASIA", "IDXR", "USDA", "DATE", "XRPL", "HTTP", "JSON", "POST",
    "RISK", "COST", "PEAK", "SLOW", "FAST", "SPOT", "NONE", "NULL",
    "INFO", "VIEW", "LINK", "TRUE", "CODE", "PAGE", "LQ45", "BEII",
    "IDRR", "USDD", "CPOO", "WIBB", "WALL", "DOWW", "TECH", "GOOD",
    "FOOD", "HOME", "CARE", "BEST", "EAST", "LIFE", "SAFE", "STAR",
    "GOLD", "COAL", "TIME", "YEAR", "WEEK", "DAYS", "PORT", "SAAT",
    "PADA", "DARI", "OLEH", "AKAN", "YANG", "JIKA", "AGAR", "BISA",
    "KINI", "LALU", "KITA", "KAMI", "MERE", "SEGI", "LUAR", "TREN",
    "SENT", "RUPS", "EMIT", "INDO", "NOTE"
}


def get_idx_universe() -> set[str]:
    global _IDX_TICKERS_CACHE
    if _IDX_TICKERS_CACHE is None:
        from core.paths import get_data_dir
        p = get_data_dir() / "idx_tickers.json"
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                _IDX_TICKERS_CACHE = set(data.get("tickers", []))
            except Exception:
                _IDX_TICKERS_CACHE = set()
        else:
            _IDX_TICKERS_CACHE = set()
    return _IDX_TICKERS_CACHE


AMBIGUOUS_IDX_TICKERS = frozenset({
    "BUMI", "BUKA", "AMAN", "MATA", "AUTO", "HERO", "KOTA", "FAST", "BIRD", "LIFE",
    "MAIN", "JAYA", "MEGA", "NUSA", "PADA", "PANI", "RASA", "RODA", "SARI", "SHIP",
    "SINI", "SOLA", "SURE", "TRUE", "UANG", "UNIT", "WIFI", "ZONE", "BOLA", "CAMP",
    "CASH", "CITY", "DATA", "EAST", "EDGE", "FILM", "FOOD", "GOLD", "GOOD", "HOME",
    "IDEA", "KAYA", "KING", "LAJU", "LAND", "LINK", "LUCK", "MARI", "MASA", "META",
    "MIND", "NICE", "NINE", "NOTE", "PACK", "PLAN", "POOL", "PURE", "REAL", "RISE",
    "ROCK", "SAFE", "SALE", "SAMA", "SATU", "SEMA", "STAR", "TECH", "TIME", "TOPS",
    "TOUR", "TUNE", "VIVA", "WIDE", "WOOD", "WORK", "YELO",
})

_STRUCTURED_TICKER_LINE_RE = re.compile(
    r"(?:affected\s+stocks|monitored\s+stocks|focus\s+tickers|watchlist|tickers|"
    r"top\s+accumulated(?:\s+stocks)?|top\s+distributed(?:\s+stocks)?)\s*[:*]",
    re.IGNORECASE,
)

_EQUITY_CUE_PREFIX_RE = re.compile(
    r"(?:\b(?:saham|emiten|kode|ticker|tbk)\b|\bPT\.?\s+[A-Za-z0-9\s.&]{2,25})$",
    re.IGNORECASE,
)


def extract_tickers_from_text(
    text: str,
    valid_tickers: set[str] | None = None,
    max_tickers: int = 10,
) -> list[str]:
    """Extract valid IDX tickers from text with context disambiguation for ambiguous words.

    - Always requires uppercase [A-Z]{4}.
    - Strips URLs and src_... citation tokens before matching.
    - Tickers in AMBIGUOUS_IDX_TICKERS (e.g. BUMI, BUKA, AMAN, MATA) are accepted ONLY in
      explicit equity contexts (structured ticker field line, BUMI.JK, IDX:BUMI, $BUMI,
      (BUMI), or preceded by saham/emiten/kode/ticker/PT ...).
    """
    if not text:
        return []
    universe = valid_tickers if valid_tickers is not None else get_idx_universe()
    valid_candidates: list[str] = []

    for line in text.splitlines():
        if not line.strip():
            continue
        # Remove URLs and citation IDs so uppercase path segments never trigger false positives
        cleaned_line = re.sub(r"https?://\S+", " ", line)
        cleaned_line = re.sub(r"\bsrc_[a-zA-Z0-9_-]+\b", " ", cleaned_line)
        is_structured_line = bool(_STRUCTURED_TICKER_LINE_RE.search(cleaned_line))

        for m in re.finditer(r"(?<![A-Za-z0-9_])([A-Z]{4})(?![A-Za-z0-9_])", cleaned_line):
            tok = m.group(1)
            if tok in TICKER_STOPLIST:
                continue
            if universe and tok not in universe:
                continue

            if tok in AMBIGUOUS_IDX_TICKERS:
                start, end = m.start(1), m.end(1)
                prefix_window = cleaned_line[max(0, start - 32):start]
                suffix_window = cleaned_line[end:min(len(cleaned_line), end + 6)]
                char_before = cleaned_line[start - 1] if start > 0 else ""
                char_after = cleaned_line[end] if end < len(cleaned_line) else ""

                explicit_notation = (
                    suffix_window.startswith(".JK")
                    or prefix_window.upper().endswith("IDX:")
                    or char_before == "$"
                    or (char_before == "(" and char_after == ")")
                )
                has_equity_cue = bool(_EQUITY_CUE_PREFIX_RE.search(prefix_window.rstrip(" :(-")))
                if not (is_structured_line or explicit_notation or has_equity_cue):
                    continue

            valid_candidates.append(tok)

    if not valid_candidates:
        return []

    counts = Counter(valid_candidates)
    ranked = sorted(counts.keys(), key=lambda t: (-counts[t], t))
    return ranked[:max_tickers]


def _extract_tickers(text: str, max_tickers: int = 10) -> list[str]:
    """Extract valid IDX tickers from text using context-aware disambiguation."""
    return extract_tickers_from_text(text, valid_tickers=get_idx_universe(), max_tickers=max_tickers)


def extract_ticker_reasons(text: str, tickers: list[str]) -> dict[str, str]:
    """Extract a one-line clean context reason for each ticker from the brief."""
    reasons = {}
    lines = text.splitlines()
    for t in tickers:
        found_reason = ""
        for line in lines:
            line_clean = line.strip().replace("*", "").replace("#", "")
            if t in line_clean:
                cleaned = re.sub(r'\[.*?\]', '', line_clean).strip()
                cleaned = re.sub(r'\s+', ' ', cleaned)
                if len(cleaned) > 10:
                    found_reason = cleaned[:120]
                    break
        reasons[t] = found_reason or "Catalyst identified in market brief."
    return reasons


def _extract_key_risk(text: str) -> str:
    match = re.search(r"###\s*7\..*?-\s+(.*?)(?:---|$)", text, re.DOTALL)
    return match.group(1).strip()[:300] if match else ""


def _extract_commodity_signals(text: str) -> dict:
    match = re.search(r"###\s*3\.(.*?)(?:---|###\s*4\.)", text, re.DOTALL)
    if not match:
        return {}
    section = match.group(1)
    commodities = {}
    for name in ["Oil", "Coal", "CPO", "Nickel", "Natural Gas"]:
        m = re.search(rf"{name}.*?(Bullish|Bearish|Neutral)", section, re.IGNORECASE)
        if m:
            commodities[name] = m.group(1)
    return commodities


def _extract_source_ids(text: str) -> list:
    return sorted(set(re.findall(r"\bsrc_[a-f0-9]{10}\b", text)))


def extract_predictions(
    brief_text: str,
    date: str,
    prediction_status: str | None = None,
    degraded_reasons: list[str] | None = None,
    target_session_wib: str | None = None,
    as_of_wib: str | None = None,
    source_stats: dict | None = None,
) -> "MarketPrediction":
    reasons = list(degraded_reasons or [])
    if not brief_text or not str(brief_text).strip():
        if "empty_brief" not in reasons:
            reasons.append("empty_brief")
        return MarketPrediction(
            date=date,
            ihsg_signal="Insufficient Data",
            ihsg_confidence=None,
            foreign_flow_signal="Unavailable",
            foreign_flow_net="",
            raw_ihsg_signal="Insufficient Data",
            calibrated_confidence=None,
            prediction_status="insufficient_data",
            degraded_reasons=reasons,
            target_session_wib=target_session_wib,
            as_of_wib=as_of_wib,
            source_stats=dict(source_stats or {}),
        )

    ihsg_signal, ihsg_conf, raw_ihsg = _extract_overall_ihsg(brief_text)
    ff_signal, ff_net                 = _extract_foreign_flow(brief_text, target_date_str=date)
    bull, bear, neutral               = _extract_sector_block(brief_text)

    if ihsg_signal == "Insufficient Data":
        if "no_parsed_signals" not in reasons:
            reasons.append("no_parsed_signals")
        return MarketPrediction(
            date=date,
            ihsg_signal="Insufficient Data",
            ihsg_confidence=None,
            foreign_flow_signal="Unavailable" if ff_signal == "Unknown" else ff_signal,
            foreign_flow_net=ff_net,
            sector_bullish=[s.strip() for s in bull],
            sector_bearish=[s.strip() for s in bear],
            sector_neutral=[s.strip() for s in neutral],
            recommended_tickers=_extract_tickers(brief_text),
            key_risk=_extract_key_risk(brief_text),
            commodities_predicted=_extract_commodity_signals(brief_text),
            evidence_ids=_extract_source_ids(brief_text),
            raw_ihsg_signal="Insufficient Data",
            calibrated_confidence=None,
            prediction_status="insufficient_data",
            degraded_reasons=reasons,
            target_session_wib=target_session_wib,
            as_of_wib=as_of_wib,
            source_stats=dict(source_stats or {}),
        )

    from utils.stats import compute_empirical_calibrated_confidence
    from core.paths import get_memory_dir

    dir_correct = 0
    dir_scorable = 0
    stats_file = get_memory_dir() / "nexus_stats.json"
    if stats_file.exists():
        try:
            st = json.loads(stats_file.read_text(encoding="utf-8"))
            dir_correct = int(st.get("direction_correct_count") or 0)
            dir_scorable = int(st.get("direction_scorable_sessions") or 0)
        except Exception:
            pass

    cal_info = compute_empirical_calibrated_confidence(
        direction_correct=dir_correct,
        direction_scorable=dir_scorable,
        stated_confidence_pct=ihsg_conf if ihsg_conf is not None else 50,
    )
    calibrated_conf = cal_info["calibrated_confidence_pct"]
    eff_status = prediction_status or ("degraded" if reasons else "ok")

    return MarketPrediction(
        date=date,
        ihsg_signal=ihsg_signal,
        ihsg_confidence=ihsg_conf,
        foreign_flow_signal=ff_signal,
        foreign_flow_net=ff_net,
        sector_bullish=[s.strip() for s in bull],
        sector_bearish=[s.strip() for s in bear],
        sector_neutral=[s.strip() for s in neutral],
        recommended_tickers=_extract_tickers(brief_text),
        key_risk=_extract_key_risk(brief_text),
        commodities_predicted=_extract_commodity_signals(brief_text),
        evidence_ids=_extract_source_ids(brief_text),
        raw_ihsg_signal=raw_ihsg,
        calibrated_confidence=calibrated_conf,
        prediction_status=eff_status,
        degraded_reasons=reasons,
        target_session_wib=target_session_wib,
        as_of_wib=as_of_wib,
        source_stats=dict(source_stats or {}),
    )


def prediction_to_json(pred: "MarketPrediction") -> str:
    return json.dumps(asdict(pred), ensure_ascii=False, indent=2)

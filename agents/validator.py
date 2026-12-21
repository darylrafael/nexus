import logging
import re
from typing import Any, Optional
from agents.economics_engine import COMMODITY_LOGIC

logger = logging.getLogger("nexus.validator")


def build_commodity_context(commodity_text: str) -> str:
    """Inject correct producer/consumer logic into commodity data using unified COMMODITY_LOGIC."""
    context = commodity_text + "\n\n## Commodity Economics Rules (DO NOT REVERSE):\n"
    for commodity, data in COMMODITY_LOGIC.items():
        producers = data.get("producers", "")
        consumers = data.get("consumers", "")
        context += f"- {commodity}: Producers (benefit from price rise) = {producers}. Consumers (hurt by price rise) = {consumers}.\n"
    return context


# --- 2. Numeric-Consistency Checker (Bilingual: ID & EN) ---
POSITIVE_TERMS = [
    "naik", "menguat", "mengalami kenaikan", "kenaikan", "lonjakan", "menguat sebesar",
    "rose", "rise", "gained", "gain", "climbed", "rallied", "uptick", "increased", "jumped"
]

NEGATIVE_TERMS = [
    "turun", "melemah", "merosot", "tertekan", "anjlok", "penurunan", "melemah sebesar",
    "fell", "dropped", "declined", "slid", "slipped", "weakened", "lost", "dipped"
]


_ID_POSITIVE_SURPRISE_RE = re.compile(
    r"(?:turun|melemah|susut|koreksi|terkoreksi).{0,55}"
    r"(?:di\s+atas\s+konsensus|di\s+atas\s+ekspektasi|melampaui\s+konsensus|"
    r"melampaui\s+estimasi|lebih\s+baik\s+dari\s+perkiraan)",
    re.IGNORECASE,
)
_ID_POSITIVE_REDUCTION_RE = re.compile(
    r"(?:rugi|kerugian|beban|utang|inflasi|defisit|npl).{0,35}"
    r"(?:turun|menyusut|berkurang|melandai|menyempit|membaik)",
    re.IGNORECASE,
)
_ID_MILD_MOVE_RE = re.compile(
    r"\b(?:melemah\s+terbatas|terkoreksi\s+tipis|menguat\s+terbatas|naik\s+terbatas|stagnan\s+cenderung)\b",
    re.IGNORECASE,
)
_ID_NEGATED_BULLISH_RE = re.compile(
    r"\b(?:gagal\s+menguat|batal\s+naik|tidak\s+jadi\s+naik|urung\s+menguat|terhenti\s+reli)\b",
    re.IGNORECASE,
)
_ID_NEGATED_BEARISH_RE = re.compile(
    r"\b(?:tidak\s+lagi\s+tertekan|meredanya\s+tekanan|reda\s+tekanan|berbalik\s+menguat)\b",
    re.IGNORECASE,
)


def detect_indonesian_financial_nuance(sentence: str) -> Optional[str]:
    """Detect Indonesian financial nuance / negation phrases that invert naive polarity."""
    if not sentence:
        return None
    if _ID_POSITIVE_SURPRISE_RE.search(sentence):
        return "positive_surprise"
    if _ID_POSITIVE_REDUCTION_RE.search(sentence):
        return "positive_reduction"
    if _ID_MILD_MOVE_RE.search(sentence):
        return "mild_move"
    if _ID_NEGATED_BULLISH_RE.search(sentence):
        return "negated_bullish"
    if _ID_NEGATED_BEARISH_RE.search(sentence):
        return "negated_bearish"
    return None


def check_numeric_consistency(
    text: str,
    reference_data: Optional[dict[str, Any]] = None
) -> list[dict[str, Any]]:
    """Verify sign/direction word consistency per clause in Indonesian and English.

    FLAGS inconsistencies rather than mutating LLM text silently.
    Checks clause-level to avoid false positives on compound contrast sentences
    and Indonesian financial nuance/negation phrases.
    """
    flags: list[dict[str, Any]] = []
    lines = text.splitlines()
    clause_splitter = re.compile(
        r"(?:,\s*(?:sementara|sedangkan|meskipun|walau|walaupun|namun|tetapi|sedang|while|whereas|although|despite)\b|;\s*|(?<!\d)\.\s+|\s+[—–]\s+)",
        re.IGNORECASE,
    )

    for line_idx, line in enumerate(lines, 1):
        line_clean = line.strip()
        if not line_clean:
            continue

        clauses = [c.strip() for c in clause_splitter.split(line_clean) if c and c.strip()]
        if not clauses:
            clauses = [line_clean]

        flagged_sign_on_line = False
        flagged_ref_entities: set[str] = set()

        for clause in clauses:
            nuance = detect_indonesian_financial_nuance(clause)
            if nuance in ("positive_surprise", "positive_reduction", "mild_move", "negated_bullish", "negated_bearish"):
                continue

            clause_lower = clause.lower()
            has_negative_pct = bool(re.search(r'[‑\-]\s*\d+(?:[.,]\d+)?\s*%', clause))
            has_positive_pct = bool(re.search(r'\+\s*\d+(?:[.,]\d+)?\s*%', clause))

            has_pos_term = any(re.search(r'\b' + re.escape(term) + r'\b', clause_lower) for term in POSITIVE_TERMS)
            has_neg_term = any(re.search(r'\b' + re.escape(term) + r'\b', clause_lower) for term in NEGATIVE_TERMS)

            if not flagged_sign_on_line and has_negative_pct and has_pos_term and not has_neg_term:
                flag = {
                    "type": "sign_contradiction",
                    "line_number": line_idx,
                    "line": line_clean,
                    "issue": "Positive direction term used with negative percentage",
                }
                logger.warning("Numeric consistency flag: %s in line: %s", flag["issue"], line_clean)
                flags.append(flag)
                flagged_sign_on_line = True

            elif not flagged_sign_on_line and has_positive_pct and has_neg_term and not has_pos_term:
                flag = {
                    "type": "sign_contradiction",
                    "line_number": line_idx,
                    "line": line_clean,
                    "issue": "Negative direction term used with positive percentage",
                }
                logger.warning("Numeric consistency flag: %s in line: %s", flag["issue"], line_clean)
                flags.append(flag)
                flagged_sign_on_line = True

            if reference_data:
                for entity, ref_val in reference_data.items():
                    if entity in flagged_ref_entities or ref_val is None or not isinstance(ref_val, (int, float)):
                        continue
                    if entity.lower() in clause_lower:
                        if ref_val > 0.1 and has_neg_term and not has_pos_term:
                            flag = {
                                "type": "reference_data_contradiction",
                                "entity": entity,
                                "reference_value": ref_val,
                                "line_number": line_idx,
                                "line": line_clean,
                                "issue": f"{entity} is positive ({ref_val:+.2f}%) in data, but line uses negative term",
                            }
                            logger.warning("Numeric consistency flag: %s", flag["issue"])
                            flags.append(flag)
                            flagged_ref_entities.add(entity)
                        elif ref_val < -0.1 and has_pos_term and not has_neg_term:
                            flag = {
                                "type": "reference_data_contradiction",
                                "entity": entity,
                                "reference_value": ref_val,
                                "line_number": line_idx,
                                "line": line_clean,
                                "issue": f"{entity} is negative ({ref_val:+.2f}%) in data, but line uses positive term",
                            }
                            logger.warning("Numeric consistency flag: %s", flag["issue"])
                            flags.append(flag)
                            flagged_ref_entities.add(entity)

    return flags


def validate(text: str, reference_data: Optional[dict[str, Any]] = None) -> str:
    """Run non-destructive validation pass.

    Never mutates LLM text silently; checks consistency and logs any
    detected flags.
    """
    flags = check_numeric_consistency(text, reference_data)
    if flags:
        print(f"  [validator] ⚠️ Flagged {len(flags)} directional/numeric inconsistencies (text not mutated).")
    else:
        print("  [validator] ✅ Directional and numeric language consistent.")
    return text


# Backwards compatibility alias
_STOPWORD_ACRONYMS = frozenset({
    "IHSG", "NONE", "NULL", "DATA", "TRUE", "OPEC", "FOMC", "THE", "AND", "FOR",
    "WITH", "FROM", "FLAT", "HIGH", "LOWS", "OPEN", "IDR", "USD", "CPO", "LME",
    "WTI", "BBM", "PDB", "GDP", "YOY", "QOQ", "MOM", "IDX", "BEI", "OJK", "LPS",
    "APBN", "TKDN", "UMKM", "BUMN", "DPR", "KPK", "PLN", "ASIA", "WALL", "HOLD",
    "WAIT", "MORE", "RATE", "BANK", "COAL", "GOLD", "TECH", "RISK", "NEWS", "FLOW",
    "SELL", "BULL", "BEAR", "LONG", "SPOT", "BPS", "ETF", "IPO", "RUPS", "DIV",
    "ONLY", "WHEN", "THIS", "THAT", "YANG", "DARI", "PADA", "AKAN", "BISA", "LQ45",
})


def check_source_citations(
    text: str,
    valid_source_ids: Any = None,
) -> list[dict[str, Any]]:
    """Verify that every cited Source ID (src_...) exists in valid_source_ids.

    When valid_source_ids is empty (e.g. mocked tests with src_001), only flag
    realistic 8-20 hex Source IDs so hallucinated SHA1 citations when Tavily
    returned no sources are still blocked.
    """
    if valid_source_ids is None:
        return []
    allowed_ids = set(valid_source_ids.keys()) if isinstance(valid_source_ids, dict) else set(valid_source_ids)
    pattern = r"\bsrc_[a-zA-Z0-9_]{3,20}\b" if allowed_ids else r"\bsrc_[a-fA-F0-9]{8,20}\b"

    flags: list[dict[str, Any]] = []
    for line_idx, line in enumerate(text.splitlines(), 1):
        for sid in re.findall(pattern, line):
            if sid not in allowed_ids:
                flag = {
                    "type": "hallucinated_source_id",
                    "source_id": sid,
                    "line_number": line_idx,
                    "line": line.strip(),
                    "issue": f"Cited Source ID '{sid}' does not exist in retrieved source registry",
                }
                logger.warning("Grounding flag: %s", flag["issue"])
                flags.append(flag)
    return flags


def check_ticker_grounding(
    text: str,
    allowed_context: str = "",
) -> list[dict[str, Any]]:
    """Verify that 4-letter IDX tickers cited on stock/sector lines exist in provided context."""
    if not allowed_context:
        return []
    context_tickers = set(re.findall(r"\b[A-Z]{4}\b", allowed_context))
    flags: list[dict[str, Any]] = []
    in_sector_section = False

    for line_idx, line in enumerate(text.splitlines(), 1):
        line_clean = line.strip()
        if line_clean.startswith("### "):
            in_sector_section = "sector" in line_clean.lower()

        line_lower = line_clean.lower()
        target_slice = None
        if any(marker in line_lower for marker in ("affected stocks", "top accumulated", "top distributed")):
            target_slice = line_clean
        elif in_sector_section and line_clean.startswith("-"):
            if "—" in line_clean:
                target_slice = line_clean.rsplit("—", 1)[1]
            elif "–" in line_clean:
                target_slice = line_clean.rsplit("–", 1)[1]

        if not target_slice:
            continue

        from agents.prediction_extractor import extract_tickers_from_text
        for tok in extract_tickers_from_text(target_slice, valid_tickers=set(), max_tickers=50):
            if tok in _STOPWORD_ACRONYMS:
                continue
            if tok not in context_tickers:
                flag = {
                    "type": "ungrounded_ticker",
                    "ticker": tok,
                    "line_number": line_idx,
                    "line": line_clean,
                    "issue": f"Ticker '{tok}' is not grounded in provided market context",
                }
                logger.warning("Grounding flag: %s", flag["issue"])
                flags.append(flag)
    return flags


def check_bias_and_confidence(
    text: str,
    reference_data: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """Check for overconfidence (>75% ceiling) and one-sided directional bias contradicting mixed data."""
    flags: list[dict[str, Any]] = []
    section_signals: list[str] = []

    for line_idx, line in enumerate(text.splitlines(), 1):
        line_clean = line.strip()
        conf_m = re.search(r"Confidence\s*[:*]*\s*(\d+)\s*%?", line_clean, re.IGNORECASE)
        if conf_m and any(k in line_clean.lower() for k in ("market impact", "signal", "arah", "sentimen")):
            conf_val = int(conf_m.group(1))
            if conf_val > 75:
                flag = {
                    "type": "overconfidence_bias",
                    "confidence": conf_val,
                    "line_number": line_idx,
                    "line": line_clean,
                    "issue": f"Confidence {conf_val}% exceeds institutional calibration ceiling of 75%",
                }
                logger.warning("Bias flag: %s", flag["issue"])
                flags.append(flag)

        sig_m = re.search(r"(?:Market Impact|Signal)\s*[:*]*\s*(Bullish|Bearish|Neutral)", line_clean, re.IGNORECASE)
        if sig_m:
            section_signals.append(sig_m.group(1).capitalize())

    if len(section_signals) >= 3 and len(set(section_signals)) == 1 and section_signals[0] in ("Bullish", "Bearish"):
        if reference_data:
            numeric_vals = [v for v in reference_data.values() if isinstance(v, (int, float))]
            has_pos = any(v > 0.5 for v in numeric_vals)
            has_neg = any(v < -0.5 for v in numeric_vals)
            if has_pos and has_neg:
                flag = {
                    "type": "directional_bias",
                    "line_number": 1,
                    "line": f"Uniform {section_signals[0]} across {len(section_signals)} sections",
                    "issue": f"Uniform {section_signals[0]} bias across all sections despite mixed underlying reference data",
                }
                logger.warning("Bias flag: %s", flag["issue"])
                flags.append(flag)

    return flags


def validate_brief_grounding(
    text: str,
    reference_data: Optional[dict[str, Any]] = None,
    valid_source_ids: Any = None,
    allowed_context: str = "",
) -> list[dict[str, Any]]:
    """Run all deterministic accuracy, citation, ticker-grounding, and bias checks."""
    flags = check_numeric_consistency(text, reference_data=reference_data)
    flags.extend(check_source_citations(text, valid_source_ids=valid_source_ids))
    flags.extend(check_ticker_grounding(text, allowed_context=allowed_context))
    flags.extend(check_bias_and_confidence(text, reference_data=reference_data))
    return flags


def sanitize_hallucinated_citations_and_confidence(
    text: str,
    valid_source_ids: Any = None,
) -> str:
    """Strip unverified Source IDs cleanly and clamp directional signal Confidence lines to <=75%."""
    out = text
    if valid_source_ids is not None:
        allowed_ids = set(valid_source_ids.keys()) if isinstance(valid_source_ids, dict) else set(valid_source_ids)
        pattern = r"\bsrc_[a-zA-Z0-9_]{3,20}\b" if allowed_ids else r"\bsrc_[a-fA-F0-9]{8,20}\b"

        def _replace_sid(m: re.Match) -> str:
            sid = m.group(0)
            return sid if sid in allowed_ids else ""

        out = re.sub(pattern, _replace_sid, out)
        # Clean orphaned commas/empty brackets caused by stripping fake IDs while preserving newlines
        out = re.sub(r"[\(\[]\s*,*\s*[\)\]]", "", out)
        out = re.sub(r",\s*(?=[\)\]])", "", out)
        out = re.sub(r"\(\s*,\s*", "(", out)
        out = re.sub(r"\[\s*,\s*", "[", out)
        out = re.sub(r"[ \t]{2,}", " ", out)
        out = re.sub(r"[ \t]+([.,;:!?])", r"\1", out)

    def _clamp_conf_line(line: str) -> str:
        if not any(k in line.lower() for k in ("market impact", "signal", "arah", "sentimen")):
            return line
        return re.sub(
            r"(Confidence\s*[:*]*\s*)(\d+)(\s*%?)",
            lambda m: f"{m.group(1)}{min(int(m.group(2)), 75)}{m.group(3)}",
            line,
            flags=re.IGNORECASE,
        )

    out = "\n".join(_clamp_conf_line(ln) for ln in out.splitlines())
    if text.endswith("\n"):
        out += "\n"
    return out


validate_predictions_post_hoc = validate

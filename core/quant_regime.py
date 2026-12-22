"""Deterministic, strictly causal quantitative regime features and walk-forward calibration."""

from __future__ import annotations

import math
from typing import Any

_VALID_CLASSES = ("Bullish", "Bearish", "Neutral")


def _clean_positive_series(values: list[Any] | None) -> list[float]:
    if not values:
        return []
    cleaned: list[float] = []
    for v in values:
        if v is None:
            continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(f) and f > 0:
            cleaned.append(f)
    return cleaned


def _compute_rsi(closes: list[float], period: int = 14) -> float | None:
    if len(closes) < period + 1:
        return None
    deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(d, 0.0) for d in deltas]
    losses = [max(-d, 0.0) for d in deltas]

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for g, loss in zip(gains[period:], losses[period:]):
        avg_gain = ((avg_gain * (period - 1)) + g) / period
        avg_loss = ((avg_loss * (period - 1)) + loss) / period

    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0.0 else 50.0
    rs = avg_gain / avg_loss
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def _compute_streak_days(closes: list[float]) -> int:
    if len(closes) < 2:
        return 0
    streak = 0
    direction = 0
    for i in range(len(closes) - 1, 0, -1):
        diff = closes[i] - closes[i - 1]
        if diff > 0:
            step = 1
        elif diff < 0:
            step = -1
        else:
            break
        if direction == 0:
            direction = step
            streak = step
        elif step == direction:
            streak += step
        else:
            break
    return streak


def _compute_realized_vol_pct(closes: list[float], window: int = 14) -> float | None:
    if len(closes) < window + 1:
        return None
    recent = closes[-(window + 1):]
    rets = [math.log(recent[i] / recent[i - 1]) for i in range(1, len(recent))]
    if len(rets) < 2:
        return None
    mean_r = sum(rets) / len(rets)
    variance = sum((r - mean_r) ** 2 for r in rets) / (len(rets) - 1)
    return round(math.sqrt(variance) * math.sqrt(252.0) * 100.0, 2)


def compute_quant_regime_features(
    ihsg_closes: list[Any],
    usdidr_closes: list[Any] | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Compute strictly causal T-1 quantitative regime metrics from ordered daily closes."""
    closes = _clean_positive_series(ihsg_closes)
    if len(closes) < 6:
        return {
            "status": "insufficient_data",
            "as_of_date": as_of_date,
            "sample_size": len(closes),
            "reason": "fewer_than_6_valid_closes",
        }

    latest = closes[-1]
    ret_1d_pct = round(((closes[-1] - closes[-2]) / closes[-2]) * 100.0, 2)
    ret_5d_pct = round(((closes[-1] - closes[-6]) / closes[-6]) * 100.0, 2)
    ret_20d_pct = round(((closes[-1] - closes[-21]) / closes[-21]) * 100.0, 2) if len(closes) >= 21 else None

    ma5 = round(sum(closes[-5:]) / 5.0, 2)
    ma20 = round(sum(closes[-20:]) / 20.0, 2) if len(closes) >= 20 else None
    ma5_vs_ma20_pct = round(((ma5 - ma20) / ma20) * 100.0, 2) if (ma20 is not None and ma20 > 0) else None

    rsi_14 = _compute_rsi(closes, period=14)
    streak_days = _compute_streak_days(closes)
    realized_vol_14d_pct = _compute_realized_vol_pct(closes, window=14)

    fx_closes = _clean_positive_series(usdidr_closes)
    usdidr_ret_5d_pct = (
        round(((fx_closes[-1] - fx_closes[-6]) / fx_closes[-6]) * 100.0, 2)
        if len(fx_closes) >= 6
        else None
    )

    if ma5_vs_ma20_pct is not None and ret_20d_pct is not None:
        if ma5_vs_ma20_pct >= 0.75 and ret_20d_pct > 0:
            regime_label = "uptrend"
        elif ma5_vs_ma20_pct <= -0.75 and ret_20d_pct < 0:
            regime_label = "downtrend"
        else:
            regime_label = "choppy_range"
    else:
        regime_label = "choppy_range"

    if ret_1d_pct >= 0.25:
        persistence_1d_signal = "Bullish"
    elif ret_1d_pct <= -0.25:
        persistence_1d_signal = "Bearish"
    else:
        persistence_1d_signal = "Neutral"

    if (rsi_14 is not None and rsi_14 <= 32.0) or ret_5d_pct <= -3.5:
        overextension_flag = "oversold_bounce_risk"
    elif (rsi_14 is not None and rsi_14 >= 68.0) or ret_5d_pct >= 3.5:
        overextension_flag = "overbought_pullback_risk"
    else:
        overextension_flag = "normal"

    return {
        "status": "ok",
        "as_of_date": as_of_date,
        "sample_size": len(closes),
        "latest_close": round(latest, 2),
        "ret_1d_pct": ret_1d_pct,
        "ret_5d_pct": ret_5d_pct,
        "ret_20d_pct": ret_20d_pct,
        "ma5": ma5,
        "ma20": ma20,
        "ma5_vs_ma20_pct": ma5_vs_ma20_pct,
        "rsi_14": rsi_14,
        "streak_days": streak_days,
        "realized_vol_14d_pct": realized_vol_14d_pct,
        "usdidr_ret_5d_pct": usdidr_ret_5d_pct,
        "regime_label": regime_label,
        "persistence_1d_signal": persistence_1d_signal,
        "overextension_flag": overextension_flag,
    }


def calibrate_confidence_bayesian(
    raw_conf_pct: float | None,
    prior_hits: int,
    prior_total: int,
    prior_strength: float = 12.0,
    max_ceiling: float = 75.0,
) -> float:
    """Strictly causal expanding-window shrinkage estimator against overconfident LLM scores."""
    raw_p = 0.50 if raw_conf_pct is None else max(0.0, min(1.0, float(raw_conf_pct) / 100.0))
    denom = max(float(prior_total) + float(prior_strength), 1.0)
    p_prior = (max(0, int(prior_hits)) + 0.5 * float(prior_strength)) / denom
    blended_pct = (0.35 * raw_p + 0.65 * p_prior) * 100.0
    return round(max(40.0, min(float(max_ceiling), blended_pct)), 2)


def _normalize_signal(val: Any) -> str | None:
    if not isinstance(val, str):
        return None
    s = val.strip().lower()
    if s in ("bullish", "up", "positive"):
        return "Bullish"
    if s in ("bearish", "down", "negative"):
        return "Bearish"
    if s in ("neutral", "flat", "sideways"):
        return "Neutral"
    return None


def _is_hit(predicted: str | None, actual: str | None) -> bool:
    return predicted is not None and actual is not None and predicted == actual


def run_walk_forward_backtest(
    sessions: list[dict[str, Any]],
    min_warmup: int = 10,
) -> dict[str, Any]:
    """Run expanding-window strictly causal walk-forward evaluation across historical sessions."""
    normalized: list[dict[str, Any]] = []
    for row in sessions:
        if not isinstance(row, dict):
            continue
        pred = _normalize_signal(row.get("predicted") or row.get("ihsg_predicted"))
        actual = _normalize_signal(row.get("actual") or row.get("ihsg_actual"))
        d_str = str(row.get("date") or "")
        if not d_str or pred is None or actual is None:
            continue
        raw_pct = row.get("actual_change_pct")
        if raw_pct is None:
            raw_pct = row.get("ihsg_actual_pct")
        try:
            pct_val = float(raw_pct) if raw_pct is not None else None
        except (TypeError, ValueError):
            pct_val = None
        if pct_val is not None and not math.isfinite(pct_val):
            pct_val = None

        raw_conf = row.get("confidence")
        if raw_conf is None:
            raw_conf = row.get("ihsg_confidence")
        try:
            conf_val = float(raw_conf) if raw_conf is not None else None
        except (TypeError, ValueError):
            conf_val = None
        if conf_val is not None and not math.isfinite(conf_val):
            conf_val = None

        normalized.append({
            "date": d_str,
            "predicted": pred,
            "actual": actual,
            "actual_change_pct": pct_val,
            "confidence": conf_val,
        })

    normalized.sort(key=lambda r: r["date"])
    total = len(normalized)

    confusion: dict[str, dict[str, int]] = {
        p_cls: {a_cls: 0 for a_cls in _VALID_CLASSES} for p_cls in _VALID_CLASSES
    }
    long_only_bps = 0.0
    for row in normalized:
        confusion[row["predicted"]][row["actual"]] += 1
        if row["predicted"] == "Bullish" and row["actual_change_pct"] is not None:
            long_only_bps += row["actual_change_pct"] * 100.0

    per_class_precision: dict[str, dict[str, Any]] = {}
    for cls in _VALID_CLASSES:
        cls_total = sum(confusion[cls].values())
        cls_hits = confusion[cls][cls]
        per_class_precision[cls] = {
            "hits": cls_hits,
            "total": cls_total,
            "hit_rate_pct": round((cls_hits / cls_total) * 100.0, 1) if cls_total > 0 else None,
        }

    warmup = max(0, min(int(min_warmup), total))
    oos_rows: list[dict[str, Any]] = []

    llm_hits = 0
    bear_hits = 0
    bull_hits = 0
    persist_hits = 0
    mr5_hits = 0
    mr5_total = 0

    raw_brier_terms: list[float] = []
    cal_brier_terms: list[float] = []

    for t in range(warmup, total):
        prior = normalized[:t]
        cur = normalized[t]
        hit = 1 if _is_hit(cur["predicted"], cur["actual"]) else 0

        llm_hits += hit
        if cur["actual"] == "Bearish":
            bear_hits += 1
        if cur["actual"] == "Bullish":
            bull_hits += 1

        if t >= 1 and normalized[t - 1]["actual"] == cur["actual"]:
            persist_hits += 1

        if t >= 5:
            prior_5_rets = [r["actual_change_pct"] for r in normalized[t - 5:t] if r["actual_change_pct"] is not None]
            if len(prior_5_rets) == 5:
                cum_5d = sum(prior_5_rets)
                if abs(cum_5d) >= 0.25:
                    mr5_pred = "Bearish" if cum_5d > 0 else "Bullish"
                else:
                    mr5_pred = "Neutral"
                mr5_total += 1
                if mr5_pred == cur["actual"]:
                    mr5_hits += 1

        prior_hits = sum(1 for r in prior if _is_hit(r["predicted"], r["actual"]))
        prior_total = len(prior)
        cal_conf = calibrate_confidence_bayesian(
            cur["confidence"],
            prior_hits=prior_hits,
            prior_total=prior_total,
        )
        cal_p = cal_conf / 100.0
        cal_brier_terms.append((cal_p - hit) ** 2)

        raw_brier_term = None
        if cur["confidence"] is not None:
            raw_p = max(0.0, min(1.0, cur["confidence"] / 100.0))
            raw_brier_term = (raw_p - hit) ** 2
            raw_brier_terms.append(raw_brier_term)

        oos_rows.append({
            "date": cur["date"],
            "predicted": cur["predicted"],
            "actual": cur["actual"],
            "hit": bool(hit),
            "raw_confidence": cur["confidence"],
            "calibrated_confidence": cal_conf,
        })

    oos_n = len(oos_rows)
    raw_brier = round(sum(raw_brier_terms) / len(raw_brier_terms), 4) if raw_brier_terms else None
    cal_brier = round(sum(cal_brier_terms) / len(cal_brier_terms), 4) if cal_brier_terms else None
    brier_improvement_pct = (
        round(((raw_brier - cal_brier) / raw_brier) * 100.0, 1)
        if (raw_brier is not None and raw_brier > 0 and cal_brier is not None)
        else None
    )

    overall_hits = sum(1 for r in normalized if _is_hit(r["predicted"], r["actual"]))
    return {
        "total_evaluated": total,
        "overall_hits": overall_hits,
        "overall_hit_rate_pct": round((overall_hits / total) * 100.0, 1) if total > 0 else None,
        "warmup_sessions": warmup,
        "oos_sessions": oos_n,
        "confusion_matrix": confusion,
        "per_class_precision": per_class_precision,
        "benchmarks_oos": {
            "raw_llm_hit_rate_pct": round((llm_hits / oos_n) * 100.0, 1) if oos_n > 0 else None,
            "always_bearish_hit_rate_pct": round((bear_hits / oos_n) * 100.0, 1) if oos_n > 0 else None,
            "always_bullish_hit_rate_pct": round((bull_hits / oos_n) * 100.0, 1) if oos_n > 0 else None,
            "persistence_1d_hit_rate_pct": round((persist_hits / oos_n) * 100.0, 1) if oos_n > 0 else None,
            "mean_reversion_5d_hit_rate_pct": round((mr5_hits / mr5_total) * 100.0, 1) if mr5_total > 0 else None,
            "mean_reversion_5d_samples": mr5_total,
        },
        "calibration_oos": {
            "raw_brier": raw_brier,
            "calibrated_brier": cal_brier,
            "brier_improvement_pct": brier_improvement_pct,
        },
        "long_only_bps": round(long_only_bps, 1),
        "oos_trace": oos_rows,
    }


def _extract_trailing_metrics(trailing_stats: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(trailing_stats, dict):
        return {}
    metrics = trailing_stats.get("metrics") if isinstance(trailing_stats.get("metrics"), dict) else {}
    cal = trailing_stats.get("calibration") if isinstance(trailing_stats.get("calibration"), dict) else {}
    brier = trailing_stats.get("brier_score")
    if brier is None:
        brier = cal.get("brier_score")
    if brier is None:
        brier = metrics.get("brier_score")
    hit_rate = trailing_stats.get("directional_hit_rate_pct")
    if hit_rate is None:
        hit_rate = trailing_stats.get("direction_accuracy_pct")
    if hit_rate is None:
        hit_rate = cal.get("realized_hit_rate_pct")
    if hit_rate is None:
        hit_rate = metrics.get("directional_hit_rate_pct")
    if hit_rate is None:
        hit_rate = trailing_stats.get("hit_rate_pct")
    total_eval = trailing_stats.get("total_evaluated")
    if total_eval is None:
        total_eval = trailing_stats.get("direction_scorable_sessions")
    if total_eval is None:
        total_eval = trailing_stats.get("sample_size_n")
    if total_eval is None:
        total_eval = trailing_stats.get("total_sessions")
    if total_eval is None:
        total_eval = metrics.get("total_evaluated")
    if total_eval is None:
        total_eval = trailing_stats.get("evaluated_runs")
    return {
        "brier_score": float(brier) if isinstance(brier, (int, float)) and math.isfinite(brier) else None,
        "hit_rate_pct": float(hit_rate) if isinstance(hit_rate, (int, float)) and math.isfinite(hit_rate) else None,
        "total_evaluated": int(total_eval) if isinstance(total_eval, (int, float)) else 0,
        "per_class_precision": trailing_stats.get("per_class_precision") or {},
    }


def build_quant_regime_context(
    regime: dict[str, Any] | None,
    trailing_stats: dict[str, Any] | None = None,
) -> tuple[str, int]:
    """Build deterministic T-1 regime & empirical calibration block plus confidence ceiling."""
    tm = _extract_trailing_metrics(trailing_stats)
    brier = tm.get("brier_score")
    hit_rate = tm.get("hit_rate_pct")
    total_eval = tm.get("total_evaluated", 0)

    tighten_ceiling = (
        (brier is not None and brier > 0.25)
        or (hit_rate is not None and total_eval >= 20 and hit_rate < 50.0)
    )
    conf_ceiling = 65 if tighten_ceiling else 75

    lines = ["## T-1 Quantitative Market Regime (Causal Close Only)"]
    if isinstance(regime, dict) and regime.get("status") == "ok":
        r20 = f"{regime['ret_20d_pct']:+.2f}%" if regime.get("ret_20d_pct") is not None else "n/a"
        ma_gap = f"{regime['ma5_vs_ma20_pct']:+.2f}%" if regime.get("ma5_vs_ma20_pct") is not None else "n/a"
        rsi_str = f"{regime['rsi_14']:.1f}" if regime.get("rsi_14") is not None else "n/a"
        vol_str = f"{regime['realized_vol_14d_pct']:.1f}%" if regime.get("realized_vol_14d_pct") is not None else "n/a"
        fx5_str = f"{regime['usdidr_ret_5d_pct']:+.2f}%" if regime.get("usdidr_ret_5d_pct") is not None else "n/a"

        lines.extend([
            f"- **As-Of Close**: {regime.get('as_of_date') or 'latest'} | **IHSG Close**: {regime['latest_close']:.2f}",
            f"- **Returns**: 1D `{regime['ret_1d_pct']:+.2f}%` | 5D `{regime['ret_5d_pct']:+.2f}%` | 20D `{r20}`",
            f"- **Trend & Volatility**: Regime `{regime['regime_label']}` | MA5 vs MA20 `{ma_gap}` | RSI(14) `{rsi_str}` | Streak `{regime['streak_days']:+d}d` | Realized Vol(14d ann.) `{vol_str}`",
            f"- **USD/IDR 5D Change**: `{fx5_str}`",
            f"- **1D Persistence Reference**: `{regime['persistence_1d_signal']}` | **Overextension Risk**: `{regime['overextension_flag']}`",
        ])
        if regime.get("overextension_flag") == "oversold_bounce_risk":
            lines.append("- **Risk Note**: Short-term oversold stretch detected; demand hard catalyst confirmation before aggressive downside conviction.")
        elif regime.get("overextension_flag") == "overbought_pullback_risk":
            lines.append("- **Risk Note**: Short-term overbought stretch detected; demand hard catalyst confirmation before chasing upside.")
    else:
        reason = regime.get("error") or regime.get("reason") if isinstance(regime, dict) else "unavailable"
        lines.append(f"- Quantitative regime snapshot unavailable ({reason}). Rely strictly on verified market inputs without inventing technical levels.")

    lines.append("")
    lines.append("## Empirical Calibration Guardrails")
    if total_eval > 0:
        hr_txt = f"{hit_rate:.1f}%" if hit_rate is not None else "n/a"
        br_txt = f"{brier:.4f}" if brier is not None else "n/a"
        lines.append(f"- **Historical Evaluated Runs**: `{total_eval}` | **Hit Rate**: `{hr_txt}` | **Brier Score**: `{br_txt}`")
    pcp = tm.get("per_class_precision") or {}
    if isinstance(pcp, dict) and pcp:
        parts = []
        for cls in _VALID_CLASSES:
            info = pcp.get(cls)
            if isinstance(info, dict) and info.get("total", 0) > 0:
                parts.append(f"{cls}: {info['hits']}/{info['total']} ({info['hit_rate_pct']}%)")
        if parts:
            lines.append(f"- **Per-Class Historical Precision**: {' | '.join(parts)}")
            bull_info = pcp.get("Bullish")
            if isinstance(bull_info, dict) and bull_info.get("total", 0) >= 5 and (bull_info.get("hit_rate_pct") or 0) < 40.0:
                lines.append("- **Bullish Bias Caution**: Historical contrarian Bullish calls underperformed; require confirming price/flow evidence before calling Bullish.")
            neu_info = pcp.get("Neutral")
            if isinstance(neu_info, dict) and neu_info.get("total", 0) >= 3 and (neu_info.get("hit_rate_pct") or 0) < 25.0:
                lines.append("- **Neutral Precision Caution**: Exact flat closes rarely occur; avoid defaulting to Neutral unless volatility and net catalysts are truly balanced.")
    if tighten_ceiling:
        lines.append(f"- **Dynamic Confidence Ceiling**: **`{conf_ceiling}%`** (tightened from 75% because empirical Brier > 0.25 or hit rate < 50%). Do NOT output confidence > {conf_ceiling}%.")
    else:
        lines.append(f"- **Dynamic Confidence Ceiling**: **`{conf_ceiling}%`**. Do NOT output confidence > {conf_ceiling}%.")

    lines.append("- **Method Guardrail**: Do NOT apply blind 5D/10D trend-following overrides; combine T-1 momentum/overextension context with verified macro and foreign flow facts.")
    return "\n".join(lines), conf_ceiling

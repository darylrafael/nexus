"""Read-only CLI walk-forward quantitative backtest across genuine evaluated Nexus runs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.paths import get_runs_dir  # noqa: E402
from core.provenance import check_run_dir_provenance  # noqa: E402
from core.quant_regime import run_walk_forward_backtest  # noqa: E402


def load_evaluated_sessions(runs_dir: Path) -> list[dict]:
    sessions: list[dict] = []
    if not runs_dir.exists():
        return sessions

    for child in sorted(runs_dir.iterdir()):
        if not child.is_dir() or len(child.name) != 10 or child.name[4] != "-":
            continue
        is_mock, _ = check_run_dir_provenance(child)
        if is_mock:
            continue
        review_path = child / "evening_review.json"
        if not review_path.exists():
            continue
        try:
            review = json.loads(review_path.read_text(encoding="utf-8"))
        except Exception:
            continue

        actual_pct = review.get("ihsg_actual_pct")
        actuals_path = child / "evening_actuals.json"
        if actual_pct is None and actuals_path.exists():
            try:
                actuals = json.loads(actuals_path.read_text(encoding="utf-8"))
                actual_pct = actuals.get("ihsg_change_pct")
            except Exception:
                pass

        sessions.append({
            "date": review.get("date") or child.name,
            "predicted": review.get("ihsg_predicted"),
            "actual": review.get("ihsg_actual"),
            "actual_change_pct": actual_pct,
            "confidence": review.get("ihsg_confidence"),
        })
    return sessions


def format_markdown_report(result: dict) -> str:
    lines = [
        "# Nexus IHSG Walk-Forward Quantitative Backtest",
        "",
        f"- **Evaluated Sessions**: `{result['total_evaluated']}` (Warmup: `{result['warmup_sessions']}`, OOS: `{result['oos_sessions']}`)",
        f"- **Overall Raw LLM Hit Rate**: `{result['overall_hits']}/{result['total_evaluated']}` (`{result['overall_hit_rate_pct']}%`)",
        f"- **Long-Only Cumulative (Predicted Bullish)**: `{result['long_only_bps']:+.1f} bps`",
        "",
        "## Per-Class Precision (All Evaluated)",
        "| Predicted | Hits | Total | Hit Rate |",
        "|---|---:|---:|---:|",
    ]
    for cls in ("Bullish", "Bearish", "Neutral"):
        info = result["per_class_precision"][cls]
        hr = f"{info['hit_rate_pct']}%" if info["hit_rate_pct"] is not None else "n/a"
        lines.append(f"| {cls} | {info['hits']} | {info['total']} | {hr} |")

    bm = result["benchmarks_oos"]
    cal = result["calibration_oos"]
    lines.extend([
        "",
        "## Strictly Causal Out-of-Sample Benchmarks",
        "| Strategy | Hit Rate |",
        "|---|---:|",
        f"| Raw LLM | {bm['raw_llm_hit_rate_pct']}% |",
        f"| Always Bearish | {bm['always_bearish_hit_rate_pct']}% |",
        f"| Always Bullish | {bm['always_bullish_hit_rate_pct']}% |",
        f"| 1D Persistence (T-1 Actual) | {bm['persistence_1d_hit_rate_pct']}% |",
        f"| 5D Mean-Reversion (n={bm['mean_reversion_5d_samples']}) | {bm['mean_reversion_5d_hit_rate_pct']}% |",
        "",
        "## Out-of-Sample Confidence Calibration (Bayesian Shrinkage)",
        f"- **Raw Brier Score**: `{cal['raw_brier']}`",
        f"- **Calibrated Brier Score**: `{cal['calibrated_brier']}`",
        f"- **Brier Improvement**: `{cal['brier_improvement_pct']}%`",
    ])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run causal walk-forward backtest on evaluated Nexus runs.")
    parser.add_argument("--runs-dir", type=Path, default=get_runs_dir(), help="Path to runs directory.")
    parser.add_argument("--min-warmup", type=int, default=10, help="Warmup sessions before OOS scoring.")
    parser.add_argument("--json", action="store_true", help="Print JSON output instead of markdown.")
    args = parser.parse_args()

    sessions = load_evaluated_sessions(args.runs_dir)
    result = run_walk_forward_backtest(sessions, min_warmup=args.min_warmup)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(format_markdown_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

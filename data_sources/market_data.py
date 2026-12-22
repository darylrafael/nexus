from datetime import date, datetime, timedelta
import math
import re
import time
from typing import Any
import requests
import yfinance as yf
from utils.direction import classify_direction
from core.time import JAKARTA_TZ, jakarta_now

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


def _http_get_with_retry(
    url: str,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    timeout: float = 12.0,
    max_retries: int = 3,
    backoff_base: float = 0.5,
):
    """Execute HTTP GET with bounded exponential backoff on transient 429/5xx/network failures."""
    last_exc: Exception | None = None
    last_res = None
    for attempt in range(max_retries):
        try:
            res = requests.get(url, headers=headers, params=params, timeout=timeout)
            last_res = res
            if res.status_code not in _RETRYABLE_STATUS_CODES or attempt >= max_retries - 1:
                return res
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_exc = exc
            if attempt >= max_retries - 1:
                raise
        time.sleep(backoff_base * (2 ** attempt))
    if last_res is not None:
        return last_res
    if last_exc is not None:
        raise last_exc
    raise RuntimeError(f"HTTP GET failed without response: {url}")


def _is_valid_positive_number(val: Any) -> bool:
    if val is None:
        return False
    try:
        num = float(val)
        return math.isfinite(num) and num > 0
    except (TypeError, ValueError):
        return False


def select_valid_candle_for_date(
    dates: list[str],
    closes: list[Any],
    target_date: str | None = None,
    opens: list[Any] | None = None,
    highs: list[Any] | None = None,
    lows: list[Any] | None = None,
    volumes: list[Any] | None = None,
    exact_match: bool = True,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Select the last valid non-NaN candle <= target_date (strict causal cutoff) and its prior valid candle."""
    if not dates or not closes:
        return None, None

    valid_rows: list[dict[str, Any]] = []
    limit = min(len(dates), len(closes))
    for i in range(limit):
        c_date = dates[i]
        c_close = closes[i]
        if target_date and c_date > target_date:
            continue
        if not _is_valid_positive_number(c_close):
            continue
        valid_rows.append({
            "index": i,
            "date": c_date,
            "close": float(c_close),
            "open": opens[i] if opens and i < len(opens) else None,
            "high": highs[i] if highs and i < len(highs) else None,
            "low": lows[i] if lows and i < len(lows) else None,
            "volume": volumes[i] if volumes and i < len(volumes) else None,
        })

    if not valid_rows:
        return None, None

    pick_pos: int | None = None
    if target_date:
        matching_positions = [pos for pos, row in enumerate(valid_rows) if row["date"] == target_date]
        if matching_positions:
            pick_pos = matching_positions[-1]
        elif not exact_match:
            pick_pos = len(valid_rows) - 1
    else:
        pick_pos = len(valid_rows) - 1

    if pick_pos is None:
        return None, None

    selected = valid_rows[pick_pos]
    prev = valid_rows[pick_pos - 1] if pick_pos > 0 else None
    return selected, prev

INDONESIAN_MONTHS = {
    1: "Januari", 2: "Februari", 3: "Maret", 4: "April",
    5: "Mei", 6: "Juni", 7: "Juli", 8: "Agustus",
    9: "September", 10: "Oktober", 11: "November", 12: "Desember"
}

INDONESIAN_DAYS = {
    0: "Senin", 1: "Selasa", 2: "Rabu", 3: "Kamis",
    4: "Jumat", 5: "Sabtu", 6: "Minggu"
}

COMMODITY_TICKERS = {
    "Crude Oil (WTI)": "CL=F",
    "Brent Crude": "BZ=F",
    "Natural Gas": "NG=F",
    "Gold": "GC=F",
    "Copper": "HG=F",
}

_BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}



def _format_date_id(d: datetime | date) -> str:
    return f"{d.day} {INDONESIAN_MONTHS[d.month]} {d.year}"


def format_date_indonesian(date_str: str | None) -> str:
    """Convert ISO YYYY-MM-DD (or None) into Indonesian 'D Bulan YYYY' format for portal queries."""
    if not date_str:
        return _format_date_id(jakarta_now())
    s = str(date_str).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return _format_date_id(datetime.strptime(s, "%Y-%m-%d").date())
    return s


def _fetch_causal_daily_closes(ticker: str, range_str: str, target_date: str | None = None) -> tuple[list[str], list[float]]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range={range_str}"
    res = _http_get_with_retry(url, headers=_BROWSER_HEADERS, timeout=10.0)
    if res.status_code != 200:
        raise RuntimeError(f"Yahoo chart HTTP {res.status_code} for {ticker}")
    result = res.json().get("chart", {}).get("result", [])
    if not result:
        return [], []
    d = result[0]
    timestamps = d.get("timestamp", []) or []
    closes = (d.get("indicators", {}).get("quote", [{}])[0].get("close", [])) or []
    dates_out: list[str] = []
    closes_out: list[float] = []
    for ts, c in zip(timestamps, closes):
        if not _is_valid_positive_number(c):
            continue
        c_date = datetime.fromtimestamp(ts, tz=JAKARTA_TZ).strftime("%Y-%m-%d")
        if target_date and c_date > target_date:
            continue
        if dates_out and dates_out[-1] == c_date:
            closes_out[-1] = float(c)
        else:
            dates_out.append(c_date)
            closes_out.append(float(c))
    return dates_out, closes_out


def fetch_ihsg_regime_snapshot(target_date: str | None = None) -> dict[str, Any]:
    """Fetch strictly causal T-1 daily closes for ^JKSE and USDIDR=X and compute regime features."""
    from core.quant_regime import compute_quant_regime_features

    try:
        ihsg_dates, ihsg_closes = _fetch_causal_daily_closes("^JKSE", range_str="3mo", target_date=target_date)
        if len(ihsg_closes) < 6:
            return {
                "status": "insufficient_data",
                "as_of_date": ihsg_dates[-1] if ihsg_dates else target_date,
                "sample_size": len(ihsg_closes),
                "reason": "fewer_than_6_ihsg_closes",
            }
        fx_closes: list[float] = []
        try:
            _, fx_closes = _fetch_causal_daily_closes("USDIDR=X", range_str="1mo", target_date=target_date)
        except Exception:
            fx_closes = []
        features = compute_quant_regime_features(
            ihsg_closes=ihsg_closes,
            usdidr_closes=fx_closes,
            as_of_date=ihsg_dates[-1],
        )
        features["source"] = "yahoo_direct:^JKSE"
        features["retrieved_at"] = jakarta_now().isoformat(timespec="seconds")
        return features
    except Exception as exc:
        return {
            "status": "unavailable",
            "as_of_date": target_date,
            "error": str(exc),
            "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
        }


def _format_label_id(d: datetime | date) -> str:
    return f"{INDONESIAN_DAYS[d.weekday()]}, {d.day} {INDONESIAN_MONTHS[d.month]} {d.year}"


def get_market_calendar_info(ref_dt: datetime | None = None) -> dict[str, Any]:
    """
    Determine the last active IDX trading session date and the dynamic date window
    for pre-market morning brief. Handles weekends (e.g. Monday briefs) and public
    holidays (tanggal merah/cuti bersama).

    3-Tier resolution:
    1. Yahoo Finance ^JKSE daily candles (reflects exact IDX trading days).
    2. Local historical artifacts in runs/.
    3. Calendar weekday calculation fallback (Senin -> Jumat).
    """
    if ref_dt is None:
        ref_dt = jakarta_now()
    today_date = ref_dt.date()
    today_key = today_date.strftime("%Y-%m-%d")

    last_trading_key: str | None = None

    # Tier 1: Query Yahoo Finance JKSE chart candles strictly prior to today
    try:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/^JKSE?interval=1d&range=15d"
        res = requests.get(url, headers=_BROWSER_HEADERS, timeout=6)
        if res.status_code == 200:
            result = res.json().get("chart", {}).get("result", [])
            if result:
                timestamps = result[0].get("timestamp", [])
                quotes = result[0].get("indicators", {}).get("quote", [{}])[0]
                closes = quotes.get("close", [])
                past_candles = []
                for i, ts in enumerate(timestamps):
                    c_date = datetime.fromtimestamp(ts, tz=JAKARTA_TZ).strftime("%Y-%m-%d")
                    if c_date < today_key and i < len(closes) and closes[i] is not None:
                        past_candles.append(c_date)
                if past_candles:
                    last_trading_key = past_candles[-1]
    except Exception as e:
        print(f"  [get_market_calendar_info] Yahoo candle query warning: {e}")

    # Tier 2: Check local runs directory for prior sessions
    if not last_trading_key:
        try:
            from core.paths import get_runs_dir
            runs_dir = get_runs_dir()
            if runs_dir.exists():
                candidate_dirs = sorted(
                    [d.name for d in runs_dir.iterdir() if d.is_dir() and re.match(r"^\d{4}-\d{2}-\d{2}$", d.name) and d.name < today_key],
                    reverse=True
                )
                if candidate_dirs:
                    last_trading_key = candidate_dirs[0]
        except Exception:
            pass

    # Tier 3: Holiday-aware calendar fallback (falls back to weekday math if needed)
    if not last_trading_key:
        try:
            from core.calendar import get_last_trading_day
            last_trading_key = get_last_trading_day(today_date)
        except Exception:
            w = ref_dt.weekday()
            if w == 0:
                fallback_date = today_date - timedelta(days=3)
            elif w == 6:
                fallback_date = today_date - timedelta(days=2)
            elif w == 5:
                fallback_date = today_date - timedelta(days=1)
            else:
                fallback_date = today_date - timedelta(days=1)
            last_trading_key = fallback_date.strftime("%Y-%m-%d")

    last_trading_dt = datetime.strptime(last_trading_key, "%Y-%m-%d").date()
    days_gap = (today_date - last_trading_dt).days
    if days_gap <= 0:
        days_gap = 1
    search_days = max(days_gap + 1, 2)
    is_after_gap = days_gap > 1

    last_en = last_trading_dt.strftime("%B %d, %Y")
    today_en = today_date.strftime("%B %d, %Y")

    return {
        "today_key": today_key,
        "today_date_id": _format_date_id(today_date),
        "today_label": _format_label_id(today_date),
        "today_en": today_en,
        "today_day_name_id": INDONESIAN_DAYS[today_date.weekday()],
        "last_trading_key": last_trading_key,
        "last_trading_date_id": _format_date_id(last_trading_dt),
        "last_trading_label": _format_label_id(last_trading_dt),
        "last_trading_en": last_en,
        "last_trading_day_name_id": INDONESIAN_DAYS[last_trading_dt.weekday()],
        "days_gap": days_gap,
        "search_days": search_days,
        "is_after_gap": is_after_gap,
        "period_description_id": (
            f"{_format_label_id(last_trading_dt)} hingga {_format_label_id(today_date)}"
            if is_after_gap
            else _format_label_id(last_trading_dt)
        ),
        "period_description_en": (
            f"{last_en} through {today_en}"
            if is_after_gap
            else last_en
        ),
    }


def _pct_change(latest: float, previous: float | None) -> float:
    return ((latest - previous) / previous * 100) if previous else 0.0


def calculate_atr(
    highs: list[Any],
    lows: list[Any],
    closes: list[Any],
    target_idx: int | None = None,
    period: int = 14,
) -> float | None:
    """Calculate Average True Range (ATR) over up to 14 periods for dynamic volatility bands."""
    if not closes or not highs or not lows:
        return None
    end_idx = (target_idx + 1) if (target_idx is not None and target_idx >= 0) else len(closes)
    tr_list = []
    for i in range(1, end_idx):
        if i >= len(highs) or i >= len(lows) or i >= len(closes):
            break
        h = highs[i]
        l = lows[i]
        c_prev = closes[i - 1]
        if h is None or l is None or c_prev is None:
            continue
        try:
            h_f = float(h)
            l_f = float(l)
            cp_f = float(c_prev)
            if h_f != h_f or l_f != l_f or cp_f != cp_f:  # NaN check
                continue
            tr = max(h_f - l_f, abs(h_f - cp_f), abs(l_f - cp_f))
            tr_list.append(tr)
        except (ValueError, TypeError):
            continue

    if not tr_list:
        return None
    sample = tr_list[-period:] if len(tr_list) >= period else tr_list
    return round(sum(sample) / len(sample), 2)


def validate_ohlc(
    open_v: float | None,
    high_v: float | None,
    low_v: float | None,
    close_v: float | None,
    prev_open: float | None = None,
    prev_high: float | None = None,
    prev_low: float | None = None,
    prev_close: float | None = None,
) -> bool:
    """Validate that OHLC bars adhere to geometric invariants:

    - low <= min(open, close)
    - high >= max(open, close)
    - high >= low
    - not identical to previous candle if close differs
    """
    if open_v is None or high_v is None or low_v is None or close_v is None:
        return False
    try:
        o = float(open_v)
        h = float(high_v)
        l = float(low_v)
        c = float(close_v)
    except (ValueError, TypeError):
        return False

    if (h < l) or (h < max(o, c)) or (l > min(o, c)):
        return False

    if (
        prev_open is not None
        and prev_high is not None
        and prev_low is not None
        and prev_close is not None
    ):
        try:
            po = float(prev_open)
            ph = float(prev_high)
            pl = float(prev_low)
            pc = float(prev_close)
            if o == po and h == ph and l == pl and c == pc:
                # Stale copied candle from previous session
                return False
            if (o == po and h == ph and l == pl) and (c != pc):
                return False
        except (ValueError, TypeError):
            pass

    return True


def fetch_ihsg_snapshot(period: str = "5d", target_date: str = None) -> dict[str, Any]:
    """
    Fetch IHSG snapshot.
    Supports targeting a specific historical session date (YYYY-MM-DD).
    1. Tries Yahoo Finance direct chart API with browser user-agent (avoids yfinance 429).
    2. Falls back to yfinance library.
    3. Falls back to Tavily web search.
    """
    # 1. Direct Yahoo Finance Chart API
    try:
        url = "https://query1.finance.yahoo.com/v8/finance/chart/^JKSE?interval=1d&range=15d"
        res = _http_get_with_retry(url, headers=_BROWSER_HEADERS, timeout=8, max_retries=3, backoff_base=0.4)
        if res.status_code == 200:
            result = res.json().get("chart", {}).get("result", [])
            if result:
                d = result[0]
                timestamps = d.get("timestamp", [])
                quotes = d.get("indicators", {}).get("quote", [{}])[0]
                closes = quotes.get("close", [])
                open_vals = quotes.get("open", [])
                high_vals = quotes.get("high", [])
                low_vals = quotes.get("low", [])
                vol_vals = quotes.get("volume", [])

                if timestamps and closes:
                    candle_dates = [datetime.fromtimestamp(ts, tz=JAKARTA_TZ).strftime("%Y-%m-%d") for ts in timestamps]

                    # Filter out today's incomplete candle if before 16:00 WIB close when live
                    eff_dates = list(candle_dates)
                    eff_closes = list(closes)
                    if not target_date:
                        now_jkt = jakarta_now()
                        today_key = now_jkt.strftime("%Y-%m-%d")
                        if now_jkt.hour < 16:
                            eff_closes = [
                                (None if c_date >= today_key else c_val)
                                for c_date, c_val in zip(eff_dates, eff_closes)
                            ]

                    selected_candle, prev_candle = select_valid_candle_for_date(
                        eff_dates,
                        eff_closes,
                        target_date=target_date,
                        opens=open_vals,
                        highs=high_vals,
                        lows=low_vals,
                        volumes=vol_vals,
                        exact_match=True,
                    )

                    if target_date and selected_candle is None:
                        # CRITICAL: DO NOT fall back to latest candle when target_date is not present
                        raise ValueError(f"no candle for {target_date}")

                    if selected_candle is not None:
                        target_idx = selected_candle["index"]
                        close = float(selected_candle["close"])
                        prev_close = float(prev_candle["close"]) if prev_candle is not None else None

                        if prev_close is not None:
                            pct = _pct_change(close, prev_close)
                            pts = close - prev_close
                            signal = classify_direction(pct) if pct is not None else "Unknown"
                        else:
                            pct = None
                            pts = None
                            signal = "Unscorable"

                        open_vals = quotes.get("open", [])
                        high_vals = quotes.get("high", [])
                        low_vals = quotes.get("low", [])
                        vol_vals = quotes.get("volume", [])

                        raw_open = open_vals[target_idx] if target_idx < len(open_vals) and open_vals[target_idx] is not None else None
                        raw_high = high_vals[target_idx] if target_idx < len(high_vals) and high_vals[target_idx] is not None else None
                        raw_low = low_vals[target_idx] if target_idx < len(low_vals) and low_vals[target_idx] is not None else None
                        raw_vol = vol_vals[target_idx] if target_idx < len(vol_vals) and vol_vals[target_idx] is not None else None

                        prev_o = prev_candle.get("open") if prev_candle else None
                        prev_h = prev_candle.get("high") if prev_candle else None
                        prev_l = prev_candle.get("low") if prev_candle else None

                        is_ohlc_valid = validate_ohlc(raw_open, raw_high, raw_low, close, prev_o, prev_h, prev_l, prev_close)

                        open_val = round(float(raw_open), 2) if is_ohlc_valid and raw_open is not None else None
                        high_val = round(float(raw_high), 2) if is_ohlc_valid and raw_high is not None else None
                        low_val = round(float(raw_low), 2) if is_ohlc_valid and raw_low is not None else None
                        vol_val = int(raw_vol) if raw_vol is not None else None

                        atr_val = calculate_atr(high_vals, low_vals, closes, target_idx=target_idx, period=14)
                        s1 = round(close - atr_val, 2) if atr_val else None
                        r1 = round(close + atr_val, 2) if atr_val else None
                        s2 = round(close - 2 * atr_val, 2) if atr_val else None
                        r2 = round(close + 2 * atr_val, 2) if atr_val else None

                        return {
                            "ihsg_close": round(close, 2),
                            "ihsg_prev": round(prev_close, 2) if prev_close is not None else None,
                            "ihsg_change_pct": round(pct, 2) if pct is not None else None,
                            "ihsg_change_pts": round(pts, 2) if pts is not None else None,
                            "ihsg_signal": signal,
                            "ihsg_open": open_val,
                            "ihsg_high": high_val,
                            "ihsg_low": low_val,
                            "ihsg_volume": vol_val,
                            "ihsg_atr14": atr_val,
                            "dynamic_s1": s1,
                            "dynamic_r1": r1,
                            "dynamic_s2": s2,
                            "dynamic_r2": r2,
                            "candle_date": candle_dates[target_idx],
                            "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
                            "source": "yahoo_direct:^JKSE",
                            "ohlc_valid": is_ohlc_valid,
                        }
    except Exception as e:
        print(f"  [fetch_ihsg_snapshot] Direct Yahoo query error: {e}")

    # 2. yfinance library
    try:
        ihsg = yf.Ticker("^JKSE")
        hist = ihsg.history(period=period)
        if len(hist) >= 1:
            hist_dates = [idx.strftime("%Y-%m-%d") for idx in hist.index]
            target_idx = None
            if target_date:
                if target_date in hist_dates:
                    target_idx = hist_dates.index(target_date)
                    assert hist_dates[target_idx] == target_date, f"Index date mismatch: {hist_dates[target_idx]} != {target_date}"
                else:
                    raise ValueError(f"no candle for {target_date} in yfinance")
            else:
                now_jkt = jakarta_now()
                today_key = now_jkt.strftime("%Y-%m-%d")
                market_closed = now_jkt.hour >= 16

                for i in range(len(hist) - 1, -1, -1):
                    if not market_closed and hist_dates[i] >= today_key:
                        continue
                    target_idx = i
                    break

            if target_idx is not None:
                latest = hist.iloc[target_idx]
                close = float(latest["Close"])
                prev_close = None
                for p in range(target_idx - 1, -1, -1):
                    val = hist.iloc[p]["Close"]
                    if val is not None and not (isinstance(val, float) and (val != val)):
                        prev_close = float(val)
                        break

                if prev_close is not None:
                    pct = _pct_change(close, prev_close)
                    pts = close - prev_close
                    signal = classify_direction(pct) if pct is not None else "Unknown"
                else:
                    pct = None
                    pts = None
                    signal = "Unscorable"

                raw_open = latest.get("Open") if "Open" in latest and latest["Open"] is not None and not (isinstance(latest["Open"], float) and latest["Open"] != latest["Open"]) else None
                raw_high = latest.get("High") if "High" in latest and latest["High"] is not None and not (isinstance(latest["High"], float) and latest["High"] != latest["High"]) else None
                raw_low = latest.get("Low") if "Low" in latest and latest["Low"] is not None and not (isinstance(latest["Low"], float) and latest["Low"] != latest["Low"]) else None
                raw_vol = latest.get("Volume") if "Volume" in latest and latest["Volume"] is not None and not (isinstance(latest["Volume"], float) and latest["Volume"] != latest["Volume"]) else None

                prev_o, prev_h, prev_l = None, None, None
                if target_idx > 0:
                    prev_row = hist.iloc[target_idx - 1]
                    prev_o = prev_row.get("Open")
                    prev_h = prev_row.get("High")
                    prev_l = prev_row.get("Low")

                is_ohlc_valid = validate_ohlc(raw_open, raw_high, raw_low, close, prev_o, prev_h, prev_l, prev_close)

                open_val = round(float(raw_open), 2) if is_ohlc_valid and raw_open is not None else None
                high_val = round(float(raw_high), 2) if is_ohlc_valid and raw_high is not None else None
                low_val = round(float(raw_low), 2) if is_ohlc_valid and raw_low is not None else None
                vol_val = int(raw_vol) if raw_vol is not None else None

                highs_list = hist["High"].tolist() if "High" in hist else []
                lows_list = hist["Low"].tolist() if "Low" in hist else []
                closes_list = hist["Close"].tolist() if "Close" in hist else []
                atr_val = calculate_atr(highs_list, lows_list, closes_list, target_idx=target_idx, period=14)
                s1 = round(close - atr_val, 2) if atr_val else None
                r1 = round(close + atr_val, 2) if atr_val else None
                s2 = round(close - 2 * atr_val, 2) if atr_val else None
                r2 = round(close + 2 * atr_val, 2) if atr_val else None

                return {
                    "ihsg_close": round(close, 2),
                    "ihsg_prev": round(prev_close, 2) if prev_close is not None else None,
                    "ihsg_change_pct": round(pct, 2) if pct is not None else None,
                    "ihsg_change_pts": round(pts, 2) if pts is not None else None,
                    "ihsg_signal": signal,
                    "ihsg_open": open_val,
                    "ihsg_high": high_val,
                    "ihsg_low": low_val,
                    "ihsg_volume": vol_val,
                    "ihsg_atr14": atr_val,
                    "dynamic_s1": s1,
                    "dynamic_r1": r1,
                    "dynamic_s2": s2,
                    "dynamic_r2": r2,
                    "candle_date": hist_dates[target_idx],
                    "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
                    "source": "yfinance:^JKSE",
                    "ohlc_valid": is_ohlc_valid,
                }
    except Exception as e:
        print(f"  [fetch_ihsg_snapshot] yfinance error: {e}")
        if target_date and "no candle for" in str(e):
            raise ValueError(f"market data does not contain requested target date candle {target_date}") from e

    if target_date:
        raise ValueError(f"market data does not contain requested target date candle {target_date}")

    # 3. Web Search Fallback
    try:
        from agents.web_agent import search_web
        import re
        search_date = target_date or jakarta_now().strftime("%d %B %Y")
        text = search_web(f"penutupan IHSG {search_date} level persen", days=3)
        ihsg_sentences = [
            s for s in re.split(r"\n+|(?<!\d)(?<!Rp)\.\s+", text)
            if "ihsg" in s.lower() or "indeks harga saham gabungan" in s.lower()
        ]
        scoped_ihsg_text = " ".join(ihsg_sentences)
        close_match = re.search(r"level\s+([0-9.,]+)", scoped_ihsg_text)
        pct_match = re.search(r"(turun|melemah|menguat|naik)\s+([0-9.,]+)%", scoped_ihsg_text, re.IGNORECASE)
        close = None
        pct = None
        signal = "Unknown"
        if close_match:
            try:
                raw_close = close_match.group(1).replace(".", "").replace(",", ".")
                close = float(raw_close)
                if not (4000.0 <= close <= 15000.0):
                    close = None
            except Exception:
                pass
        if pct_match:
            try:
                direction_word = pct_match.group(1).lower()
                val = float(pct_match.group(2).replace(",", "."))
                pct = -val if direction_word in ("turun", "melemah") else val
                if abs(pct) > 15.0:
                    pct = None
                signal = classify_direction(pct) if pct is not None else "Unknown"
            except Exception:
                pass
        if close:
            return {
                "ihsg_close": round(close, 2),
                "ihsg_prev": None,
                "ihsg_change_pct": round(pct, 2) if pct is not None else None,
                "ihsg_change_pts": None,
                "ihsg_signal": signal,
                "ihsg_open": None,
                "ihsg_high": None,
                "ihsg_low": None,
                "ihsg_volume": None,
                "ihsg_atr14": None,
                "dynamic_s1": None,
                "dynamic_r1": None,
                "dynamic_s2": None,
                "dynamic_r2": None,
                "candle_date": target_date or jakarta_now().strftime("%Y-%m-%d"),
                "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
                "source": "web_fallback",
                "confidence": "low",
                "ohlc_valid": False,
            }
    except Exception as e:
        print(f"  [fetch_ihsg_snapshot] web fallback error: {e}")

    return {
        "ihsg_close": None,
        "ihsg_prev": None,
        "ihsg_change_pct": None,
        "ihsg_change_pts": None,
        "ihsg_signal": "Unknown",
        "candle_date": target_date,
        "error": f"no candle for {target_date}" if target_date else "IHSG data unavailable across all sources.",
        "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
        "source": "unavailable",
    }


def format_ihsg_snapshot(data: dict[str, Any]) -> str:
    if not data or data.get("error") or data.get("ihsg_close") is None:
        return data.get("error") or "IHSG data unavailable"

    close_val = data["ihsg_close"]
    close_str = f"{close_val:,.2f}" if isinstance(close_val, (int, float)) else str(close_val)

    change = data.get("ihsg_change_pct")
    if change is None:
        change_str = "change unavailable"
    else:
        direction = "UP" if change > 0 else "DOWN"
        change_str = f"{direction} {abs(change):.2f}%"

    open_val = f"{data['ihsg_open']:,.2f}" if isinstance(data.get("ihsg_open"), (int, float)) else "unavailable"
    high_val = f"{data['ihsg_high']:,.2f}" if isinstance(data.get("ihsg_high"), (int, float)) else "unavailable"
    low_val = f"{data['ihsg_low']:,.2f}" if isinstance(data.get("ihsg_low"), (int, float)) else "unavailable"

    source_badge = " [web_fallback - low confidence]" if (data.get("source") == "web_fallback" or data.get("confidence") == "low") else ""
    atr_val = data.get("ihsg_atr14")
    atr_str = f"\nDynamic Volatility ATR(14): {atr_val:.2f} pts | S1: {data.get('dynamic_s1'):,.2f} | R1: {data.get('dynamic_r1'):,.2f}" if (atr_val and data.get("dynamic_s1") and data.get("dynamic_r1")) else ""

    return (
        f"IHSG Close: {close_str} {change_str}{source_badge}\n"
        f"Open: {open_val} | "
        f"High: {high_val} | "
        f"Low: {low_val}{atr_str}"
    )


def fetch_usdidr_snapshot(target_date: str | None = None) -> dict[str, Any]:
    """Fetch USD/IDR exchange rate.

    Tries direct Yahoo endpoint first, falls back to yfinance, then web
    search (live mode only). Computes percentage change strictly from
    consecutive daily closes, honoring target_date when provided.
    """
    # 1. Direct Yahoo endpoint
    try:
        range_str = "15d" if target_date else "5d"
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/USDIDR=X?interval=1d&range={range_str}"
        res = _http_get_with_retry(url, headers=_BROWSER_HEADERS, timeout=8, max_retries=3, backoff_base=0.4)
        if res.status_code == 200:
            result = res.json().get("chart", {}).get("result", [])
            if result:
                d = result[0]
                timestamps = d.get("timestamp", [])
                quotes = d.get("indicators", {}).get("quote", [{}])[0]
                raw_closes = quotes.get("close", [])
                valid_closes = [float(c) for c in raw_closes if c is not None and not (isinstance(c, float) and c != c)]

                rate = None
                prev_rate = None
                candle_date = None

                if timestamps and len(timestamps) == len(raw_closes):
                    valid_pairs = [
                        (datetime.fromtimestamp(ts, tz=JAKARTA_TZ).strftime("%Y-%m-%d"), float(c))
                        for ts, c in zip(timestamps, raw_closes)
                        if _is_valid_positive_number(c) and (not target_date or datetime.fromtimestamp(ts, tz=JAKARTA_TZ).strftime("%Y-%m-%d") <= target_date)
                    ]
                    if target_date:
                        exact_idxs = [i for i, (c_d, _) in enumerate(valid_pairs) if c_d == target_date]
                        if exact_idxs:
                            pick_idx = exact_idxs[-1]
                            candle_date, rate = valid_pairs[pick_idx]
                            if pick_idx > 0:
                                prev_rate = valid_pairs[pick_idx - 1][1]
                                if prev_rate and abs(((rate - prev_rate) / prev_rate) * 100) > 2.5:
                                    if pick_idx >= 2 and abs(((rate - valid_pairs[pick_idx - 2][1]) / valid_pairs[pick_idx - 2][1]) * 100) <= 2.5:
                                        prev_rate = valid_pairs[pick_idx - 2][1]
                                    else:
                                        prev_rate = None
                    elif valid_pairs:
                        candle_date, rate = valid_pairs[-1]
                        if len(valid_pairs) >= 2:
                            prev_rate = valid_pairs[-2][1]
                            if prev_rate and abs(((rate - prev_rate) / prev_rate) * 100) > 2.5:
                                if len(valid_pairs) >= 3 and abs(((rate - valid_pairs[-3][1]) / valid_pairs[-3][1]) * 100) <= 2.5:
                                    prev_rate = valid_pairs[-3][1]
                                else:
                                    prev_rate = None
                else:
                    if len(valid_closes) >= 2:
                        rate = valid_closes[-1]
                        prev_rate = valid_closes[-2]
                    elif len(valid_closes) == 1:
                        rate = valid_closes[0]
                        meta = d.get("meta", {})
                        prev_close_meta = meta.get("previousClose")
                        if prev_close_meta:
                            prev_rate = float(prev_close_meta)

                if rate is not None:
                    r_close = round(rate, 0)
                    r_prev = round(prev_rate, 0) if prev_rate is not None else None
                    pct = (((r_close - r_prev) / r_prev) * 100) if r_prev else None
                    signal = "Weakened" if (pct is not None and pct > 0) else ("Strengthened" if (pct is not None and pct < 0) else "Unknown")
                    payload = {
                        "usdidr": r_close,
                        "usdidr_prev": r_prev,
                        "usdidr_change_pct": round(pct, 3) if pct is not None else None,
                        "rupiah_signal": signal,
                        "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
                        "source": "yahoo_direct:USDIDR=X",
                    }
                    if candle_date is not None:
                        payload["candle_date"] = candle_date
                    return payload
    except Exception as e:
        print(f"  [fetch_usdidr_snapshot] Direct Yahoo query error: {e}")

    # 2. yfinance library
    try:
        idr = yf.Ticker("USDIDR=X")
        hist = idr.history(period="15d" if target_date else "5d")
        if hist is not None and len(hist) >= 1:
            hist_clean = hist.dropna(subset=["Close"]) if hasattr(hist, "dropna") else hist
            if len(hist_clean) >= 1:
                dates_list = [idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else None for idx in getattr(hist_clean, "index", [])]
                pick_idx = None
                if target_date and any(dates_list):
                    matches = [i for i, d_s in enumerate(dates_list) if d_s == target_date]
                    if matches:
                        pick_idx = matches[-1]
                else:
                    pick_idx = len(hist_clean) - 1

                if pick_idx is not None:
                    rate = round(float(hist_clean["Close"].iloc[pick_idx]), 0)
                    prev_rate = round(float(hist_clean["Close"].iloc[pick_idx - 1]), 0) if pick_idx > 0 else None
                    pct = ((rate - prev_rate) / prev_rate) * 100 if prev_rate else None
                    signal = "Weakened" if (pct is not None and pct > 0) else ("Strengthened" if (pct is not None and pct < 0) else "Unknown")
                    payload = {
                        "usdidr": rate,
                        "usdidr_prev": prev_rate,
                        "usdidr_change_pct": round(pct, 3) if pct is not None else None,
                        "rupiah_signal": signal,
                        "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
                        "source": "yfinance:USDIDR=X",
                    }
                    if dates_list and pick_idx < len(dates_list) and dates_list[pick_idx]:
                        payload["candle_date"] = dates_list[pick_idx]
                    return payload
    except Exception as e:
        print(f"  [fetch_usdidr_snapshot] yfinance error: {e}")

    if target_date:
        return {
            "usdidr": None,
            "usdidr_prev": None,
            "usdidr_change_pct": None,
            "rupiah_signal": "Unavailable",
            "candle_date": None,
            "error": f"No USD/IDR candle available for requested target date {target_date}.",
            "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
            "source": "unavailable",
        }

    # 3. Web search fallback (live mode only when target_date is None)
    try:
        from agents.web_agent import search_web
        import re
        today_id = jakarta_now().strftime("%d %B %Y")
        text_res = search_web(f"kurs rupiah dolar AS hari ini {today_id}", days=2)
        fx_sentences = [
            s for s in re.split(r"\n+|(?<!\d)(?<!Rp)\.\s+", text_res)
            if any(k in s.lower() for k in ("rupiah", "usd", "dolar", "dollar", "kurs"))
        ]
        scoped_fx_text = " ".join(fx_sentences)
        match = re.search(r"Rp\s*([0-9.,]+)(?!\s*(?:miliar|triliun|juta))", scoped_fx_text, re.IGNORECASE)
        if match:
            try:
                rate = float(match.group(1).replace(".", "").replace(",", "."))
                if rate < 100.0 and "," in match.group(1):
                    rate = float(match.group(1).replace(",", ""))
                if not (10000.0 <= rate <= 25000.0):
                    raise ValueError(f"USD/IDR fallback rate {rate} out of plausible bounds")
                return {
                    "usdidr": round(rate, 0),
                    "usdidr_change_pct": None,
                    "rupiah_signal": "Unknown",
                    "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
                    "source": "web_fallback",
                    "confidence": "low",
                }
            except Exception:
                pass
    except Exception as e:
        print(f"  [fetch_usdidr_snapshot] web fallback error: {e}")

    return {
        "usdidr": None,
        "usdidr_change_pct": None,
        "rupiah_signal": "Unavailable",
        "error": "USD/IDR data unavailable across all sources.",
        "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
        "source": "unavailable",
    }


def fetch_foreign_flow_snapshot(target_date: str | None = None) -> dict[str, Any]:
    """Fetch IDX foreign flow snapshot via Indonesian-date closing-focused query waterfall."""
    from data_sources.news import search_text_with_sources
    from utils.flow import classify_foreign_flow

    target_date_iso = target_date or jakarta_now().strftime("%Y-%m-%d")
    date_id = format_date_indonesian(target_date)
    queries = [
        f'net buy net sell asing IHSG penutupan "{date_id}"',
        f'investor asing beli bersih jual bersih IHSG "{date_id}" pasar reguler',
    ]

    all_source_ids: list[str] = []
    seen_ids: set[str] = set()
    best_eval: dict[str, Any] | None = None
    best_raw = ""
    attempts = 0

    try:
        for query in queries:
            attempts += 1
            ff_raw, source_ids = search_text_with_sources(
                query,
                days=2,
                category="foreign_flow",
                limit_chars=4500,
            )
            for sid in source_ids or []:
                if sid not in seen_ids:
                    seen_ids.add(sid)
                    all_source_ids.append(sid)

            flow_eval = classify_foreign_flow(ff_raw, target_date_str=target_date_iso, strict=True)
            best_eval = flow_eval
            best_raw = ff_raw
            if flow_eval.get("signal") not in (None, "Unknown", "Data error"):
                break

        result_eval = best_eval or {
            "signal": "Unknown",
            "net_trillion": None,
            "reason": "no_flow_figure_found",
        }
        result_eval["status"] = "error" if result_eval.get("error") else "ok"
        result_eval["raw"] = best_raw[:1500]
        result_eval["evidence_ids"] = all_source_ids
        result_eval["query_attempts"] = attempts
        result_eval["date_query_id"] = date_id
        result_eval["retrieved_at"] = jakarta_now().isoformat(timespec="seconds")
        result_eval["source"] = "news_search:foreign_flow"
        return result_eval
    except Exception as e:
        return {
            "status": "error",
            "error_type": type(e).__name__,
            "message": str(e),
            "signal": "Data error",
            "net_trillion": None,
            "query_attempts": attempts,
            "date_query_id": date_id,
            "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
            "source": "error",
        }


def fetch_yfinance_commodity(name: str, ticker: str, target_date: str | None = None) -> dict[str, Any]:
    """Fetch commodity price via direct Yahoo chart API first, falling back to yfinance.

    Computes strictly 1-day close-to-close change (not 5-day chartPreviousClose).
    When target_date is specified, selects the latest valid candle on or before target_date (no future lookahead).
    """
    # 1. Direct Yahoo endpoint
    try:
        range_str = "15d" if target_date else "5d"
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range={range_str}"
        res = _http_get_with_retry(url, headers=_BROWSER_HEADERS, timeout=8.0)
        if res.status_code == 200:
            result = res.json().get("chart", {}).get("result", [])
            if result:
                d = result[0]
                timestamps = d.get("timestamp", [])
                closes = d.get("indicators", {}).get("quote", [{}])[0].get("close", [])
                price = None
                prev = None
                candle_date = None

                if timestamps and closes and len(timestamps) == len(closes):
                    valid_pairs = [
                        (datetime.fromtimestamp(ts, tz=JAKARTA_TZ).strftime("%Y-%m-%d"), float(c))
                        for ts, c in zip(timestamps, closes)
                        if c is not None and not (isinstance(c, float) and c != c)
                    ]
                    if valid_pairs:
                        if target_date:
                            eligible = [i for i, (c_d, _) in enumerate(valid_pairs) if c_d <= target_date]
                            if eligible:
                                idx = eligible[-1]
                                c_d_str, cand_price = valid_pairs[idx]
                                days_old = (datetime.strptime(target_date, "%Y-%m-%d").date() - datetime.strptime(c_d_str, "%Y-%m-%d").date()).days
                                if days_old <= 4:
                                    candle_date, price = c_d_str, cand_price
                                    prev = valid_pairs[idx - 1][1] if idx > 0 else None
                        else:
                            candle_date, price = valid_pairs[-1]
                            prev = valid_pairs[-2][1] if len(valid_pairs) >= 2 else None
                elif not target_date:
                    valid_closes = [float(c) for c in closes if c is not None and not (isinstance(c, float) and c != c)]
                    if len(valid_closes) >= 2:
                        price = valid_closes[-1]
                        prev = valid_closes[-2]
                    elif len(valid_closes) == 1:
                        price = valid_closes[0]
                        prev_meta = d.get("meta", {}).get("previousClose")
                        prev = float(prev_meta) if prev_meta else None
                    else:
                        meta = d.get("meta", {})
                        rm_price = meta.get("regularMarketPrice")
                        prev_meta = meta.get("previousClose")
                        if rm_price is not None:
                            price = float(rm_price)
                            prev = float(prev_meta) if prev_meta else None

                if price is not None:
                    pct = ((price - prev) / prev * 100.0) if (prev is not None and prev != 0) else None
                    sig = ("Up" if pct > 0 else ("Down" if pct < 0 else "Flat")) if pct is not None else "Unavailable"
                    payload = {
                        "name": name,
                        "ticker": ticker,
                        "price": round(price, 2),
                        "previous_close": round(prev, 2) if prev is not None else None,
                        "change_pct": round(pct, 2) if pct is not None else None,
                        "signal": sig,
                        "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
                        "source": f"yahoo_direct:{ticker}",
                    }
                    if candle_date is not None:
                        payload["candle_date"] = candle_date
                    return payload
    except Exception:
        pass

    # 2. yfinance library
    try:
        data = yf.Ticker(ticker)
        hist = data.history(period="15d" if target_date else "5d") if hasattr(data, "history") else None
        if hist is not None and len(hist) >= 1 and "Close" in hist:
            hist_clean = hist.dropna(subset=["Close"]) if hasattr(hist, "dropna") else hist
            if len(hist_clean) >= 1:
                dates_list = [idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else None for idx in getattr(hist_clean, "index", [])]
                idx = None
                if target_date and any(dates_list):
                    eligible = [i for i, d_s in enumerate(dates_list) if d_s and d_s <= target_date]
                    if eligible:
                        cand_idx = eligible[-1]
                        days_old = (datetime.strptime(target_date, "%Y-%m-%d").date() - datetime.strptime(dates_list[cand_idx], "%Y-%m-%d").date()).days
                        if days_old <= 4:
                            idx = cand_idx
                elif not target_date:
                    idx = len(hist_clean) - 1

                if idx is not None:
                    price = float(hist_clean["Close"].iloc[idx])
                    previous = float(hist_clean["Close"].iloc[idx - 1]) if idx > 0 else None
                    pct = ((price - previous) / previous * 100.0) if (previous is not None and previous != 0) else None
                    sig = ("Up" if pct > 0 else ("Down" if pct < 0 else "Flat")) if pct is not None else "Unavailable"
                    payload = {
                        "name": name,
                        "ticker": ticker,
                        "price": round(price, 2),
                        "previous_close": round(previous, 2) if previous is not None else None,
                        "change_pct": round(pct, 2) if pct is not None else None,
                        "signal": sig,
                        "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
                        "source": f"yfinance:{ticker}",
                    }
                    if dates_list and idx < len(dates_list) and dates_list[idx]:
                        payload["candle_date"] = dates_list[idx]
                    return payload

        if not target_date:
            fast_info = data.fast_info
            price = float(fast_info.last_price)
            previous = float(fast_info.previous_close) if fast_info.previous_close else None
            pct = ((price - previous) / previous * 100.0) if (previous is not None and previous != 0) else None
            sig = ("Up" if pct > 0 else ("Down" if pct < 0 else "Flat")) if pct is not None else "Unavailable"
            return {
                "name": name,
                "ticker": ticker,
                "price": round(price, 2),
                "previous_close": round(previous, 2) if previous is not None else None,
                "change_pct": round(pct, 2) if pct is not None else None,
                "signal": sig,
                "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
                "source": f"yfinance:{ticker}",
            }
    except Exception as e:
        return {
            "name": name,
            "ticker": ticker,
            "price": None,
            "previous_close": None,
            "change_pct": None,
            "signal": "Unavailable",
            "error": f"Price unavailable for {ticker}: {e}",
            "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
            "source": f"error:{ticker}",
        }

    return {
        "name": name,
        "ticker": ticker,
        "price": None,
        "previous_close": None,
        "change_pct": None,
        "signal": "Unavailable",
        "error": f"No price data available for {ticker}" + (f" on {target_date}" if target_date else ""),
        "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
        "source": f"unavailable:{ticker}",
    }


def fetch_yfinance_commodities(
    tickers: dict[str, str] | None = None,
    target_date: str | None = None,
) -> dict[str, dict[str, Any]]:
    tickers = tickers or COMMODITY_TICKERS
    snapshots = {}
    for name, ticker in tickers.items():
        if target_date is not None:
            snapshots[name] = fetch_yfinance_commodity(name, ticker, target_date=target_date)
        else:
            snapshots[name] = fetch_yfinance_commodity(name, ticker)
    return snapshots


def format_commodity_snapshot(data: dict[str, Any]) -> str:
    name = data.get("name", "Commodity")
    price = data.get("price")
    if price is None:
        return f"- **{name}**: unavailable"

    price_str = f"{price:,.2f}" if isinstance(price, (int, float)) else str(price)
    change = data.get("change_pct")
    if change is None:
        return f"- **{name}**: {price_str} (change unavailable)"

    direction = "UP" if change > 0 else "DOWN"
    return f"- **{name}**: {price_str} {direction} {abs(change):.2f}%"


_COMMODITY_KEYWORDS = {
    "Coal (Newcastle)": ["batu bara", "coal", "newcastle", "thermal coal"],
    "CPO": ["cpo", "crude palm oil", "kelapa sawit", "sawit", "palm oil", "minyak sawit"],
    "Nickel (LME)": ["nikel", "nickel", "lme", "lme nickel"],
}

_DOWN_INDICATORS = [
    "turun", "melemah", "terkoreksi", "merosot", "anjlok", "terpukul", "jatuh", "anjloknya",
    "drop", "dropped", "fell", "falls", "falling", "down", "decline", "declined", "declining",
    "slump", "slumped", "plunge", "plunged", "minus", "loss", "losses", "decrease", "decreased"
]

_UP_INDICATORS = [
    "naik", "menguat", "melonjak", "terangkat", "rebound", "melenting", "positif",
    "rose", "rises", "rising", "jump", "jumped", "surge", "surged", "up", "gain", "gained",
    "rally", "rallied", "increase", "increased", "advancing", "advance"
]


def _parse_commodity_web_summary(name: str, raw_text: str, source_ids: list[str]) -> dict[str, Any]:
    """Parse numeric price and change percentage from web search snippets if available.

    Requires % to be near a commodity keyword in the same sentence and sign-resolved.
    Assigns parse_confidence: 'high' only when keyword and clear signed direction match.
    """
    price = None
    change_pct = None
    signal = "Unavailable"
    parse_confidence = "none"

    if raw_text and not raw_text.startswith("Data unavailable:"):
        keywords = _COMMODITY_KEYWORDS.get(name, [name.lower()])
        non_daily_markers = (
            "yoy", "y-o-y", "year-on-year", "ytd", "year-to-date", "this year",
            "tahunan", "kuartal", "qoq", "sepekan", "mingguan", "monthly", "bulanan",
            "patami", "laba", "profit", "revenue", "3q20", "q1", "q2", "q3", "q4",
            "royalti", "pajak", "dividen", "pangsa", "tkdn",
        )
        price_bounds = {"Coal (Newcastle)": (40.0, 500.0), "CPO": (1500.0, 10000.0), "Nickel (LME)": (8000.0, 50000.0)}.get(name)
        delta_prefix_re = re.compile(r"(?:turun|naik|terkoreksi|merosot|jatuh|fell|rose|dropped|gained|down|up|by)\s*$", re.IGNORECASE)
        sentences = re.split(r"(?<=[.!?\n])\s+", raw_text)

        best_change = None
        best_price = None

        def _parse_web_num(raw_num: str) -> float | None:
            s = raw_num.strip()
            if "," in s and "." in s:
                if s.rfind(",") > s.rfind("."):
                    s = s.replace(".", "").replace(",", ".")
                else:
                    s = s.replace(",", "")
            elif re.fullmatch(r"\d+(?:,\d{1,2})", s):
                s = s.replace(",", ".")
            else:
                s = s.replace(",", "")
            try:
                return float(s)
            except ValueError:
                return None

        for sentence in sentences:
            s_lower = sentence.lower()
            if any(marker in s_lower for marker in non_daily_markers):
                continue
            if name == "Nickel (LME)" and ("lithium carbonate" in s_lower or "cobalt" in s_lower):
                continue
            # Must contain at least one commodity keyword
            if not any(kw in s_lower for kw in keywords):
                continue

            # Look for price in sentence (ignoring delta amounts like "turun US$1,8")
            if best_price is None:
                for p_match in re.finditer(r"(?:USD|\$)\s*([0-9]{1,3}(?:[.,][0-9]{3})*(?:[.,][0-9]+)?|[0-9]+(?:[.,][0-9]+)?)", sentence, re.IGNORECASE):
                    prefix = sentence[max(0, p_match.start() - 24):p_match.start()]
                    if delta_prefix_re.search(prefix):
                        continue
                    candidate = _parse_web_num(p_match.group(1))
                    if candidate is not None and (not price_bounds or price_bounds[0] <= candidate <= price_bounds[1]):
                        best_price = candidate
                        break
                if best_price is None:
                    for alt_price in re.finditer(r"([0-9]{1,3}(?:[.,][0-9]{3})*(?:[.,][0-9]+)?|[0-9]+(?:[.,][0-9]+)?)\s*(?:MYR|RM|USD/t|USD/tonne|/ton)", sentence, re.IGNORECASE):
                        prefix = sentence[max(0, alt_price.start() - 24):alt_price.start()]
                        if delta_prefix_re.search(prefix):
                            continue
                        candidate = _parse_web_num(alt_price.group(1))
                        if candidate is not None and (not price_bounds or price_bounds[0] <= candidate <= price_bounds[1]):
                            best_price = candidate
                            break

            pct_matches = list(re.finditer(r"([+-]?[0-9]+(?:[.,][0-9]+)?)\s*%", sentence))
            for m in pct_matches:
                raw_pct_str = m.group(1).replace(",", ".")
                try:
                    num_val = float(raw_pct_str)
                except ValueError:
                    continue

                # Determine sign
                has_explicit_sign = raw_pct_str.startswith("+") or raw_pct_str.startswith("-")
                has_down_word = any(w in s_lower for w in _DOWN_INDICATORS)
                has_up_word = any(w in s_lower for w in _UP_INDICATORS)

                if has_explicit_sign:
                    signed_val = num_val
                elif has_down_word and not has_up_word:
                    signed_val = -abs(num_val)
                elif has_up_word and not has_down_word:
                    signed_val = abs(num_val)
                else:
                    # Ambiguous sign or unsigned without clear directional term
                    signed_val = None

                if signed_val is not None and abs(signed_val) <= 15.0:
                    best_change = signed_val
                    parse_confidence = "high"
                    break

            if parse_confidence == "high":
                break

        if best_change is not None:
            change_pct = round(best_change, 2)
            signal = "Up" if change_pct > 0 else ("Down" if change_pct < 0 else "Flat")
        elif best_price is not None:
            parse_confidence = "low"
        else:
            parse_confidence = "none"

        price = best_price

    return {
        "name": name,
        "ticker": "WEB_SEARCH",
        "price": price,
        "change_pct": change_pct,
        "signal": signal,
        "source": "tavily_web",
        "raw": raw_text,
        "source_ids": source_ids,
        "parse_confidence": parse_confidence,
        "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
    }


def fetch_all_commodities(
    target_label: str | None = None,
    search_days: int = 1,
    target_date: str | None = None,
) -> dict[str, Any]:
    """
    Centralized commodity fetching across both yfinance (tickers) and web search (Coal/CPO/Nickel).
    Used by both morning brief (market_agent / commodity_agent) and evening review.
    Eliminates redundant dual queries and ensures uniform economic indicators.
    """
    from data_sources.news import search_text_with_sources

    now_str = jakarta_now().strftime("%B %d, %Y")
    label = target_label or now_str

    yfinance_data: dict[str, dict[str, Any]] = {}
    web_data: dict[str, dict[str, Any]] = {}
    all_data: dict[str, dict[str, Any]] = {}
    evidence_ids: list[str] = []

    # 1. Fetch yfinance tickers
    for name, ticker in COMMODITY_TICKERS.items():
        try:
            snap = fetch_yfinance_commodity(name, ticker, target_date=target_date) if target_date is not None else fetch_yfinance_commodity(name, ticker)
            yfinance_data[name] = snap
            all_data[name] = snap
        except Exception as e:
            err_snap = {
                "name": name,
                "ticker": ticker,
                "price": None,
                "change_pct": None,
                "signal": "Unavailable",
                "error": str(e),
            }
            yfinance_data[name] = err_snap
            all_data[name] = err_snap

    # 2. Fetch web commodities (Coal, CPO, Nickel)
    web_queries = {
        "Coal (Newcastle)": f"harga batu bara Newcastle USD per ton ICE {label}",
        "CPO": f"harga CPO Malaysia MYR per ton FCPO Bursa Malaysia {label}",
        "Nickel (LME)": f"LME nickel price USD per ton {label}",
    }

    for name, query in web_queries.items():
        try:
            result, source_ids = search_text_with_sources(
                query, days=search_days, category=name, limit_chars=600
            )
            item = _parse_commodity_web_summary(name, result, source_ids)
            web_data[name] = item
            all_data[name] = item
            evidence_ids.extend(source_ids)
        except Exception as e:
            err_item = {
                "name": name,
                "ticker": "WEB_SEARCH",
                "price": None,
                "change_pct": None,
                "signal": "Unavailable",
                "raw": f"Data unavailable: {e}",
                "source_ids": [],
                "error": str(e),
                "source": "error",
                "parse_confidence": "none",
                "retrieved_at": jakarta_now().isoformat(timespec="seconds"),
            }
            web_data[name] = err_item
            all_data[name] = err_item

    # 3. Map clean changes for economics engine (high confidence only for web parsed)
    changes = {
        "Crude Oil": yfinance_data.get("Crude Oil (WTI)", {}).get("change_pct"),
        "Brent Crude": yfinance_data.get("Brent Crude", {}).get("change_pct"),
        "Natural Gas": yfinance_data.get("Natural Gas", {}).get("change_pct"),
        "Gold": yfinance_data.get("Gold", {}).get("change_pct"),
        "Copper": yfinance_data.get("Copper", {}).get("change_pct"),
        "Coal": web_data.get("Coal (Newcastle)", {}).get("change_pct") if web_data.get("Coal (Newcastle)", {}).get("parse_confidence") == "high" else None,
        "CPO": web_data.get("CPO", {}).get("change_pct") if web_data.get("CPO", {}).get("parse_confidence") == "high" else None,
        "Nickel": web_data.get("Nickel (LME)", {}).get("change_pct") if web_data.get("Nickel (LME)", {}).get("parse_confidence") == "high" else None,
    }

    return {
        "yfinance": yfinance_data,
        "web": web_data,
        "all": all_data,
        "changes": changes,
        "evidence_ids": evidence_ids,
        "label": label,
    }



def format_all_commodities_markdown(comm_data: dict[str, Any], target_label: str | None = None) -> str:
    """Format commodities into clean markdown for LLM brief/review prompts."""
    label = target_label or comm_data.get("label", "Current")
    lines = [f"## Real-Time Commodity Prices ({label})\n"]

    for name, snap in comm_data.get("yfinance", {}).items():
        lines.append(format_commodity_snapshot(snap))

    for name, item in comm_data.get("web", {}).items():
        raw_text = item.get("raw", "unavailable")
        lines.append(f"\n### {name}:\n{raw_text}")

    return "\n".join(lines)

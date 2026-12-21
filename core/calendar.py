import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional, Union
from core.paths import get_data_dir
from core.time import JAKARTA_TZ, jakarta_now

HOLIDAYS_PATH: Optional[Path] = None

_CACHED_HOLIDAYS: Optional[dict[str, str]] = None


def _get_holidays_path() -> Path:
    if HOLIDAYS_PATH is not None:
        return Path(HOLIDAYS_PATH)
    return get_data_dir() / "idx_holidays.json"


def load_idx_holidays(force_reload: bool = False) -> dict[str, str]:
    """
    Load official IDX trading holidays and cuti bersama from JSON into a dict mapping 'YYYY-MM-DD' -> holiday name.
    """
    global _CACHED_HOLIDAYS
    if _CACHED_HOLIDAYS is not None and not force_reload:
        return _CACHED_HOLIDAYS

    holidays_map = {}
    h_path = _get_holidays_path()
    if h_path.exists():
        try:
            data = json.loads(h_path.read_text(encoding="utf-8"))
            for year, entries in data.get("holidays", {}).items():
                for item in entries:
                    d_str = item.get("date")
                    name = item.get("name", "Libur Bursa")
                    if d_str:
                        holidays_map[d_str] = name
        except Exception as e:
            print(f"[calendar] Warning: failed to parse {h_path}: {e}")

    _CACHED_HOLIDAYS = holidays_map
    return _CACHED_HOLIDAYS


def _normalize_date(dt: Union[str, date, datetime]) -> date:
    if isinstance(dt, datetime):
        return dt.date()
    elif isinstance(dt, date):
        return dt
    elif isinstance(dt, str):
        return datetime.strptime(dt[:10], "%Y-%m-%d").date()
    raise ValueError(f"Unsupported date format: {dt}")


def is_idx_trading_day(target_date: Union[str, date, datetime]) -> bool:
    """
    Check if target_date is a valid IDX trading day (Monday to Friday, excluding official IDX holidays).
    """
    d = _normalize_date(target_date)
    # Saturday (5) or Sunday (6)
    if d.weekday() >= 5:
        return False

    holidays = load_idx_holidays()
    date_str = d.strftime("%Y-%m-%d")
    return date_str not in holidays


def get_holiday_reason(target_date: Union[str, date, datetime]) -> Optional[str]:
    """
    Return human-readable reason if target_date is a non-trading day (weekend or holiday name), else None.
    """
    d = _normalize_date(target_date)
    if d.weekday() == 5:
        return "Weekend (Saturday)"
    if d.weekday() == 6:
        return "Weekend (Sunday)"

    holidays = load_idx_holidays()
    date_str = d.strftime("%Y-%m-%d")
    return holidays.get(date_str)


def get_last_trading_day(reference_date: Union[str, date, datetime] = None) -> str:
    """
    Walk backwards strictly before reference_date to find the most recent IDX trading day.
    """
    if reference_date is None:
        ref_d = jakarta_now().date()
    else:
        ref_d = _normalize_date(reference_date)

    cur = ref_d - timedelta(days=1)
    while not is_idx_trading_day(cur):
        cur -= timedelta(days=1)
    return cur.strftime("%Y-%m-%d")


def get_trading_day_or_previous(reference_date: Union[str, date, datetime] = None) -> str:
    """
    If reference_date is a trading day, return it. Otherwise walk backwards to nearest trading day.
    """
    if reference_date is None:
        ref_d = jakarta_now().date()
    else:
        ref_d = _normalize_date(reference_date)

    cur = ref_d
    while not is_idx_trading_day(cur):
        cur -= timedelta(days=1)
    return cur.strftime("%Y-%m-%d")


def get_next_trading_day(
    reference_date: Union[str, date, datetime] = None,
    include_today: bool = False,
) -> str:
    """
    Find the next IDX trading day.
    If include_today is True and reference_date is a trading day, return reference_date.
    Otherwise, walk forward strictly after reference_date.
    """
    if reference_date is None:
        ref_d = jakarta_now().date()
    else:
        ref_d = _normalize_date(reference_date)

    if include_today and is_idx_trading_day(ref_d):
        return ref_d.strftime("%Y-%m-%d")

    cur = ref_d + timedelta(days=1)
    while not is_idx_trading_day(cur):
        cur += timedelta(days=1)
    return cur.strftime("%Y-%m-%d")


def resolve_target_session_wib(as_of_wib: Union[datetime, str, None] = None) -> dict:
    """Resolve the target BEI/IDX trading session date and session phase in Asia/Jakarta (WIB).

    Post-close (>= 16:00 WIB), weekend, and holiday timestamps roll forward deterministically
    to the next official IDX trading day (skipping weekends and data/idx_holidays.json).
    """
    if as_of_wib is None:
        dt_wib = jakarta_now()
    elif isinstance(as_of_wib, str):
        raw = as_of_wib.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        parsed = datetime.fromisoformat(raw)
        dt_wib = parsed.astimezone(JAKARTA_TZ) if parsed.tzinfo is not None else parsed.replace(tzinfo=JAKARTA_TZ)
    elif isinstance(as_of_wib, datetime):
        dt_wib = as_of_wib.astimezone(JAKARTA_TZ) if as_of_wib.tzinfo is not None else as_of_wib.replace(tzinfo=JAKARTA_TZ)
    else:
        raise ValueError(f"Unsupported as_of_wib type: {type(as_of_wib).__name__}")

    d = dt_wib.date()
    weekday = d.weekday()
    holidays = load_idx_holidays()
    date_str = d.strftime("%Y-%m-%d")
    total_min = dt_wib.hour * 60 + dt_wib.minute

    if weekday >= 5:
        phase = "weekend"
    elif date_str in holidays:
        phase = "holiday"
    elif weekday == 4:
        # Friday BEI hours: Session 1 (09:00-11:30), Break (11:30-14:00), Session 2 (14:00-16:00)
        if total_min < 540:
            phase = "pre_open"
        elif total_min < 690:
            phase = "session_1"
        elif total_min < 840:
            phase = "midday_break"
        elif total_min < 960:
            phase = "session_2"
        else:
            phase = "post_close"
    else:
        # Mon-Thu BEI hours: Session 1 (09:00-12:00), Break (12:00-13:30), Session 2 (13:30-16:00)
        if total_min < 540:
            phase = "pre_open"
        elif total_min < 720:
            phase = "session_1"
        elif total_min < 810:
            phase = "midday_break"
        elif total_min < 960:
            phase = "session_2"
        else:
            phase = "post_close"

    if phase in ("weekend", "holiday", "post_close"):
        target_date_str = get_next_trading_day(d, include_today=False)
        rolled = True
    else:
        target_date_str = date_str
        rolled = False

    return {
        "target_session_date": target_date_str,
        "target_session_wib": f"{target_date_str} BEI Session",
        "as_of_wib": dt_wib.isoformat(timespec="seconds"),
        "session_phase": phase,
        "rolled_to_next_session": rolled,
    }


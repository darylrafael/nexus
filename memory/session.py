import json
from pathlib import Path
import sqlite3
import threading
from memory.artifacts import atomic_write_file
from core.paths import get_db_path, get_memory_dir
from core.time import jakarta_now

import sys

DB_PATH: Path | None = None
_DB_INITIALIZED: bool | Path = False
_TELEMETRY_EXPORT_LOCK = threading.Lock()


def _get_active_db_path() -> Path:
    override = getattr(sys.modules[__name__], "DB_PATH", None)
    return Path(override) if override is not None else get_db_path()


def set_db_path(path: Path | str | None):
    """Override DB path for isolated test environments."""
    mod = sys.modules[__name__]
    setattr(mod, "DB_PATH", Path(path) if path is not None else None)
    setattr(mod, "_DB_INITIALIZED", False)


class _ManagedConnection(sqlite3.Connection):
    """sqlite3.Connection that closes automatically upon exiting a 'with' block."""
    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            super().__exit__(exc_type, exc_val, exc_tb)
        finally:
            self.close()


def _get_conn() -> sqlite3.Connection:
    active_path = _get_active_db_path()
    active_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(active_path, timeout=30.0, factory=_ManagedConnection)
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 30000;")
    conn.row_factory = sqlite3.Row
    return conn


def init_db(force: bool = False):
    """Create tables if they don't exist. Initialized once per DB path unless forced."""
    mod = sys.modules[__name__]
    active_path = _get_active_db_path()
    if getattr(mod, "_DB_INITIALIZED", False) == active_path and not force and active_path.exists():
        return
    with _get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp   TEXT    NOT NULL,
                query       TEXT    NOT NULL,
                agent       TEXT    NOT NULL,
                model       TEXT,
                result      TEXT,
                success     INTEGER NOT NULL DEFAULT 1,
                error_msg   TEXT,
                duration_ms INTEGER
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS daily_stats (
                date            TEXT PRIMARY KEY,
                total_runs      INTEGER DEFAULT 0,
                successful_runs INTEGER DEFAULT 0,
                failed_runs     INTEGER DEFAULT 0,
                agents_used     TEXT    DEFAULT '{}'
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_timestamp ON sessions(timestamp);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_agent ON sessions(agent);")
    setattr(mod, "_DB_INITIALIZED", active_path)


def log_session(
    query: str,
    agent: str,
    model: str = None,
    result: str = None,
    success: bool = True,
    error_msg: str = None,
    duration_ms: int = None
) -> int:
    """Log a pipeline session. Returns the new session id."""
    init_db()
    now = jakarta_now()
    timestamp = now.isoformat()
    date = now.strftime("%Y-%m-%d")

    with _get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            """INSERT INTO sessions
               (timestamp, query, agent, model, result, success, error_msg, duration_ms)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (timestamp, query[:500], agent, model,
             result[:1000] if result else None,
             int(success), error_msg, duration_ms)
        )
        session_id = cur.lastrowid

        # Upsert daily stats
        row = conn.execute(
            "SELECT * FROM daily_stats WHERE date = ?", (date,)
        ).fetchone()

        if row:
            agents = json.loads(row["agents_used"])
            agents[agent] = agents.get(agent, 0) + 1
            conn.execute(
                """UPDATE daily_stats SET
                   total_runs = total_runs + 1,
                   successful_runs = successful_runs + ?,
                   failed_runs = failed_runs + ?,
                   agents_used = ?
                   WHERE date = ?""",
                (int(success), int(not success), json.dumps(agents), date)
            )
        else:
            conn.execute(
                """INSERT INTO daily_stats
                   (date, total_runs, successful_runs, failed_runs, agents_used)
                   VALUES (?, 1, ?, ?, ?)""",
                (date, int(success), int(not success), json.dumps({agent: 1}))
            )

    try:
        export_telemetry_json()
    except Exception:
        pass

    return session_id


def _session_dedup_key(s: dict) -> tuple:
    return (
        str(s.get("timestamp") or ""),
        str(s.get("agent") or ""),
        str(s.get("model") or ""),
        s.get("duration_ms"),
        int(bool(s.get("success", 1))),
        str(s.get("error_msg") or ""),
    )


def export_telemetry_json(output_path: Path = None) -> dict:
    """
    Export execution telemetry stats and recent sessions to a self-contained
    JSON artifact (runs/global/telemetry.json) for cloud dashboard deployment.

    Merges idempotently with any existing telemetry.json on disk so ephemeral
    CI runners (which start with an empty SQLite DB) preserve cumulative
    historical telemetry instead of wiping prior runs.
    """
    init_db()
    now = jakarta_now()
    today_prefix = now.strftime("%Y-%m-%d")

    if output_path is None:
        mem_dir = get_memory_dir()
        mem_dir.mkdir(parents=True, exist_ok=True)
        resolved_output = mem_dir / "telemetry.json"
    else:
        resolved_output = Path(output_path)
        resolved_output.parent.mkdir(parents=True, exist_ok=True)

    with _TELEMETRY_EXPORT_LOCK:
        with _get_conn() as conn:
            total_row = conn.execute("""
                SELECT
                    COUNT(*) as total_runs,
                    SUM(CASE WHEN success = 1 THEN 1 ELSE 0 END) as successful_runs,
                    SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) as failed_runs,
                    AVG(duration_ms) as avg_duration_ms
                FROM sessions
            """).fetchone()

            db_total = total_row["total_runs"] or 0
            db_successful = total_row["successful_runs"] or 0
            db_failed = total_row["failed_runs"] or 0
            db_avg_ms = round(total_row["avg_duration_ms"] or 0)
            db_rate = f"{(db_successful / db_total * 100):.1f}" if db_total > 0 else "0.0"

            runs_today_row = conn.execute(
                "SELECT COUNT(*) as runs_today FROM sessions WHERE timestamp LIKE ?",
                (f"{today_prefix}%",)
            ).fetchone()
            db_runs_today = runs_today_row["runs_today"] or 0

            agent_rows = conn.execute("""
                SELECT
                    agent,
                    COUNT(*) as total_calls,
                    ROUND(AVG(duration_ms), 1) as avg_duration_ms,
                    ROUND(SUM(CASE WHEN success = 1 THEN 1.0 ELSE 0.0 END) / COUNT(*) * 100, 1) as success_rate_pct,
                    SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) as error_count
                FROM sessions
                GROUP BY agent
                ORDER BY total_calls DESC
            """).fetchall()
            db_agent_breakdown = [dict(r) for r in agent_rows]

            session_rows = conn.execute("""
                SELECT id, timestamp, query, agent, model, result, success, error_msg, duration_ms
                FROM sessions
                ORDER BY id DESC
                LIMIT 200
            """).fetchall()
            # Scrub raw query and result from public telemetry payload
            db_sessions_all = []
            for r in session_rows:
                d = dict(r)
                d.pop("query", None)
                d.pop("result", None)
                db_sessions_all.append(d)

        existing = None
        if resolved_output.exists():
            try:
                loaded = json.loads(resolved_output.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("stats"), dict):
                    existing = loaded
            except Exception:
                existing = None

        if existing is not None:
            ex_stats = existing.get("stats") or {}
            ex_sessions = [s for s in (existing.get("sessions") or []) if isinstance(s, dict)]
            ex_keys = {_session_dedup_key(s) for s in ex_sessions}
            new_sessions = [s for s in db_sessions_all if _session_dedup_key(s) not in ex_keys]

            ex_total = int(ex_stats.get("totalRuns") or len(ex_sessions))
            ex_succ = int(ex_stats.get("successfulRuns") or 0)
            ex_fail = int(ex_stats.get("failedRuns") or 0)
            ex_avg = float(ex_stats.get("avgDurationMs") or 0.0)

            new_total = len(new_sessions)
            new_succ = sum(1 for s in new_sessions if int(bool(s.get("success", 1))) == 1)
            new_fail = new_total - new_succ
            new_durs = [float(s["duration_ms"]) for s in new_sessions if s.get("duration_ms") is not None]

            total = ex_total + new_total
            successful = ex_succ + new_succ
            failed = ex_fail + new_fail
            if total > 0:
                weighted_sum = (ex_avg * ex_total) + sum(new_durs)
                avg_denom = ex_total + len(new_durs) if (ex_avg > 0 or new_durs) else total
                avg_ms = round(weighted_sum / max(avg_denom, 1))
                rate = f"{(successful / total * 100):.1f}"
            else:
                avg_ms = 0
                rate = "0.0"

            # Merge sessions sorted newest-first, deduplicated, capped at 50, with persistent monotonic IDs
            base_id = max(ex_total, max((int(s.get("id") or 0) for s in ex_sessions), default=0))
            ordered_new = sorted(new_sessions, key=lambda s: str(s.get("timestamp") or ""))
            reindexed_new = []
            for offset, s in enumerate(ordered_new, start=1):
                entry = dict(s)
                entry["id"] = base_id + offset
                reindexed_new.append(entry)

            seen_merge = set()
            merged_sessions = []
            for s in reindexed_new + ex_sessions:
                k = _session_dedup_key(s)
                if k in seen_merge:
                    continue
                seen_merge.add(k)
                merged_sessions.append(s)
            merged_sessions.sort(key=lambda s: str(s.get("timestamp") or ""), reverse=True)
            sessions_list = merged_sessions[:50]

            merged_today = sum(1 for s in sessions_list if str(s.get("timestamp") or "").startswith(today_prefix))
            runs_today = max(db_runs_today, merged_today)

            # Merge agent breakdown incrementally from new_sessions
            agent_map: dict[str, dict] = {}
            for a in (existing.get("agentBreakdown") or []):
                if isinstance(a, dict) and a.get("agent"):
                    agent_map[a["agent"]] = dict(a)
            for s in new_sessions:
                ag = s.get("agent")
                if not ag:
                    continue
                cur = agent_map.get(ag) or {
                    "agent": ag,
                    "total_calls": 0,
                    "avg_duration_ms": 0.0,
                    "success_rate_pct": 100.0,
                    "error_count": 0,
                }
                old_c = int(cur.get("total_calls") or 0)
                old_err = int(cur.get("error_count") or 0)
                old_avg = float(cur.get("avg_duration_ms") or 0.0)
                new_c = old_c + 1
                new_err = old_err + (0 if int(bool(s.get("success", 1))) == 1 else 1)
                dur = s.get("duration_ms")
                if dur is not None:
                    cur_avg = ((old_avg * old_c) + float(dur)) / new_c
                else:
                    cur_avg = old_avg
                cur["total_calls"] = new_c
                cur["error_count"] = new_err
                cur["avg_duration_ms"] = round(cur_avg, 1)
                cur["success_rate_pct"] = round(((new_c - new_err) / new_c) * 100.0, 1)
                agent_map[ag] = cur
            agent_breakdown = sorted(agent_map.values(), key=lambda x: int(x.get("total_calls") or 0), reverse=True)
        else:
            total = db_total
            successful = db_successful
            failed = db_failed
            avg_ms = db_avg_ms
            rate = db_rate
            runs_today = db_runs_today
            agent_breakdown = db_agent_breakdown
            sessions_list = db_sessions_all[:50]

        payload = {
            "stats": {
                "totalRuns": total,
                "successfulRuns": successful,
                "failedRuns": failed,
                "successRate": rate,
                "avgDurationMs": avg_ms,
                "runsToday": runs_today
            },
            "agentBreakdown": agent_breakdown,
            "sessions": sessions_list,
            "exported_at": now.isoformat()
        }

        try:
            atomic_write_file(resolved_output, json.dumps(payload, indent=2))
        except Exception as e:
            print(f"[session] WARN - Failed to export telemetry.json: {e}")

        return payload


def get_recent_sessions(limit: int = 10) -> list:
    """Return the N most recent sessions."""
    init_db()
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM sessions ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def get_daily_stats(days: int = 7) -> list:
    """Return daily stats for the last N days."""
    init_db()
    with _get_conn() as conn:
        rows = conn.execute(
            """SELECT * FROM daily_stats
               ORDER BY date DESC LIMIT ?""", (days,)
        ).fetchall()
    return [dict(r) for r in rows]


def print_summary():
    """Print a quick stats summary to terminal."""
    stats = get_daily_stats(7)
    if not stats:
        print("No sessions recorded yet.")
        return
    print("\n=== Nexus Session Stats (last 7 days) ===")
    for row in stats:
        agents = json.loads(row["agents_used"])
        agent_str = ", ".join(f"{k}:{v}" for k, v in agents.items())
        print(
            f"  {row['date']} | runs={row['total_runs']} "
            f"ok={row['successful_runs']} fail={row['failed_runs']} "
            f"| agents: {agent_str}"
        )

"""Read helpers for the cockpit SQLite index. No collect, no model, no HTTP."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


def open_index_readonly(path: Path) -> sqlite3.Connection | None:
    """Open an existing index for SELECT only. Missing/unreadable → None.

    Does not create or repair the file (rebuild_cockpit_index.py does that).
    """
    if not path.is_file():
        return None
    try:
        conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.row_factory = sqlite3.Row
        conn.execute("SELECT 1 FROM day_index LIMIT 1")
        return conn
    except sqlite3.Error:
        return None


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


def list_days(conn: sqlite3.Connection) -> list[str]:
    return [str(row["day"]) for row in list_day_rows(conn)]


def list_day_rows(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT day, has_daily_inspection_html, has_registration_xlsx
        FROM day_index
        ORDER BY day DESC
        """
    ).fetchall()
    return [_row_to_dict(row) or {} for row in rows]


def load_day(conn: sqlite3.Connection, day: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM day_index WHERE day = ?",
        (day,),
    ).fetchone()
    return _row_to_dict(row)


def load_devices(conn: sqlite3.Connection, day: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT device_id, basic_status, standard_status, risk_level, inspected, parse_warnings
        FROM device_index
        WHERE day = ?
        ORDER BY device_id
        """,
        (day,),
    ).fetchall()
    return [_row_to_dict(row) or {} for row in rows]

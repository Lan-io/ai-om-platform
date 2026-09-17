"""Read helpers for the cockpit SQLite index. No collect, no model, no HTTP."""

from __future__ import annotations

import sqlite3
from typing import Any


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
        SELECT device_id, basic_status, standard_status, risk_level
        FROM device_index
        WHERE day = ?
        ORDER BY device_id
        """,
        (day,),
    ).fetchall()
    return [_row_to_dict(row) or {} for row in rows]

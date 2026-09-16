"""Read helpers for the cockpit SQLite index. No collect, no model, no writes."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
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


def load_devices_between(
    conn: sqlite3.Connection, start_day: str, end_day: str
) -> list[dict[str, Any]]:
    """Inclusive day range. Does not change the index schema."""
    rows = conn.execute(
        """
        SELECT day, device_id, basic_status, standard_status, risk_level
        FROM device_index
        WHERE day >= ? AND day <= ?
        ORDER BY day, device_id
        """,
        (start_day, end_day),
    ).fetchall()
    return [_row_to_dict(row) or {} for row in rows]


def day_has_payload(row: dict[str, Any] | None) -> bool:
    if row is None:
        return False
    return bool(row.get("data_present") or row.get("reports_present"))


@dataclass(frozen=True)
class NetworkOverview:
    days: tuple[str, ...]
    fail_counts: int
    analysis_days: int
    p0: int
    p1: int
    p2: int
    p3: int
    day_rows: tuple[dict[str, Any], ...]


def load_overview(conn: sqlite3.Connection, *, limit: int = 7) -> NetworkOverview:
    rows = conn.execute(
        """
        SELECT * FROM day_index
        ORDER BY day DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    day_rows = tuple(_row_to_dict(row) or {} for row in rows)
    days = tuple(str(item["day"]) for item in day_rows)
    fail_counts = 0
    analysis_days = 0
    for item in day_rows:
        fail_counts += int(item.get("basic_failed") or 0)
        fail_counts += int(item.get("standard_failed") or 0)
        if item.get("has_analysis_json"):
            analysis_days += 1
    p0 = p1 = p2 = p3 = 0
    if days:
        placeholders = ",".join("?" for _ in days)
        counts = conn.execute(
            f"""
            SELECT risk_level, COUNT(*) AS n
            FROM device_index
            WHERE day IN ({placeholders})
              AND risk_level IN ('P0', 'P1', 'P2', 'P3')
            GROUP BY risk_level
            """,
            days,
        ).fetchall()
        mapped = {str(row["risk_level"]): int(row["n"]) for row in counts}
        p0 = mapped.get("P0", 0)
        p1 = mapped.get("P1", 0)
        p2 = mapped.get("P2", 0)
        p3 = mapped.get("P3", 0)
    return NetworkOverview(
        days=days,
        fail_counts=fail_counts,
        analysis_days=analysis_days,
        p0=p0,
        p1=p1,
        p2=p2,
        p3=p3,
        day_rows=day_rows,
    )

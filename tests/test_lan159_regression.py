"""LAN-159: healthy-device rate replaces the summed fleet health score.

Covers the cockpit index upgrade from schema v2 (``analysis_health_score``) and the
read model's fallback for rows written before the upgrade. Temp dirs only.
"""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
_TESTS = _ROOT / "tests"
for _p in (_SRC, _TESTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from aion.cockpit.index import connect_index, rebuild_index  # noqa: E402
from aion.cockpit.read_model import assemble_day, load_analysis  # noqa: E402
from aion.paths import cockpit_index_file  # noqa: E402
from test_cockpit_api import _normal_day  # noqa: E402

DAY = date(2026, 9, 15)


def _day_columns(path: Path) -> set[str]:
    conn = sqlite3.connect(str(path))
    try:
        return {str(c[1]) for c in conn.execute("PRAGMA table_info(day_index)").fetchall()}
    finally:
        conn.close()


def _downgrade_to_v2(path: Path) -> None:
    """Turn a fresh v3 index into the v2 layout: old score column, no healthy_*."""
    conn = sqlite3.connect(str(path))
    try:
        conn.execute("ALTER TABLE day_index DROP COLUMN healthy_devices;")
        conn.execute("ALTER TABLE day_index DROP COLUMN healthy_rate;")
        conn.execute("ALTER TABLE day_index ADD COLUMN analysis_health_score INTEGER;")
        conn.execute("UPDATE day_index SET analysis_health_score = 70;")
        conn.execute("UPDATE schema_meta SET value = '2' WHERE key = 'version';")
        conn.commit()
    finally:
        conn.close()


class TestIndexUpgradeFromV2(unittest.TestCase):
    def test_upgrade_drops_old_column_and_falls_back_until_rebuilt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root, DAY.isoformat())
            path = cockpit_index_file(root)
            rebuild_index(root, day=DAY)
            _downgrade_to_v2(path)
            self.assertIn("analysis_health_score", _day_columns(path))

            connect_index(path).close()
            cols = _day_columns(path)
            self.assertNotIn("analysis_health_score", cols)
            self.assertTrue({"healthy_devices", "healthy_rate"} <= cols)

            # Upgraded row has NULL healthy_*: the read model reads analysis.json.
            with patch("aion.cockpit.read_model.load_analysis", wraps=load_analysis) as spy:
                stale = assemble_day(root, DAY, load_details=False)
                spy.assert_called()
            self.assertEqual((stale.healthy_devices, stale.healthy_rate), (3, 60))

            rebuild_index(root, day=DAY)
            with patch("aion.cockpit.read_model.load_analysis") as mock_load:
                fresh = assemble_day(root, DAY, load_details=False)
                mock_load.assert_not_called()
            self.assertEqual((fresh.healthy_devices, fresh.healthy_rate), (3, 60))
            payload = fresh.to_dict(include_devices=True)
            self.assertNotIn("analysis_health_score", payload)
            self.assertEqual(payload["healthy_rate"], 60)
            scores = {d["device_id"]: d.get("device_score") for d in payload["devices"]}
            # Fixture risks carry no deduction: every analysed device scores 100.
            self.assertEqual(scores["dev-p0"], 100)
            self.assertEqual(scores["dev-ok"], 100)


if __name__ == "__main__":
    unittest.main()

"""Local cockpit read-only index (SQLite). No web server."""

from aion.cockpit.cli import main
from aion.cockpit.index import RebuildResult, connect_index, rebuild_index

__all__ = ["RebuildResult", "connect_index", "main", "rebuild_index"]

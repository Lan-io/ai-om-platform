"""Local cockpit read-only index and JSON API. No pages, no model."""

from aion.cockpit.cli import main
from aion.cockpit.index import RebuildResult, connect_index, rebuild_index

__all__ = ["RebuildResult", "connect_index", "main", "rebuild_index"]


from aion.cockpit.cli import main
from aion.cockpit.index import RebuildResult, connect_index, rebuild_index

__all__ = ["RebuildResult", "connect_index", "main", "rebuild_index"]

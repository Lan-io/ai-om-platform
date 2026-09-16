"""Local cockpit read-only index and Web UI."""

from aion.cockpit.cli import main
from aion.cockpit.index import RebuildResult, connect_index, rebuild_index
from aion.cockpit.web import serve_main

__all__ = [
    "RebuildResult",
    "connect_index",
    "main",
    "rebuild_index",
    "serve_main",
]

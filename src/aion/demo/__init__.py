"""Sanitized demo dataset support (LAN-155).

A demo data root is an ordinary data tree (``data/`` ``reports/`` ``docs/``) whose
files went through :mod:`aion.demo.sanitize`. It carries ``DEMO_MANIFEST.json`` at
its root (see :func:`aion.paths.read_demo_manifest`). The cockpit reads the
manifest to label the deployment as a demo and to refuse falling back to the
program root's real inventory.
"""

from __future__ import annotations

from aion.paths import DEMO_MANIFEST, is_demo_root, read_demo_manifest

__all__ = ["DEMO_MANIFEST", "is_demo_root", "read_demo_manifest"]

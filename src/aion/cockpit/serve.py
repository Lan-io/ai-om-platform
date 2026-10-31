"""CLI: serve the read-only cockpit API and frontend/dist on 127.0.0.1. No collect."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from aion.config import PROJECT_ROOT, ConfigError, load_settings, resolve_data_root
from aion.cockpit.api import BIND_HOST, DEFAULT_PORT, serve
from aion.license import enforce_license
from aion.paths import is_demo_root


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="serve_cockpit_api.py",
        description=(
            "Serve the read-only cockpit JSON API and frontend/dist on 127.0.0.1. "
            "Does not collect, does not call a model, does not bind 0.0.0.0. "
            "Runtime does not invoke npm or Node."
        ),
        epilog=(
            "Exit codes: 0 = server stopped; 2 = invalid arguments. "
            f"Default bind {BIND_HOST}:{DEFAULT_PORT}."
        ),
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"TCP port (default {DEFAULT_PORT}); host is always {BIND_HOST}",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Data-tree root containing data/ reports/ (default: resolved data root)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        if code in (0, 2):
            return int(code or 0)
        return 2

    if args.port < 1 or args.port > 65535:
        print(f"[error] --port out of range: {args.port}", file=sys.stderr)
        return 2

    try:
        settings = load_settings()
        enforce_license(settings)
    except ConfigError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2

    if args.root is not None:
        data_root = args.root.resolve()
        if not data_root.is_dir():
            print(f"[error] --root is not a directory: {data_root}", file=sys.stderr)
            return 2
        program_root = data_root
    else:
        program_root = PROJECT_ROOT
        try:
            data_root = resolve_data_root()
        except ConfigError as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2

    try:
        httpd = serve(data_root, port=args.port, program_root=program_root)
    except OSError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2

    bind_host, bind_port = httpd.server_address[:2]
    dist = program_root / "frontend" / "dist"
    print(f"[ok] cockpit http://{bind_host}:{bind_port}")
    if is_demo_root(data_root):
        print(f"[ok] demo data root (sanitized, DEMO_MANIFEST.json): {data_root}")
    print("[ok] GET /api/days /api/fleet /api/timeline /api/device/{id}[/trend]")
    print("[ok] GET /export/daily_inspection.html /export/registration.xlsx")
    if dist.is_dir():
        print(f"[ok] GET /  <- {dist}")
    else:
        print(
            "[ok] frontend/dist missing; JSON API still available; "
            "GET / explains git pull (collector does not npm install)"
        )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[ok] stopped")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

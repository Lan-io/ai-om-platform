"""Rebuild the subset display font used for cockpit headings (LAN-160).

Dev-time only; the collector and the cockpit server never run this. Needs fontTools + brotli
in a throwaway venv (they are not project dependencies):

    python -m venv %TEMP%\\ftv
    %TEMP%\\ftv\\Scripts\\python.exe -m pip install fonttools brotli
    %TEMP%\\ftv\\Scripts\\python.exe frontend/tools/subset_display_font.py --source SmileySans-Oblique.ttf

Source: Smiley Sans v2.0.1 (https://github.com/atelier-anchor/smiley-sans), SIL OFL 1.1.
"Smiley" and "得意黑" are Reserved Font Names, so the subset is a Modified Version and is
renamed to "AION Display". The glyph set is printable ASCII plus every non-ASCII character
that appears in frontend/src/**/*.tsx|ts; rerun after adding new heading text.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1]
OUT = FRONTEND / "src" / "assets" / "fonts" / "AionDisplay-Subset.woff2"
FAMILY = "AION Display"


def used_text() -> str:
    chars: set[str] = {chr(c) for c in range(0x20, 0x7F)}
    chars.update("·—–…“”‘’「」【】《》、，。；：！？（）／＋－×÷％°→←↑↓↗　")
    for path in sorted((FRONTEND / "src").rglob("*.ts*")):
        chars.update(ch for ch in path.read_text(encoding="utf-8") if ord(ch) > 0x7F)
    return "".join(sorted(chars))


def rename(font: object) -> None:
    names = font["name"]  # type: ignore[index]
    for rec in names.names:
        if rec.nameID in (1, 16):
            rec.string = FAMILY
        elif rec.nameID in (2, 17):
            rec.string = "Oblique"
        elif rec.nameID == 4:
            rec.string = f"{FAMILY} Oblique"
        elif rec.nameID == 6:
            rec.string = "AIONDisplay-Oblique"
        elif rec.nameID == 3:
            rec.string = f"{FAMILY} Oblique; subset for AION cockpit"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", required=True, help="SmileySans-Oblique.ttf from the upstream release")
    args = parser.parse_args(argv)
    try:
        from fontTools import subset
        from fontTools.ttLib import TTFont
    except ImportError:
        print("[fail] fontTools + brotli are required (see module docstring)", file=sys.stderr)
        return 2
    text = used_text()
    options = subset.Options()
    options.flavor = "woff2"
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    font = TTFont(args.source)
    sub = subset.Subsetter(options)
    sub.populate(text=text)
    sub.subset(font)
    rename(font)
    font.flavor = "woff2"
    font.save(str(OUT))
    print(f"[ok] {OUT.name}: {len(text)} chars, {OUT.stat().st_size // 1024} KiB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

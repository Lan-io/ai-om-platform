"""Rebuild the offline subset fonts for the 夜巡 cockpit (LAN-164).

Dev-time only; the collector and the cockpit server never run this. Needs fontTools + brotli
in a throwaway venv (they are not project dependencies):

    python3 -m venv /tmp/ftv
    /tmp/ftv/bin/pip install fonttools brotli
    /tmp/ftv/bin/python frontend/tools/build_yexun_fonts.py \\
        --noto-serif /tmp/ftv/src/NotoSerifSC\\[wght\\].ttf \\
        --noto-license /tmp/ftv/src/OFL.txt \\
        --plex-regular /tmp/ftv/src/IBMPlexMono-Regular.ttf \\
        --plex-medium /tmp/ftv/src/IBMPlexMono-Medium.ttf \\
        --plex-license /tmp/ftv/src/LICENSE.txt

Upstream sources & checksums (SIL OFL 1.1):
- Noto Serif SC: google/fonts `ofl/notoserifsc`
  commit: 8b0a1d0f5983c89bc2b93f1b5fb55f9e252744b5
  NotoSerifSC[wght].ttf sha256: 050080d9255a86808f2945bffac582b31ef32bc36411ce29563b4961670c66f9
  OFL.txt               sha256: 5e0da210fb04058a8c0087985d2d456b931c2579811a49655721d3cf0c36b6d6
  (No Reserved Font Name in OFL.txt; family name "Noto Serif SC" kept.)
- IBM Plex Mono: IBM/plex release `@ibm/plex-mono@2.5.0`
  ibm-plex-mono.zip     sha256: 6d23f01257663d8cc49a0d64c22ced630b79e0e2a0ac08a0da86e9a38bbc481c
  IBMPlexMono-Regular.ttf sha256: 7c6fbddca4b700be918f5f6183d9bd4464fa427fe435f0b480d77fe2bb8c5a43
  IBMPlexMono-Medium.ttf  sha256: 98fbd727aae340b236955879dabed4d991aac9e8e90b3b2a67ce4a59221cc97c
  LICENSE.txt           sha256: 7e6b2818edbd8f6a01ae80641cc8f16a51080d08fb4e532be3a0b6f74adb07da
  (Reserved Font Name "Plex" declared in LICENSE.txt, so the subset is a Modified Version
  and is renamed in nameID 1/2/3/4/6/16/17 to "Yexun Mono".)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
FRONTEND = TOOLS.parent
REPO = FRONTEND.parent
FONTS_OUT = FRONTEND / "src" / "assets" / "fonts"
LEVEL1_PATH = TOOLS / "gb_level1_3500.txt"

MONO_FAMILY = "Yexun Mono"
NOTO_PUNCTUATION = "·—–…“”‘’「」【】《》、，。；：！？（）／＋－×÷％°→←↑↓↗‹›■□●◌❚▶∅Δ−　"
MONO_EXTRA = "°·—–…‘’“”→←↑↓↗‹›■□●◌❚▶∅Δ−×÷"


def _scan_non_ascii(root: Path, glob_pattern: str) -> set[str]:
    chars: set[str] = set()
    for path in sorted(root.rglob(glob_pattern)):
        chars.update(ch for ch in path.read_text(encoding="utf-8") if ord(ch) > 0x7F and not ch.isspace())
    return chars


def _is_cjk(ch: str) -> bool:
    code = ord(ch)
    return (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0xF900 <= code <= 0xFAFF
        or 0x3000 <= code <= 0x303F
        or 0xFF00 <= code <= 0xFFEF
    )


def noto_serif_text() -> str:
    chars: set[str] = {chr(c) for c in range(0x20, 0x7F)}
    chars.update(NOTO_PUNCTUATION)
    level1 = LEVEL1_PATH.read_text(encoding="utf-8").strip()
    chars.update(ch for ch in level1 if not ch.isspace())
    chars.update(_scan_non_ascii(FRONTEND / "src", "*.ts*"))
    for md in sorted((REPO / "docs" / "designs").glob("yexun-*.md")):
        chars.update(ch for ch in md.read_text(encoding="utf-8") if ord(ch) > 0x7F and not ch.isspace())
    return "".join(sorted(chars))


def yexun_mono_text() -> str:
    chars: set[str] = {chr(c) for c in range(0x20, 0x7F)}
    chars.update(chr(c) for c in range(0xA0, 0x100))
    chars.update(MONO_EXTRA)
    for ch in _scan_non_ascii(FRONTEND / "src", "*.ts*"):
        if not _is_cjk(ch):
            chars.add(ch)
    return "".join(sorted(chars))


def _set_name(names: object, name_id: int, value: str) -> None:
    updated = False
    for rec in names.names:  # type: ignore[attr-defined]
        if rec.nameID == name_id:
            rec.string = value
            updated = True
    if not updated:
        names.setName(value, name_id, 3, 1, 1033)  # type: ignore[attr-defined]
        names.setName(value, name_id, 1, 0, 0)  # type: ignore[attr-defined]


def rename_yexun_mono(font: object, style: str) -> None:
    names = font["name"]  # type: ignore[index]
    ps_name = f"YexunMono-{style}"
    full_name = f"{MONO_FAMILY} {style}"
    _set_name(names, 1, MONO_FAMILY)
    _set_name(names, 2, style)
    _set_name(names, 3, f"{full_name}; Latin subset for Yexun cockpit")
    _set_name(names, 4, full_name)
    _set_name(names, 6, ps_name)
    _set_name(names, 16, MONO_FAMILY)
    _set_name(names, 17, style)
    for rec in names.names:  # type: ignore[attr-defined]
        if rec.nameID in (1, 2, 3, 4, 6, 16, 17):
            text = rec.toUnicode()
            if "plex" in text.lower():
                raise ValueError(f"Reserved Font Name 'Plex' leaked into nameID={rec.nameID}: {text!r}")


def set_noto_serif_names(font: object, style: str) -> None:
    names = font["name"]  # type: ignore[index]
    full_name = f"Noto Serif SC {style}"
    ps_name = f"NotoSerifSC-{style}"
    _set_name(names, 1, full_name)
    _set_name(names, 2, "Regular")
    _set_name(names, 3, f"{full_name}; subset for Yexun cockpit")
    _set_name(names, 4, full_name)
    _set_name(names, 6, ps_name)
    _set_name(names, 16, "Noto Serif SC")
    _set_name(names, 17, style)
    expected = {
        1: full_name,
        2: "Regular",
        3: f"{full_name}; subset for Yexun cockpit",
        4: full_name,
        6: ps_name,
        16: "Noto Serif SC",
        17: style,
    }
    for rec in names.names:  # type: ignore[attr-defined]
        if rec.nameID in expected:
            text = rec.toUnicode()
            if "extralight" in text.lower() or text != expected[rec.nameID]:
                raise ValueError(f"Unexpected Noto Serif SC nameID={rec.nameID}: {text!r}")


def _subset_font(font: object, text: str, out_path: Path) -> None:
    from fontTools import subset

    options = subset.Options()
    options.flavor = "woff2"
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    options.name_languages = ["*"]
    sub = subset.Subsetter(options)
    sub.populate(text=text)
    sub.subset(font)
    font.flavor = "woff2"  # type: ignore[attr-defined]
    font.save(str(out_path))  # type: ignore[attr-defined]
    size = out_path.stat().st_size
    print(f"[ok] {out_path.name}: {len(text)} chars, {size} bytes ({size / 1024:.1f} KiB)")


def _write_mono_license(src_license: Path, dest_license: Path) -> None:
    upstream = src_license.read_text(encoding="utf-8")
    header = (
        'Modified Version notice (LAN-164):\n'
        'YexunMono-Regular-Subset.woff2 and YexunMono-Medium-Subset.woff2 are\n'
        'Latin-subsetted Modified Versions derived from IBM Plex Mono\n'
        '(@ibm/plex-mono@2.5.0) and renamed to "Yexun Mono" in accordance with\n'
        'the Reserved Font Name ("Plex") clause below.\n\n'
    )
    dest_license.write_text(header + upstream, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--noto-serif", required=True, help="NotoSerifSC[wght].ttf path")
    parser.add_argument("--noto-license", required=True, help="Noto Serif SC OFL.txt path")
    parser.add_argument("--plex-regular", required=True, help="IBMPlexMono-Regular.ttf path")
    parser.add_argument("--plex-medium", required=True, help="IBMPlexMono-Medium.ttf path")
    parser.add_argument("--plex-license", required=True, help="IBM Plex Mono LICENSE.txt path")
    args = parser.parse_args(argv)

    try:
        from fontTools.ttLib import TTFont
        from fontTools.varLib import instancer
    except ImportError:
        print("[fail] fontTools + brotli are required (see module docstring)", file=sys.stderr)
        return 2

    FONTS_OUT.mkdir(parents=True, exist_ok=True)
    serif_text = noto_serif_text()
    mono_text = yexun_mono_text()

    for weight, style, out_name in (
        (600, "SemiBold", "NotoSerifSC-SemiBold-Subset.woff2"),
        (900, "Black", "NotoSerifSC-Black-Subset.woff2"),
    ):
        vf = TTFont(args.noto_serif)
        inst = instancer.instantiateVariableFont(vf, {"wght": float(weight)}, updateFontNames=True)
        inst["OS/2"].usWeightClass = weight  # type: ignore[index]
        set_noto_serif_names(inst, style)
        _subset_font(inst, serif_text, FONTS_OUT / out_name)

    (FONTS_OUT / "LICENSE-NotoSerifSC.txt").write_text(
        Path(args.noto_license).read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    for src_path, style, out_name in (
        (args.plex_regular, "Regular", "YexunMono-Regular-Subset.woff2"),
        (args.plex_medium, "Medium", "YexunMono-Medium-Subset.woff2"),
    ):
        font = TTFont(src_path)
        rename_yexun_mono(font, style)
        _subset_font(font, mono_text, FONTS_OUT / out_name)

    _write_mono_license(Path(args.plex_license), FONTS_OUT / "LICENSE-YexunMono-IBMPlex.txt")
    print("[ok] font licenses written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

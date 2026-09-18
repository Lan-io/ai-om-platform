"""Wrap markdown prose to a max line length (default 120). Skips code fences and tables."""

from __future__ import annotations

import argparse
import re
from pathlib import Path


def _wrap_chars(text: str, width: int, indent: str) -> list[str]:
    lines: list[str] = []
    rest = text
    first = True
    while rest:
        budget = width if first else width
        if first:
            prefix = indent
        else:
            prefix = " " * len(indent)
        room = budget - len(prefix)
        if room < 1:
            room = 1
        chunk = rest[:room]
        lines.append(prefix + chunk)
        rest = rest[len(chunk) :]
        first = False
    return lines


def wrap_text(text: str, width: int, indent: str) -> list[str]:
    if len(text) <= width:
        return [text]
    if not re.search(r"\s", text[len(indent) :]):
        return _wrap_chars(text[len(indent) :], width, indent)

    words: list[str] = []
    for part in re.split(r"(\s+)", text):
        if not part:
            continue
        words.append(part)
    lines: list[str] = []
    current = indent
    col = len(indent)
    for w in words:
        if w.isspace():
            if col + len(w) <= width:
                current += w
                col += len(w)
            else:
                lines.append(current.rstrip())
                current = indent
                col = len(indent)
            continue
        if col + len(w) > width and col > len(indent):
            lines.append(current.rstrip())
            current = indent + w.lstrip()
            col = len(current)
        else:
            current += w
            col += len(w)
    if current.strip():
        lines.append(current.rstrip())
    out = lines or [indent.rstrip()]
    if any(len(ln) > width for ln in out):
        body = text[len(indent) :] if text.startswith(indent) else text
        return _wrap_chars(body, width, indent)
    return out


def collapse_blank_lines(lines: list[str]) -> list[str]:
    out: list[str] = []
    blank = False
    for line in lines:
        if not line.strip():
            if blank:
                continue
            blank = True
            out.append("")
            continue
        blank = False
        out.append(line)
    while out and not out[0].strip():
        out.pop(0)
    while out and not out[-1].strip():
        out.pop()
    return out


def process_lines(lines: list[str], width: int) -> list[str]:
    out: list[str] = []
    in_fm = False
    fm_done = False
    in_code = False
    for line in lines:
        stripped = line.strip()
        if not fm_done:
            if stripped == "---":
                in_fm = not in_fm
                if not in_fm:
                    fm_done = True
                out.append(line)
                continue
            if in_fm:
                if line.startswith("description:") or line.startswith("  "):
                    content = line
                    if len(content) > width:
                        prefix = line[: line.index(line.strip())]
                        body = line.strip()
                        if body.startswith("description:"):
                            rest = body[len("description:") :].strip()
                            if rest in (">-", ">|"):
                                out.append(line)
                                continue
                        wrapped = wrap_text(body, width, prefix)
                        out.extend(wrapped)
                        continue
                out.append(line)
                continue
        if stripped.startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if in_code or stripped.startswith("|"):
            out.append(line)
            continue
        if not stripped:
            out.append(line)
            continue
        if len(line) <= width:
            out.append(line)
            continue
        m = re.match(r"^(\s*[-*+]\s+)(.*)$", line)
        if m:
            prefix, body = m.group(1), m.group(2)
            cont_indent = " " * len(prefix)
            wrapped = wrap_text(body, width, prefix)
            for i in range(1, len(wrapped)):
                wrapped[i] = cont_indent + wrapped[i][len(prefix) :].lstrip()
            out.extend(wrapped)
            continue
        m = re.match(r"^(\s*\d+\.\s+)(.*)$", line)
        if m:
            prefix, body = m.group(1), m.group(2)
            cont_indent = " " * len(prefix)
            wrapped = wrap_text(body, width, prefix)
            for i in range(1, len(wrapped)):
                wrapped[i] = cont_indent + wrapped[i][len(prefix) :].lstrip()
            out.extend(wrapped)
            continue
        wrapped = wrap_text(line.strip(), width, "")
        out.extend(wrapped)
    return collapse_blank_lines(out)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--width", type=int, default=120)
    args = parser.parse_args()
    for path in args.paths:
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        new_lines = process_lines(lines, args.width)
        path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        print(f"wrapped {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

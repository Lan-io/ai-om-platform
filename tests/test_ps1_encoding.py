"""PowerShell wrappers must be readable by Windows PowerShell 5.1.

Task Scheduler runs the wrappers with powershell.exe (5.1). It reads a UTF-8
file without a BOM as the system ANSI code page (GBK on the collector), so any
non-ASCII byte is mis-decoded. Keep wrappers ASCII, or save them as UTF-8 with BOM.
"""

from __future__ import annotations

import unittest
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
_UTF8_BOM = b"\xef\xbb\xbf"


class TestPs1Encoding(unittest.TestCase):
    def test_wrappers_exist(self) -> None:
        self.assertTrue(list(_SCRIPTS.glob("*.ps1")))

    def test_ps1_is_ascii_or_utf8_bom(self) -> None:
        for path in sorted(_SCRIPTS.glob("*.ps1")):
            data = path.read_bytes()
            if data.startswith(_UTF8_BOM):
                data[len(_UTF8_BOM):].decode("utf-8")
                continue
            bad = [i for i, b in enumerate(data) if b > 0x7F]
            self.assertFalse(
                bad,
                f"{path.name}: non-ASCII byte at offset {bad[:1]} without a UTF-8 BOM",
            )


if __name__ == "__main__":
    unittest.main()

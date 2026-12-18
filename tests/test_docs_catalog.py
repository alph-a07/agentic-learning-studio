#!/usr/bin/env python3
"""The docs course catalogue must match the bundled starter packs.

If this fails, run: python3 scripts/build-docs-catalog.py
"""

import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


class DocsCatalogSyncTest(unittest.TestCase):
    def test_catalog_is_up_to_date(self):
        proc = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "build-docs-catalog.py"), "--check"],
            capture_output=True, text=True, cwd=REPO,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()

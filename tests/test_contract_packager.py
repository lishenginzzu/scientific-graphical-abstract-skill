#!/usr/bin/env python3
"""Unit tests for atomic, strict contract_packager.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"


class TestContractPackager(unittest.TestCase):
    def test_preserves_all_contract_fields_and_case_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            case_file = tdir / "case.json"
            case_file.write_text(json.dumps({
                "case_id": "synthetic-case-42",
                "output_contract": {
                    "case_id": "string",
                    "editable_svg": "path",
                    "preview_png": "path",
                    "custom_required_field": "string"
                }
            }), encoding="utf-8")
            payload_file = tdir / "payload.json"
            payload_file.write_text(json.dumps({
                "editable_svg": "ga.svg",
                "preview_png": "ga.png",
                "custom_required_field": "verified"
            }), encoding="utf-8")
            out_file = tdir / "result.json"

            proc = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "contract_packager.py"),
                 "--case-json", str(case_file),
                 "--payload", str(payload_file),
                 "--out", str(out_file)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            result = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(result["case_id"], "synthetic-case-42")
            self.assertEqual(result["custom_required_field"], "verified")

    def test_rejects_duplicate_keys_in_payload(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            case_file = tdir / "case.json"
            case_file.write_text('{"case_id": "c1", "output_contract": {"a": "str"}}', encoding="utf-8")
            payload_file = tdir / "dup.json"
            payload_file.write_text('{"a": "1", "a": "2"}', encoding="utf-8")
            out_file = tdir / "result.json"

            proc = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "contract_packager.py"),
                 "--case-json", str(case_file),
                 "--payload", str(payload_file),
                 "--out", str(out_file)],
                capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(out_file.exists())


if __name__ == "__main__":
    unittest.main()

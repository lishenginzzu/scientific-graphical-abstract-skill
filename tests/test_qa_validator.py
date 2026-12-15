#!/usr/bin/env python3
"""Unit tests for ga_qa_validator.py (10-gate checks, thumbnail legibility, stale hash detection)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
EXAMPLE_SPEC = SKILL_ROOT / "examples" / "minimal_example_ga_spec.json"

sys.path.insert(0, str(SCRIPTS_DIR))
from ga_qa_validator import audit_svg, sha256_file  # noqa: E402


class TestQAValidator(unittest.TestCase):
    def test_valid_svg_and_stale_render_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            svg_path = tdir / "ga.svg"
            subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "ga_composer.py"),
                 "--spec", str(EXAMPLE_SPEC), "--out-svg", str(svg_path)],
                check=True, capture_output=True, text=True,
            )
            rr_path = tdir / "render_report.json"
            rr_path.write_text(json.dumps({
                "svg_sha256": sha256_file(svg_path),
            }), encoding="utf-8")

            res = audit_svg(svg_path, None, None, render_report_path=rr_path)
            self.assertTrue(res["passed"])
            self.assertTrue(res["gates"]["export_freshness"]["passed"])
            self.assertIn("min_equiv_print_pt", res["gates"]["thumbnail_and_hierarchy"])

            # Mutate SVG without updating render_report -> must detect stale preview!
            svg_path.write_text(svg_path.read_text(encoding="utf-8") + "\n<!-- modified -->\n", encoding="utf-8")
            res_stale = audit_svg(svg_path, None, None, render_report_path=rr_path)
            self.assertFalse(res_stale["passed"])
            self.assertFalse(res_stale["gates"]["export_freshness"]["passed"])

    def test_distorted_source_image_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            svg_path = Path(tmp) / "bad.svg"
            svg_path.write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400">'
                '<g id="layer-1"/><g id="layer-2"/><g id="layer-3"/>'
                '<text x="10" y="20" font-size="12">A</text>'
                '<text x="10" y="40" font-size="12">B</text>'
                '<text x="10" y="60" font-size="12">C</text>'
                '<text x="10" y="80" font-size="12">D</text>'
                '<text x="10" y="100" font-size="12">E</text>'
                '<image x="100" y="10" width="200" height="100" preserveAspectRatio="none" href="data:image/png;base64,AA=="/>'
                '</svg>',
                encoding="utf-8",
            )
            res = audit_svg(svg_path, None, None)
            self.assertFalse(res["gates"]["editability"]["passed"])
            self.assertEqual(res["gates"]["editability"]["distorted_image_count"], 1)

    def test_gate11_source_number_grounding_detects_ungrounded_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            svg_path = tdir / "ga.svg"
            subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "ga_composer.py"),
                 "--spec", str(EXAMPLE_SPEC), "--out-svg", str(svg_path)],
                check=True, capture_output=True, text=True,
            )
            ev_good = tdir / "ev_good.json"
            ev_good.write_text('{"text": "FE_CO values were 28.4, 46.2, and 94.6 percent."}', encoding="utf-8")
            res_good = audit_svg(svg_path, None, None, evidence_bundle_path=ev_good)
            self.assertTrue(res_good["gates"]["source_number_grounding"]["passed"])
            self.assertEqual(res_good["gates"]["source_number_grounding"]["ungrounded_values"], [])

            ev_bad = tdir / "ev_bad.json"
            ev_bad.write_text('{"text": "Only 28.4 and 46.2 were measured."}', encoding="utf-8")
            res_bad = audit_svg(svg_path, None, None, evidence_bundle_path=ev_bad)
            self.assertFalse(res_bad["gates"]["source_number_grounding"]["passed"])
            self.assertIn(94.6, res_bad["gates"]["source_number_grounding"]["ungrounded_values"])


if __name__ == "__main__":
    unittest.main()

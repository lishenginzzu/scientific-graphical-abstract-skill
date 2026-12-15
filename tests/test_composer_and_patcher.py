#!/usr/bin/env python3
"""Unit tests for ga_composer.py and svg_patcher.py (synthetic data only)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
EXAMPLE_SPEC = SKILL_ROOT / "examples" / "minimal_example_ga_spec.json"


class TestComposerAndPatcher(unittest.TestCase):
    def test_compile_example_and_patch_preserves_layers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            svg_v1 = tdir / "ga_v1.svg"
            prov = tdir / "provenance_map.json"
            proc = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "ga_composer.py"),
                 "--spec", str(EXAMPLE_SPEC),
                 "--out-svg", str(svg_v1),
                 "--out-provenance", str(prov)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(svg_v1.is_file())
            self.assertTrue(prov.is_file())

            root = ET.fromstring(svg_v1.read_text(encoding="utf-8"))
            layers = [e.attrib.get("id") for e in root.iter() if e.attrib.get("id", "").startswith("layer-")]
            self.assertEqual(len(layers), 7)

            # Apply source-preserving DOM patch
            patch_file = tdir / "patch.json"
            patch_file.write_text(json.dumps({
                "summary": "Synthetic unit test patch",
                "operations": [
                    {
                        "op": "update_text",
                        "target_id": "panel-results-hi-1-val",
                        "new_text": "94.6 ± 1.4%",
                        "source_id": "S3",
                        "reason": "Add SD to highlight"
                    }
                ]
            }), encoding="utf-8")

            svg_v2 = tdir / "ga_v2.svg"
            clog = tdir / "change_log.json"
            proc2 = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "svg_patcher.py"),
                 "--in-svg", str(svg_v1),
                 "--patch", str(patch_file),
                 "--out-svg", str(svg_v2),
                 "--out-changelog", str(clog)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            log_data = json.loads(clog.read_text(encoding="utf-8"))
            self.assertEqual(log_data["applied_count"], 1)
            self.assertEqual(log_data["failed_count"], 0)
            self.assertNotEqual(log_data["input_sha256"], log_data["output_sha256"])

            root2 = ET.fromstring(svg_v2.read_text(encoding="utf-8"))
            layers2 = [e.attrib.get("id") for e in root2.iter() if e.attrib.get("id", "").startswith("layer-")]
            self.assertEqual(len(layers2), 7)

    def test_scatter_and_line_render_data_markers_and_error_bars(self) -> None:
        spec = {
            "preset": "general_academic_widescreen",
            "palette": "okabe_ito_academic",
            "layout": "horizontal_4stage",
            "title": "Chart completeness test",
            "panels": [
                {"id": "p1", "role": "problem", "title": "P", "summary": "a", "entities": []},
                {"id": "p2", "role": "method", "title": "M", "summary": "b", "entities": []},
                {
                    "id": "p3", "role": "results", "title": "R", "width_weight": 1.3,
                    "chart": {
                        "type": "scatter", "x_label": "Dose", "y_label": "Response", "unit": "%",
                        "categories": ["d"],
                        "series": [
                            {"name": "Ctrl", "x_values": [1, 2, 4], "values": [10, 20, 28], "errors": [1, 2, 2]},
                            {"name": "Trt", "x_values": [1, 2, 4], "values": [12, 26, 45], "errors": [1, 2, 3], "significance": ["", "*", "**"]},
                        ],
                    },
                },
                {"id": "p4", "role": "conclusion", "title": "C", "summary": "z", "entities": []},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            spec_file = tdir / "spec.json"
            spec_file.write_text(json.dumps(spec), encoding="utf-8")
            svg_out = tdir / "scatter.svg"
            proc = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "ga_composer.py"),
                 "--spec", str(spec_file), "--out-svg", str(svg_out)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            raw = svg_out.read_text(encoding="utf-8")
            self.assertIn('data-chart-type="scatter"', raw)
            self.assertIn("<circle", raw)          # circle markers for first series
            self.assertIn("<rect", raw)            # square markers for second series
            self.assertIn("stroke-width=\"1.3\"", raw)  # error bars
            self.assertIn("**", raw)               # significance marker

    def test_small_scale_ticks_unique_and_hbar_label_clears_error_bar(self) -> None:
        spec = {
            "case_id": "synthetic-precision-ticks",
            "layout": "grid_2x2",
            "title": "Small Scale Precision & HBar Error Clearance",
            "panels": [
                {
                    "id": "p1", "role": "problem", "title": "Small Scatter",
                    "chart": {
                        "type": "scatter",
                        "series": [{"name": "A", "x_values": [0.1, 0.5, 1.0], "values": [0.015, 0.05, 0.125]}],
                    },
                },
                {"id": "p2", "role": "method", "title": "M", "summary": "m", "entities": []},
                {
                    "id": "p3", "role": "results", "title": "HBar Err",
                    "chart": {
                        "type": "horizontal_bar",
                        "categories": ["WT", "M1"],
                        "series": [{"name": "Kcat", "values": [0.015, 0.125], "errors": [0.005, 0.02], "significance": ["", "***"]}],
                    },
                },
                {"id": "p4", "role": "conclusion", "title": "C", "summary": "c", "entities": []},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            spec_file = tdir / "spec.json"
            spec_file.write_text(json.dumps(spec), encoding="utf-8")
            svg_out = tdir / "out.svg"
            proc = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "ga_composer.py"),
                 "--spec", str(spec_file), "--out-svg", str(svg_out)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            root = ET.fromstring(svg_out.read_text(encoding="utf-8"))
            # 1) Verify small-scale scatter Y-axis ticks are all unique (no duplicate 0.0 / 0.1)
            scatter_labels = next(e for e in root.iter() if e.attrib.get("id") == "p1-chart-labels")
            y_ticks = [
                "".join(t.itertext()).strip()
                for t in scatter_labels
                if t.tag.endswith("text") and t.attrib.get("text-anchor") == "end"
            ]
            self.assertEqual(len(y_ticks), 5)
            self.assertEqual(len(set(y_ticks)), 5, f"Duplicate small-scale Y ticks: {y_ticks}")

            # 2) Verify horizontal_bar value text x is strictly to the right of every error bar x2
            hbar_geom = next(e for e in root.iter() if e.attrib.get("id") == "p3-chart")
            hbar_labels = next(e for e in root.iter() if e.attrib.get("id") == "p3-chart-labels")
            err_right_xs = [
                float(ln.attrib["x2"])
                for ln in hbar_geom
                if ln.tag.endswith("line") and ln.attrib.get("stroke-width") == "1.3"
                and ln.attrib.get("y1") == ln.attrib.get("y2")
            ]
            val_xs = [
                float(t.attrib["x"])
                for t in hbar_labels
                if t.tag.endswith("text") and t.attrib.get("text-anchor") == "start"
            ]
            self.assertEqual(len(err_right_xs), 2)
            self.assertEqual(len(val_xs), 2)
            for ex, vx in zip(err_right_xs, val_xs):
                self.assertGreater(vx, ex, f"HBar label x={vx} overlaps error bar x2={ex}")

    def test_spatial_schematic_and_all_10_gates_pass_on_example(self) -> None:
        sys.path.insert(0, str(SCRIPTS_DIR))
        from ga_qa_validator import audit_svg
        with tempfile.TemporaryDirectory() as tmp:
            svg_out = Path(tmp) / "example_v4.svg"
            proc = subprocess.run(
                [sys.executable, "-B", str(SCRIPTS_DIR / "ga_composer.py"),
                 "--spec", str(EXAMPLE_SPEC), "--out-svg", str(svg_out)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            raw = svg_out.read_text(encoding="utf-8")
            self.assertIn('data-element-role="spatial-schematic"', raw)
            self.assertIn('data-relation="inhibition"', raw)
            self.assertIn("CO₂", raw)      # Unicode scientific formula normalization
            self.assertIn("Ni-N₄", raw)
            self.assertIn('d="M ', raw)    # Curved Bezier schematic edge
            qa = audit_svg(svg_out, None, None)
            self.assertTrue(qa["hard_gate_passed"], qa)
            self.assertTrue(qa["gates"]["thumbnail_and_hierarchy"]["passed"], qa["gates"]["thumbnail_and_hierarchy"])
            self.assertTrue(qa["all_gates_passed"], f"Advisory failures: {qa.get('advisory_gate_failures')}")


if __name__ == "__main__":
    unittest.main()

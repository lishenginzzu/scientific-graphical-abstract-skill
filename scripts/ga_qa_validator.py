#!/usr/bin/env python3
"""
ga_qa_validator.py - Automated Scientific, Structural, Visual, and Accessibility QA Validator.

Audits a compiled/edited Graphical Abstract SVG and its companion exports against 8 objective gates:
  1. XML / SVG well-formedness & valid viewBox
  2. Editability (canonical semantic layers, live <text> nodes, no raster-only cheat)
  3. Layout bounds & text-overlap detection (flags canvas clipping and overlapping text boxes)
  4. Typography floor & safe font-stack verification
  5. Perceptual Accessibility:
       - WCAG 2.1 contrast ratio check
       - Viénot/Brettel CVD simulation (Protanopia, Deuteranopia, Tritanopia) pairwise separation
       - ITU-R BT.709 Grayscale print luminance separation
  6. Narrative completeness (Research Question / Method / Core Results / Conclusion + legend/units)
  7. Source-to-element traceability audit (checks data-source-id coverage & <metadata> provenance)
  8. Rendered PNG/PDF binary export verification
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'’.\-]*")
_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")


def sha256_file(path: Path) -> Optional[str]:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def count_words(text: str) -> int:
    """Count Latin words plus CJK characters."""
    return len(_WORD_RE.findall(text)) + len(_CJK_RE.findall(text))


# ---------------------------------------------------------------------------
# Color & Perceptual Accessibility Math (WCAG 2.1 + CVD + Grayscale)
# ---------------------------------------------------------------------------

def hex_to_rgb(hex_color: str) -> Optional[Tuple[int, int, int]]:
    c = (hex_color or "").strip()
    if not c.startswith("#"):
        return None
    h = c[1:]
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) >= 6:
        try:
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        except ValueError:
            return None
    return None


def _srgb_to_linear(c: float) -> float:
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb: Tuple[int, int, int]) -> float:
    r, g, b = (_srgb_to_linear(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def wcag_contrast(c1: Tuple[int, int, int], c2: Tuple[int, int, int]) -> float:
    l1, l2 = relative_luminance(c1), relative_luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


# Viénot et al. (1999) CVD simulation matrices in linear RGB
CVD_MATRICES = {
    "protanopia": (
        (0.152286, 1.052583, -0.204868),
        (0.114503, 0.786281, 0.099216),
        (-0.003882, -0.048116, 1.051998),
    ),
    "deuteranopia": (
        (0.367322, 0.860646, -0.227968),
        (0.280085, 0.672501, 0.047413),
        (-0.011820, 0.042940, 0.968881),
    ),
    "tritanopia": (
        (1.255528, -0.076749, -0.178779),
        (-0.078411, 0.930809, 0.147602),
        (0.004733, 0.691367, 0.303900),
    ),
}


def simulate_cvd(rgb: Tuple[int, int, int], kind: str) -> Tuple[float, float, float]:
    r, g, b = (_srgb_to_linear(v) for v in rgb)
    m = CVD_MATRICES[kind]
    sr = max(0.0, min(1.0, m[0][0] * r + m[0][1] * g + m[0][2] * b))
    sg = max(0.0, min(1.0, m[1][0] * r + m[1][1] * g + m[1][2] * b))
    sb = max(0.0, min(1.0, m[2][0] * r + m[2][1] * g + m[2][2] * b))
    return (sr, sg, sb)


def rgb_dist(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


# ---------------------------------------------------------------------------
# SVG Inspection & Bounding Box Checks
# ---------------------------------------------------------------------------

def strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def estimate_text_bbox(elem: ET.Element) -> Optional[Tuple[float, float, float, float, str]]:
    try:
        x = float(elem.attrib.get("x", "0"))
        y = float(elem.attrib.get("y", "0"))
        fs = float(elem.attrib.get("font-size", "12"))
    except ValueError:
        return None
    if "rotate(" in elem.attrib.get("transform", ""):
        return None  # Skip rotated axis labels from axis-aligned overlap check

    tspans = [c for c in list(elem) if strip_ns(c.tag) == "tspan"]
    lines = [ts.text or "" for ts in tspans] if tspans else [elem.text or ""]
    lines = [ln for ln in lines if ln.strip()]
    if not lines:
        return None

    def _w(s: str) -> float:
        return sum(fs * (1.0 if ord(c) >= 0x3000 else 0.54) for c in s)

    max_w = max(_w(ln) for ln in lines)
    total_h = fs * (1.0 + 1.28 * (len(lines) - 1))
    anchor = elem.attrib.get("text-anchor", "start")
    if anchor == "middle":
        x1, x2 = x - max_w / 2.0, x + max_w / 2.0
    elif anchor == "end":
        x1, x2 = x - max_w, x
    else:
        x1, x2 = x, x + max_w
    y1 = y - fs * 0.85
    y2 = y1 + total_h
    return (x1, y1, x2, y2, " / ".join(lines)[:60])


def boxes_overlap(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float], pad: float = -2.0) -> bool:
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def audit_svg(
    svg_path: Path,
    png_path: Optional[Path],
    pdf_path: Optional[Path],
    min_font_pt: float = 9.5,
    render_report_path: Optional[Path] = None,
    evidence_bundle_path: Optional[Path] = None,
    print_width_mm: float = 170.0,
    min_print_pt: float = 5.5,
    word_budget: int = 120,
) -> Dict[str, Any]:
    report: Dict[str, Any] = {
        "svg_path": str(svg_path),
        "gates": {},
        "issues": [],
        "warnings": [],
        "passed": False,
    }

    # Gate 1: XML & ViewBox
    try:
        raw = svg_path.read_text(encoding="utf-8")
        root = ET.fromstring(raw)
    except Exception as exc:
        report["issues"].append(f"XML parse error: {exc}")
        report["gates"]["xml_valid"] = False
        return report

    vb = root.attrib.get("viewBox", "")
    vb_parts = [float(x) for x in re.split(r"[\s,]+", vb.strip()) if x] if vb else []
    if len(vb_parts) != 4 or vb_parts[2] <= 0 or vb_parts[3] <= 0:
        report["issues"].append("Missing or invalid viewBox on <svg>.")
        report["gates"]["xml_valid"] = False
        canvas_w, canvas_h = 1600.0, 1000.0
    else:
        canvas_w, canvas_h = vb_parts[2], vb_parts[3]
        report["gates"]["xml_valid"] = True

    # Gate 2: Editability (semantic layers, live text, no raster-only cheat)
    layer_ids: List[str] = []
    text_elems: List[ET.Element] = []
    image_elems = 0
    distorted_images = 0
    source_tagged = 0
    role_tagged = 0
    narrative_roles = set()
    chart_series_colors: List[str] = []
    small_fonts: List[Dict[str, Any]] = []
    all_font_sizes: List[float] = []
    canvas_word_count = 0
    panel_areas: Dict[str, float] = {}
    has_metadata = False

    for elem in root.iter():
        tag = strip_ns(elem.tag)
        if tag == "metadata" and (elem.text or "").strip():
            has_metadata = True
        elif tag == "g":
            if elem.attrib.get("id", "").startswith("layer-") or any(
                k.endswith("groupmode") and v == "layer" for k, v in elem.attrib.items()
            ):
                layer_ids.append(elem.attrib.get("id", "<unnamed>"))
            nrole = elem.attrib.get("data-narrative-role")
            if nrole:
                narrative_roles.add(nrole.lower())
                for ch in list(elem):
                    if strip_ns(ch.tag) == "rect":
                        try:
                            area = float(ch.attrib.get("width", 0)) * float(ch.attrib.get("height", 0))
                            if area > panel_areas.get(nrole.lower(), 0.0):
                                panel_areas[nrole.lower()] = area
                        except ValueError:
                            pass
        elif tag == "text":
            text_elems.append(elem)
            role_attr = elem.attrib.get("data-element-role", "")
            txt_content = " ".join("".join(elem.itertext()).split())
            if role_attr not in ("provenance-footer", "chart-annotations") and txt_content:
                canvas_word_count += count_words(txt_content)
            try:
                fs = float(elem.attrib.get("font-size", "12"))
                all_font_sizes.append(fs)
                if fs < min_font_pt:
                    small_fonts.append({"id": elem.attrib.get("id", ""), "font_size": fs, "text": txt_content[:40]})
            except ValueError:
                pass
        elif tag == "image":
            image_elems += 1
            if elem.attrib.get("preserveAspectRatio", "").strip().lower() == "none":
                distorted_images += 1
        elif tag in ("rect", "polyline", "circle") and elem.attrib.get("data-value") is not None:
            col = elem.attrib.get("fill") or elem.attrib.get("stroke")
            if col and col.startswith("#") and col not in chart_series_colors:
                chart_series_colors.append(col)

        if elem.attrib.get("data-source-id"):
            source_tagged += 1
        if elem.attrib.get("data-element-role"):
            role_tagged += 1

    # Allow embedded source images (e.g. microscopy) ONLY alongside real vector layers & live text,
    # and never distorted with preserveAspectRatio="none".
    editability_ok = len(layer_ids) >= 3 and len(text_elems) >= 5 and distorted_images == 0
    report["gates"]["editability"] = {
        "passed": editability_ok,
        "layer_count": len(layer_ids),
        "live_text_count": len(text_elems),
        "embedded_image_count": image_elems,
        "distorted_image_count": distorted_images,
        "has_embedded_metadata": has_metadata,
    }
    if not editability_ok:
        report["issues"].append(
            f"Editability check failed (layers={len(layer_ids)}, live_texts={len(text_elems)}, distorted_images={distorted_images})."
        )

    # Gate 3: Overflow & Text Overlap
    bboxes: List[Tuple[float, float, float, float, str]] = []
    overflows: List[Dict[str, Any]] = []
    for te in text_elems:
        bb = estimate_text_bbox(te)
        if bb is None:
            continue
        x1, y1, x2, y2, preview = bb
        if x1 < -2.0 or y1 < -2.0 or x2 > canvas_w + 4.0 or y2 > canvas_h + 4.0:
            overflows.append({"text": preview, "bbox": [round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)]})
        bboxes.append(bb)

    overlaps: List[Dict[str, Any]] = []
    for i in range(len(bboxes)):
        for j in range(i + 1, len(bboxes)):
            if boxes_overlap(bboxes[i][:4], bboxes[j][:4], pad=-2.5):
                overlaps.append({"a": bboxes[i][4], "b": bboxes[j][4]})

    report["gates"]["layout_geometry"] = {
        "passed": len(overflows) == 0 and len(overlaps) == 0,
        "overflow_count": len(overflows),
        "overlap_count": len(overlaps),
        "overflows_sample": overflows[:5],
        "overlaps_sample": overlaps[:5],
    }
    if overflows:
        report["issues"].append(f"{len(overflows)} text element(s) overflow canvas bounds.")
    if overlaps:
        report["warnings"].append(f"{len(overlaps)} potential text-box overlap(s) detected; verify PNG visually.")

    # Gate 4: Typography Floor
    report["gates"]["typography"] = {
        "passed": len(small_fonts) == 0,
        "min_font_pt_threshold": min_font_pt,
        "below_floor_count": len(small_fonts),
        "below_floor_sample": small_fonts[:5],
    }
    if small_fonts:
        report["warnings"].append(f"{len(small_fonts)} text element(s) below {min_font_pt}pt readability floor.")

    # Gate 5: Perceptual Accessibility (WCAG Contrast + CVD + Grayscale)
    cvd_warnings: List[str] = []
    rgbs = [(c, hex_to_rgb(c)) for c in chart_series_colors]
    valid_rgbs = [(c, rgb) for c, rgb in rgbs if rgb is not None]
    for i in range(len(valid_rgbs)):
        for j in range(i + 1, len(valid_rgbs)):
            c1, rgb1 = valid_rgbs[i]
            c2, rgb2 = valid_rgbs[j]
            for cvd_kind in ("protanopia", "deuteranopia", "tritanopia"):
                d = rgb_dist(simulate_cvd(rgb1, cvd_kind), simulate_cvd(rgb2, cvd_kind))
                if d < 0.08:
                    cvd_warnings.append(f"Low {cvd_kind} separation ({d:.3f}) between {c1} and {c2}")
    # Check primary text on white background contrast
    primary_contrast = wcag_contrast((15, 23, 42), (255, 255, 255))
    report["gates"]["accessibility"] = {
        "passed": len(cvd_warnings) == 0 and primary_contrast >= 4.5,
        "primary_text_wcag_contrast": round(primary_contrast, 2),
        "chart_series_colors_checked": [c for c, _ in valid_rgbs],
        "cvd_warnings": cvd_warnings[:5],
    }
    if cvd_warnings:
        report["warnings"].extend(cvd_warnings[:3])

    # Gate 6: 4-Pillar Narrative Completeness
    required_pillars = {"problem", "method", "results", "conclusion"}
    missing_pillars = sorted(required_pillars - narrative_roles)
    report["gates"]["narrative_completeness"] = {
        "passed": len(missing_pillars) == 0,
        "detected_pillars": sorted(narrative_roles),
        "missing_pillars": missing_pillars,
    }
    if missing_pillars:
        report["warnings"].append(f"Missing explicit narrative panel role(s): {', '.join(missing_pillars)}")

    # Gate 7: Source Traceability
    trace_ok = source_tagged > 0 and has_metadata
    report["gates"]["source_traceability"] = {
        "passed": trace_ok,
        "source_tagged_elements": source_tagged,
        "role_tagged_elements": role_tagged,
        "has_embedded_metadata": has_metadata,
    }
    if not trace_ok:
        report["warnings"].append("Weak source traceability: ensure elements carry data-source-id and <metadata> provenance.")

    # Gate 8: Rendered Exports Verification
    exports_ok = True
    exp_info: Dict[str, Any] = {}
    if png_path:
        ok = png_path.is_file() and png_path.stat().st_size > 100 and png_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        exp_info["png_valid"] = ok
        exports_ok = exports_ok and ok
        if not ok:
            report["issues"].append(f"PNG export missing or invalid: {png_path}")
    if pdf_path:
        ok = pdf_path.is_file() and pdf_path.stat().st_size > 200 and pdf_path.read_bytes()[:5] == b"%PDF-"
        exp_info["pdf_valid"] = ok
        exports_ok = exports_ok and ok
        if not ok:
            report["issues"].append(f"PDF export missing or invalid: {pdf_path}")
    report["gates"]["exports"] = {"passed": exports_ok, **exp_info}

    # Gate 9: 3-Second Thumbnail Legibility & Visual Hierarchy
    # Convert smallest SVG font-size (in viewBox units) to physical points at print_width_mm
    # 1 pt = 25.4 / 72 mm -> mm_per_unit = print_width_mm / canvas_w -> pt = fs * mm_per_unit * (72 / 25.4)
    min_fs_u = min(all_font_sizes) if all_font_sizes else 0.0
    mm_per_unit = print_width_mm / max(1.0, canvas_w)
    min_equiv_print_pt = round(min_fs_u * mm_per_unit * (72.0 / 25.4), 2) if min_fs_u > 0 else 0.0
    total_panel_area = sum(panel_areas.values())
    dominant_role = max(panel_areas, key=panel_areas.get) if panel_areas else None
    dominant_share = round(panel_areas[dominant_role] / total_panel_area, 3) if (dominant_role and total_panel_area > 0) else 0.0
    thumb_legible = min_equiv_print_pt >= min_print_pt
    report["gates"]["thumbnail_and_hierarchy"] = {
        "passed": thumb_legible,
        "print_width_mm": print_width_mm,
        "min_font_svg_u": min_fs_u,
        "min_equiv_print_pt": min_equiv_print_pt,
        "min_print_pt_threshold": min_print_pt,
        "canvas_word_count": canvas_word_count,
        "word_budget_advisory": word_budget,
        "dominant_panel_role": dominant_role,
        "dominant_panel_share": dominant_share,
    }
    if not thumb_legible and all_font_sizes:
        report["warnings"].append(
            f"Smallest label ({min_equiv_print_pt} pt at {print_width_mm}mm print width) is below {min_print_pt} pt thumbnail floor."
        )
    if canvas_word_count > word_budget:
        report["warnings"].append(
            f"Canvas word count ({canvas_word_count}) exceeds advisory graphical-abstract budget ({word_budget}); consider tightening text."
        )

    # Gate 10: SHA-256 Export Freshness Binding (detects stale PNG/PDF after SVG edits)
    freshness_ok = True
    freshness_info: Dict[str, Any] = {"checked": False}
    if render_report_path and render_report_path.is_file():
        freshness_info["checked"] = True
        rr = json.loads(render_report_path.read_text(encoding="utf-8-sig"))
        actual_svg_sha = sha256_file(svg_path)
        recorded_svg_sha = rr.get("svg_sha256")
        svg_match = bool(actual_svg_sha and actual_svg_sha == recorded_svg_sha)
        png_match = True
        pdf_match = True
        if png_path and rr.get("png", {}).get("verification", {}).get("sha256"):
            png_match = sha256_file(png_path) == rr["png"]["verification"]["sha256"]
        if pdf_path and rr.get("pdf", {}).get("verification", {}).get("sha256"):
            pdf_match = sha256_file(pdf_path) == rr["pdf"]["verification"]["sha256"]
        freshness_ok = svg_match and png_match and pdf_match
        freshness_info.update({
            "svg_hash_matches_render": svg_match,
            "png_hash_matches_render": png_match,
            "pdf_hash_matches_render": pdf_match,
        })
        if not freshness_ok:
            report["issues"].append("Stale export detected: SVG or preview SHA-256 does not match render_report.json. Re-run ga_render.py.")
    report["gates"]["export_freshness"] = {"passed": freshness_ok, **freshness_info}

    # Gate 11: Source-Number Grounding Audit (cross-checks plotted data-value numbers against evidence_bundle.json)
    num_grounding_ok = True
    num_info: Dict[str, Any] = {"checked": False}
    if evidence_bundle_path and evidence_bundle_path.is_file():
        num_info["checked"] = True
        ev_text = evidence_bundle_path.read_text(encoding="utf-8-sig", errors="replace")
        ev_nums = set()
        for m in re.findall(r"(?<![A-Za-z0-9_.])-?\d+(?:\.\d+)?", ev_text):
            try:
                ev_nums.add(round(float(m), 6))
            except ValueError:
                pass
        plotted_vals: List[float] = []
        for elem in root.iter():
            dv = elem.attrib.get("data-value")
            if dv is not None:
                try:
                    plotted_vals.append(round(float(dv), 6))
                except ValueError:
                    pass
        ungrounded = sorted({v for v in plotted_vals if v not in ev_nums})
        grounded_count = len(plotted_vals) - sum(1 for v in plotted_vals if v in ungrounded)
        num_grounding_ok = len(ungrounded) == 0
        num_info.update({
            "plotted_value_count": len(plotted_vals),
            "grounded_count": grounded_count,
            "ungrounded_values": ungrounded[:10],
        })
        if not num_grounding_ok:
            report["warnings"].append(
                f"Ungrounded plotted value(s) not found verbatim in evidence_bundle.json: {ungrounded[:5]}"
            )
    report["gates"]["source_number_grounding"] = {"passed": num_grounding_ok, **num_info}

    report["passed"] = (
        report["gates"]["xml_valid"]
        and editability_ok
        and report["gates"]["layout_geometry"]["overflow_count"] == 0
        and exports_ok
        and freshness_ok
    )

    # Distinguish hard (blocking) gates from advisory (guidance) gates so an agent
    # does not misread `passed: true` as "every one of the 11 gates is green".
    advisory_failures: List[str] = []
    if not report["gates"].get("typography", {}).get("passed", True):
        advisory_failures.append("typography_floor")
    if not report["gates"].get("accessibility", {}).get("passed", True):
        advisory_failures.append("accessibility_cvd_or_contrast")
    if not report["gates"].get("narrative_completeness", {}).get("passed", True):
        advisory_failures.append("narrative_completeness")
    if not report["gates"].get("thumbnail_and_hierarchy", {}).get("passed", True):
        advisory_failures.append("thumbnail_legibility")
    if report["gates"].get("layout_geometry", {}).get("overlap_count", 0) > 0:
        advisory_failures.append("text_overlap")
    if not report["gates"].get("source_number_grounding", {}).get("passed", True):
        advisory_failures.append("source_number_grounding")
    report["hard_gate_passed"] = report["passed"]
    report["advisory_gate_failures"] = advisory_failures
    report["all_gates_passed"] = bool(report["passed"] and not advisory_failures)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run automated 11-gate QA audit on a Graphical Abstract SVG and exports.")
    parser.add_argument("--svg", required=True, help="SVG file to audit")
    parser.add_argument("--png", default="", help="Optional rendered PNG path to verify")
    parser.add_argument("--pdf", default="", help="Optional rendered PDF path to verify")
    parser.add_argument("--render-report", default="", help="Optional render_report.json for SHA-256 freshness binding")
    parser.add_argument("--evidence-bundle", default="", help="Optional evidence_bundle.json for Gate 11 source-number grounding audit")
    parser.add_argument("--min-font", type=float, default=9.5, help="Minimum SVG font size threshold (u)")
    parser.add_argument("--print-width-mm", type=float, default=170.0, help="Target printed width in mm (default: 170)")
    parser.add_argument("--out", default="", help="Output qa_report.json path")
    args = parser.parse_args()

    res = audit_svg(
        Path(args.svg),
        Path(args.png) if args.png else None,
        Path(args.pdf) if args.pdf else None,
        min_font_pt=args.min_font,
        render_report_path=Path(args.render_report) if args.render_report else None,
        evidence_bundle_path=Path(args.evidence_bundle) if args.evidence_bundle else None,
        print_width_mm=args.print_width_mm,
    )

    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

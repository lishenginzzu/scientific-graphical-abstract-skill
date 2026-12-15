#!/usr/bin/env python3
"""
ga_composer.py - Deterministic Semantic IR (ga_spec.json) -> Layered Editable Scientific SVG Compiler.

Compiles a structured, source-bound Graphical Abstract specification into a publication-grade,
fully editable SVG (Inkscape / Illustrator / Figma compatible) with:
  - 7 canonical semantic layers (inkscape:groupmode="layer")
  - Live <text>/<tspan> typography with CJK + Latin aware line wrapping
  - Pure-vector scientific icons (via svg_icons.py)
  - Native editable SVG data charts (bar, grouped_bar, horizontal_bar, line, scatter, heatmap)
    with error bars, significance markers, grayscale-distinguishable patterns/markers, and units
  - Causal/spatial connectors (flow, activation, inhibition T-bar, dashed hypothesis)
  - Scale bars, synchronized legends, experimental condition badges, and embedded <metadata>
  - Automatic provenance_map.json generation for independent auditability
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
import math
import mimetypes
import re
import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from svg_icons import render_icon  # noqa: E402


# ---------------------------------------------------------------------------
# Text measurement & wrapping (Latin + CJK aware)
# ---------------------------------------------------------------------------

def estimate_char_width(ch: str, font_size: float) -> float:
    code = ord(ch)
    # CJK Unified Ideographs & fullwidth punctuation
    if (
        0x4E00 <= code <= 0x9FFF
        or 0x3000 <= code <= 0x303F
        or 0xFF00 <= code <= 0xFFEF
        or 0x3400 <= code <= 0x4DBF
    ):
        return font_size * 1.02
    if ch in "ilIjt1.,;:|!' ":
        return font_size * 0.34
    if ch in "mwMW@#%&":
        return font_size * 0.82
    if ch.isupper():
        return font_size * 0.66
    return font_size * 0.56


def estimate_text_width(text: str, font_size: float) -> float:
    return sum(estimate_char_width(c, font_size) for c in text)


_SUB_DIGITS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_CHEM_FORMULA_RE = re.compile(
    r"\b(CO2|H2O|H2|O2|N2|NH3|CH4|NO2|SO2|H2O2|KHCO3|NaHCO3|CaCl2|MgCl2|Fe2O3|TiO2|SiO2|Al2O3|Ni-N4|Fe-N4|Co-N4|Cu-N4|NO3)\b"
)


def format_scientific_text(text: str) -> str:
    """Normalize common ASCII scientific notations into publication-grade Unicode typography."""
    if not text:
        return text
    s = str(text)
    s = s.replace("+/-", "±").replace("<->", "↔").replace("->", "→").replace("<-", "←")
    s = re.sub(r"(?<=\d)\s*uM\b", " μM", s)
    s = re.sub(r"(?<=\d)\s*um\b", " μm", s)
    s = re.sub(r"(?<=\d)\s*ug\b", " μg", s)
    s = re.sub(r"(?<=\d)\s*uL\b", " μL", s)
    s = re.sub(r"\buM\b", "μM", s)
    s = re.sub(r"\bum\b", "μm", s)
    s = _CHEM_FORMULA_RE.sub(lambda m: m.group(0).translate(_SUB_DIGITS), s)
    return s


def wrap_text(text: str, max_width: float, font_size: float, max_lines: int = 8) -> List[str]:
    """Wrap mixed Latin/CJK text to fit cleanly within max_width without overflow."""
    if not text:
        return []
    text = format_scientific_text(text)
    paragraphs = str(text).splitlines()
    lines: List[str] = []

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        # Tokenize keeping spaces for Latin while allowing breaks between CJK chars
        tokens: List[str] = []
        buf = ""
        for ch in para:
            if ord(ch) >= 0x3000:
                if buf:
                    tokens.append(buf)
                    buf = ""
                tokens.append(ch)
            elif ch == " ":
                if buf:
                    tokens.append(buf)
                    buf = ""
                tokens.append(" ")
            else:
                buf += ch
        if buf:
            tokens.append(buf)

        current = ""
        for tok in tokens:
            if tok == " " and not current:
                continue
            candidate = current + tok
            if estimate_text_width(candidate, font_size) <= max_width or not current:
                current = candidate
            else:
                lines.append(current.rstrip())
                current = "" if tok == " " else tok
                if len(lines) >= max_lines:
                    break
        if current and len(lines) < max_lines:
            lines.append(current.rstrip())
        if len(lines) >= max_lines:
            break

    # Safety clamp: if last line still exceeds max_width (e.g. a single long token), trim gently
    clamped: List[str] = []
    for ln in lines[:max_lines]:
        if estimate_text_width(ln, font_size) > max_width and len(ln) > 4:
            while len(ln) > 4 and estimate_text_width(ln + "…", font_size) > max_width:
                ln = ln[:-1]
            ln = ln.rstrip() + "…"
        clamped.append(ln)
    return clamped


def svg_text_block(
    elem_id: str,
    x: float,
    y: float,
    lines: List[str],
    font_size: float,
    fill: str,
    font_family: str,
    font_weight: str = "400",
    anchor: str = "start",
    line_height: float = 1.32,
    source_id: str = "",
    role: str = "label",
) -> Tuple[str, float]:
    """Return (<text> SVG string, bottom_y)."""
    if not lines:
        return "", y
    src_attr = f' data-source-id="{escape(source_id)}"' if source_id else ""
    parts = [
        f'<text id="{escape(elem_id)}" x="{x:.1f}" y="{y:.1f}" '
        f'font-family="{escape(font_family)}" font-size="{font_size:.1f}" '
        f'font-weight="{escape(font_weight)}" fill="{escape(fill)}" '
        f'text-anchor="{escape(anchor)}" data-element-role="{escape(role)}"{src_attr}>'
    ]
    step = font_size * line_height
    for idx, line in enumerate(lines):
        dy = "0" if idx == 0 else f"{step:.1f}"
        parts.append(f'<tspan x="{x:.1f}" dy="{dy}">{escape(line)}</tspan>')
    parts.append("</text>")
    bottom_y = y + step * max(0, len(lines) - 1) + font_size * 0.3
    return "".join(parts), bottom_y


# ---------------------------------------------------------------------------
# Preset & palette loading
# ---------------------------------------------------------------------------

def load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def get_preset(name: str) -> Dict[str, Any]:
    data = load_json(SKILL_ROOT / "configs" / "journal_presets.json")
    presets = data.get("presets", {})
    return presets.get(name) or presets["general_academic_widescreen"]


def get_palette(name: str) -> Dict[str, Any]:
    data = load_json(SKILL_ROOT / "configs" / "palettes.json")
    palettes = data.get("palettes", {})
    return palettes.get(name) or palettes["okabe_ito_academic"]


# ---------------------------------------------------------------------------
# Layout calculators
# ---------------------------------------------------------------------------

def compute_panel_rects(
    layout_name: str,
    panels: List[Dict[str, Any]],
    canvas_w: float,
    canvas_h: float,
    margin: float,
    gutter: float,
    header_h: float,
    footer_h: float,
) -> List[Dict[str, float]]:
    """Compute deterministic (x, y, w, h) rectangles for panels without overlap."""
    n = max(1, len(panels))
    top_y = header_h + margin * 0.7
    usable_w = canvas_w - 2 * margin
    usable_h = canvas_h - top_y - footer_h - margin * 0.7

    rects: List[Dict[str, float]] = []

    if layout_name == "grid_2x2" and n == 4:
        col_w = (usable_w - gutter) / 2.0
        row_h = (usable_h - gutter) / 2.0
        coords = [
            (margin, top_y),
            (margin + col_w + gutter, top_y),
            (margin, top_y + row_h + gutter),
            (margin + col_w + gutter, top_y + row_h + gutter),
        ]
        for x, y in coords:
            rects.append({"x": x, "y": y, "w": col_w, "h": row_h})
        return rects

    if layout_name == "comparison_split" and n >= 3:
        # Left (Control/Problem), Center (Method/Proposed), Right (Results/Conclusion) or custom weights
        weights = [float(p.get("width_weight", 1.0)) for p in panels]
        total_w = sum(weights) or float(n)
        avail_w = usable_w - gutter * (n - 1)
        cur_x = margin
        for w_rel in weights:
            pw = avail_w * (w_rel / total_w)
            rects.append({"x": cur_x, "y": top_y, "w": pw, "h": usable_h})
            cur_x += pw + gutter
        return rects

    # Default: horizontal_4stage or mechanism_3col (weighted single-row columns)
    weights = [float(p.get("width_weight", 1.0)) for p in panels]
    total_w = sum(weights) or float(n)
    avail_w = usable_w - gutter * (n - 1)
    cur_x = margin
    for w_rel in weights:
        pw = avail_w * (w_rel / total_w)
        rects.append({"x": cur_x, "y": top_y, "w": pw, "h": usable_h})
        cur_x += pw + gutter
    return rects


# ---------------------------------------------------------------------------
# Native Editable SVG Data Charts
# ---------------------------------------------------------------------------

DASH_PATTERNS = ["", "6,3", "2,2", "8,3,2,3", "10,4"]


def _load_chart_data(chart: Dict[str, Any], base_dir: Path) -> Dict[str, Any]:
    """Optionally hydrate chart series from a CSV file if csv_source is provided."""
    csv_rel = chart.get("csv_source")
    if not csv_rel:
        return chart
    csv_path = Path(csv_rel)
    if not csv_path.is_absolute():
        csv_path = base_dir / csv_rel
    if not csv_path.is_file():
        return chart

    with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return chart

    x_col = chart.get("x_column") or list(rows[0].keys())[0]
    y_cols = chart.get("y_columns") or [k for k in rows[0].keys() if k != x_col]
    err_cols = chart.get("error_columns") or []

    hydrated = dict(chart)
    hydrated["categories"] = [str(r.get(x_col, "")) for r in rows]
    series_list = []
    for idx, ycol in enumerate(y_cols):
        vals = []
        errs = []
        ecol = err_cols[idx] if idx < len(err_cols) else None
        for r in rows:
            try:
                vals.append(float(r.get(ycol, 0) or 0))
            except Exception:
                vals.append(0.0)
            if ecol:
                try:
                    errs.append(float(r.get(ecol, 0) or 0))
                except Exception:
                    errs.append(0.0)
        s_obj: Dict[str, Any] = {"name": ycol, "values": vals}
        if errs:
            s_obj["errors"] = errs
        series_list.append(s_obj)
    hydrated["series"] = series_list
    return hydrated


def _fmt_tick(val: float, span: float) -> str:
    """Format axis tick labels adaptively so small-scale data never produces duplicate ticks."""
    if abs(val) < 1e-12:
        return "0"
    if span >= 40.0:
        return f"{val:.0f}"
    if span >= 4.0:
        s = f"{val:.1f}"
        return s[:-2] if s.endswith(".0") else s
    if span >= 0.4:
        return f"{val:.2f}".rstrip("0").rstrip(".")
    return f"{val:.3g}"


def render_chart_svg(
    chart: Dict[str, Any],
    chart_id: str,
    x: float,
    y: float,
    w: float,
    h: float,
    palette: Dict[str, Any],
    font_family: str,
    base_dir: Path,
    min_fs: float = 14.0,
) -> Tuple[str, str, List[Dict[str, str]]]:
    """
    Render a native editable SVG chart inside (x, y, w, h).
    Returns: (chart_geometry_svg, chart_annotations_svg, legend_entries)
    """
    chart = _load_chart_data(chart, base_dir)
    ctype = (chart.get("type") or "bar").lower()
    src_id = str(chart.get("source_id", ""))
    src_attr = f' data-source-id="{escape(src_id)}"' if src_id else ""
    series_colors = palette["series"]
    axis_color = palette["text_secondary"]
    grid_color = "#E2E8F0"
    text_primary = palette["text_primary"]
    text_muted = palette["text_muted"]

    title = chart.get("title", "")
    y_label = chart.get("y_label", "")
    x_label = chart.get("x_label", "")
    unit = chart.get("unit", "")

    pad_left = 54.0 if ctype != "horizontal_bar" else 92.0
    pad_right = 18.0
    pad_top = 30.0 if title else 16.0
    pad_bottom = 44.0 if x_label else 30.0

    px = x + pad_left
    py = y + pad_top
    pw = max(60.0, w - pad_left - pad_right)
    ph = max(60.0, h - pad_top - pad_bottom)

    geom: List[str] = [
        f'<g id="{escape(chart_id)}" data-element-role="data-chart" data-chart-type="{escape(ctype)}"{src_attr}>',
        f'  <rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8" fill="#FFFFFF" stroke="{palette["panel_border"]}" stroke-width="1"/>',
    ]
    ann: List[str] = [
        f'<g id="{escape(chart_id)}-labels" data-element-role="chart-annotations"{src_attr}>'
    ]
    legend_entries: List[Dict[str, str]] = []

    if title:
        t_lines = wrap_text(title, w - 20, min_fs, max_lines=2)
        t_svg, _ = svg_text_block(
            f"{chart_id}-title", x + w / 2.0, y + 19.0, t_lines, min_fs,
            text_primary, font_family, font_weight="700", anchor="middle", source_id=src_id
        )
        ann.append("  " + t_svg)

    categories: List[str] = [str(c) for c in chart.get("categories", [])]
    series: List[Dict[str, Any]] = chart.get("series", [])
    if not series and chart.get("values"):
        series = [{"name": chart.get("series_name", "Value"), "values": chart["values"], "errors": chart.get("errors", [])}]

    if ctype in ("bar", "grouped_bar"):
        all_vals: List[float] = []
        for s in series:
            vals = [float(v) for v in s.get("values", [])]
            errs = [float(e) for e in s.get("errors", [0.0] * len(vals))]
            for v, e in zip(vals, errs):
                all_vals.append(v + e)
                all_vals.append(v)
        raw_max = float(chart.get("y_max") or (max(all_vals) * 1.18 if all_vals else 1.0))
        min_v = float(chart.get("y_min", 0.0))
        if raw_max <= min_v:
            raw_max = min_v + 1.0
        # Snap span to a clean multiple of 4 ticks for publication-grade axis labels
        span = raw_max - min_v
        mag = 10.0 ** math.floor(math.log10(span / 4.0)) if span > 0 else 1.0
        nice_step = math.ceil((span / 4.0) / mag) * mag
        max_v = min_v + nice_step * 4.0

        # Gridlines & Y ticks
        ticks = 4
        for t in range(ticks + 1):
            frac = t / float(ticks)
            val = min_v + frac * (max_v - min_v)
            ty = py + ph - frac * ph
            geom.append(f'  <line x1="{px:.1f}" y1="{ty:.1f}" x2="{px + pw:.1f}" y2="{ty:.1f}" stroke="{grid_color}" stroke-width="1"/>')
            val_str = _fmt_tick(val, max_v - min_v)
            ann.append(
                f'  <text x="{px - 6:.1f}" y="{ty + 4:.1f}" font-family="{escape(font_family)}" '
                f'font-size="{min_fs:.1f}" fill="{text_muted}" text-anchor="end">{escape(val_str)}</text>'
            )

        # Axes
        geom.append(f'  <line x1="{px:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{py + ph:.1f}" stroke="{axis_color}" stroke-width="1.5"/>')
        geom.append(f'  <line x1="{px:.1f}" y1="{py + ph:.1f}" x2="{px + pw:.1f}" y2="{py + ph:.1f}" stroke="{axis_color}" stroke-width="1.5"/>')

        n_cat = max(1, len(categories))
        n_ser = max(1, len(series))
        group_w = pw / n_cat
        bar_area = group_w * 0.72
        bar_w = max(8.0, (bar_area - (n_ser - 1) * 3.0) / n_ser)

        for s_idx, s in enumerate(series):
            color = s.get("color") or series_colors[s_idx % len(series_colors)]
            s_name = str(s.get("name", f"Series {s_idx + 1}"))
            legend_entries.append({"label": s_name, "color": color, "shape": "rect", "source_id": src_id})
            vals = [float(v) for v in s.get("values", [])]
            errs = [float(e) for e in s.get("errors", [])]
            sigs = s.get("significance", [])

            for c_idx in range(min(n_cat, len(vals))):
                v = vals[c_idx]
                frac = max(0.0, min(1.0, (v - min_v) / (max_v - min_v)))
                bh = frac * ph
                gx = px + c_idx * group_w + (group_w - bar_area) / 2.0
                bx = gx + s_idx * (bar_w + 3.0)
                by = py + ph - bh
                geom.append(
                    f'  <rect id="{escape(chart_id)}-s{s_idx}-c{c_idx}" x="{bx:.1f}" y="{by:.1f}" '
                    f'width="{bar_w:.1f}" height="{bh:.1f}" rx="2" fill="{escape(color)}" '
                    f'data-value="{v}" data-category="{escape(categories[c_idx])}"{src_attr}/>'
                )
                # Error bar
                if c_idx < len(errs) and errs[c_idx] > 0:
                    eh = (errs[c_idx] / (max_v - min_v)) * ph
                    cx = bx + bar_w / 2.0
                    top_e = max(py, by - eh)
                    bot_e = min(py + ph, by + eh)
                    geom.append(
                        f'  <line x1="{cx:.1f}" y1="{top_e:.1f}" x2="{cx:.1f}" y2="{bot_e:.1f}" stroke="{text_primary}" stroke-width="1.3"/>'
                        f'  <line x1="{cx - 4:.1f}" y1="{top_e:.1f}" x2="{cx + 4:.1f}" y2="{top_e:.1f}" stroke="{text_primary}" stroke-width="1.3"/>'
                    )
                    label_y = top_e - 4.0
                else:
                    label_y = by - 4.0

                # :g preserves the source number's reported precision (94.6, 0.05, 150)
                val_txt = f"{v:g}"
                if c_idx < len(sigs) and sigs[c_idx]:
                    val_txt = f"{val_txt} {sigs[c_idx]}"
                ann.append(
                    f'  <text x="{bx + bar_w / 2.0:.1f}" y="{max(py + 10, label_y):.1f}" '
                    f'font-family="{escape(font_family)}" font-size="{min_fs:.1f}" font-weight="600" '
                    f'fill="{text_primary}" text-anchor="middle"{src_attr}>{escape(val_txt)}</text>'
                )

        # X category labels
        for c_idx, cat in enumerate(categories):
            cx = px + (c_idx + 0.5) * group_w
            c_lines = wrap_text(cat, group_w - 4, min_fs, max_lines=2)
            c_svg, _ = svg_text_block(
                f"{chart_id}-xcat-{c_idx}", cx, py + ph + 16.0, c_lines, min_fs,
                axis_color, font_family, anchor="middle", line_height=1.15
            )
            ann.append("  " + c_svg)

    elif ctype == "horizontal_bar":
        vals = [float(v) for v in (series[0].get("values", []) if series else [])]
        errs = [float(e) for e in (series[0].get("errors", []) if series else [])]
        sigs = series[0].get("significance", []) if series else []
        upper_vals = [v + (errs[i] if i < len(errs) else 0.0) for i, v in enumerate(vals)]
        max_v = float(chart.get("x_max") or (max(upper_vals) * 1.2 if upper_vals else 1.0))
        if max_v <= 0:
            max_v = 1.0
        n_cat = max(1, len(categories))
        row_h = ph / n_cat
        bar_h = max(10.0, row_h * 0.58)
        geom.append(f'  <line x1="{px:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{py + ph:.1f}" stroke="{axis_color}" stroke-width="1.5"/>')
        geom.append(f'  <line x1="{px:.1f}" y1="{py + ph:.1f}" x2="{px + pw:.1f}" y2="{py + ph:.1f}" stroke="{axis_color}" stroke-width="1.5"/>')
        bar_max_w = max(40.0, pw - 96.0)
        for idx in range(min(n_cat, len(vals))):
            v = vals[idx]
            color = series_colors[idx % len(series_colors)]
            bw = max(2.0, (v / max_v) * bar_max_w)
            by = py + idx * row_h + (row_h - bar_h) / 2.0
            geom.append(
                f'  <rect id="{escape(chart_id)}-hbar-{idx}" x="{px:.1f}" y="{by:.1f}" '
                f'width="{bw:.1f}" height="{bar_h:.1f}" rx="3" fill="{escape(color)}" data-value="{v}"{src_attr}/>'
            )
            # Horizontal error bar (reported SEM/SD)
            label_anchor_x = px + bw
            if idx < len(errs) and errs[idx] > 0:
                eh = (errs[idx] / max_v) * bar_max_w
                left_e = max(px, px + bw - eh)
                right_e = min(px + bar_max_w, px + bw + eh)
                cy_e = by + bar_h / 2.0
                geom.append(
                    f'  <line x1="{left_e:.1f}" y1="{cy_e:.1f}" x2="{right_e:.1f}" y2="{cy_e:.1f}" stroke="{text_primary}" stroke-width="1.3"/>'
                    f'  <line x1="{left_e:.1f}" y1="{cy_e - 4:.1f}" x2="{left_e:.1f}" y2="{cy_e + 4:.1f}" stroke="{text_primary}" stroke-width="1.3"/>'
                    f'  <line x1="{right_e:.1f}" y1="{cy_e - 4:.1f}" x2="{right_e:.1f}" y2="{cy_e + 4:.1f}" stroke="{text_primary}" stroke-width="1.3"/>'
                )
                label_anchor_x = max(label_anchor_x, right_e)
            ann.append(
                f'  <text x="{px - 6:.1f}" y="{by + bar_h / 2.0 + 4:.1f}" font-family="{escape(font_family)}" '
                f'font-size="{min_fs:.1f}" fill="{text_primary}" text-anchor="end">{escape(categories[idx])}</text>'
            )
            val_txt = f"{v:g}{escape(unit)}"
            if idx < len(sigs) and sigs[idx]:
                val_txt += f" {escape(str(sigs[idx]))}"
            ann.append(
                f'  <text x="{label_anchor_x + 7:.1f}" y="{by + bar_h / 2.0 + 4:.1f}" font-family="{escape(font_family)}" '
                f'font-size="{min_fs:.1f}" font-weight="600" fill="{text_primary}" text-anchor="start">{val_txt}</text>'
            )
            legend_entries.append({"label": categories[idx], "color": color, "shape": "rect", "source_id": src_id})

    elif ctype == "line":
        all_vals = [float(v) for s in series for v in s.get("values", [])]
        max_v = float(chart.get("y_max") or (max(all_vals) * 1.15 if all_vals else 1.0))
        min_v = float(chart.get("y_min", 0.0))
        if max_v <= min_v:
            max_v = min_v + 1.0

        for t in range(5):
            frac = t / 4.0
            val = min_v + frac * (max_v - min_v)
            ty = py + ph - frac * ph
            geom.append(f'  <line x1="{px:.1f}" y1="{ty:.1f}" x2="{px + pw:.1f}" y2="{ty:.1f}" stroke="{grid_color}" stroke-width="1"/>')
            ann.append(
                f'  <text x="{px - 6:.1f}" y="{ty + 4:.1f}" font-family="{escape(font_family)}" '
                f'font-size="{min_fs:.1f}" fill="{text_muted}" text-anchor="end">{escape(_fmt_tick(val, max_v - min_v))}</text>'
            )
        geom.append(f'  <line x1="{px:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{py + ph:.1f}" stroke="{axis_color}" stroke-width="1.5"/>')
        geom.append(f'  <line x1="{px:.1f}" y1="{py + ph:.1f}" x2="{px + pw:.1f}" y2="{py + ph:.1f}" stroke="{axis_color}" stroke-width="1.5"/>')

        n_pts = max(2, len(categories))
        step_x = pw / (n_pts - 1)
        for s_idx, s in enumerate(series):
            color = s.get("color") or series_colors[s_idx % len(series_colors)]
            dash = DASH_PATTERNS[s_idx % len(DASH_PATTERNS)]
            dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
            s_name = str(s.get("name", f"Series {s_idx + 1}"))
            legend_entries.append({"label": s_name, "color": color, "shape": "line", "dash": dash, "source_id": src_id})
            pts: List[str] = []
            vals = [float(v) for v in s.get("values", [])]
            for i, v in enumerate(vals):
                cx = px + i * step_x
                cy = py + ph - ((v - min_v) / (max_v - min_v)) * ph
                pts.append(f"{cx:.1f},{cy:.1f}")
            if pts:
                geom.append(
                    f'  <polyline points="{" ".join(pts)}" fill="none" stroke="{escape(color)}" '
                    f'stroke-width="2.4"{dash_attr}{src_attr}/>'
                )
            errs = [float(e) for e in s.get("errors", [])]
            sigs = s.get("significance", [])
            for i, v in enumerate(vals):
                cx = px + i * step_x
                cy = py + ph - ((v - min_v) / (max_v - min_v)) * ph
                if s_idx % 2 == 0:
                    geom.append(f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.0" fill="{escape(color)}" stroke="#FFFFFF" stroke-width="1.2"/>')
                else:
                    geom.append(f'  <rect x="{cx - 3.6:.1f}" y="{cy - 3.6:.1f}" width="7.2" height="7.2" fill="{escape(color)}" stroke="#FFFFFF" stroke-width="1.2"/>')
                # Reported error bars (SEM/SD) and significance markers
                if i < len(errs) and errs[i] > 0:
                    eh = (errs[i] / (max_v - min_v)) * ph
                    top_e = max(py, cy - eh)
                    bot_e = min(py + ph, cy + eh)
                    geom.append(
                        f'  <line x1="{cx:.1f}" y1="{top_e:.1f}" x2="{cx:.1f}" y2="{bot_e:.1f}" stroke="{text_primary}" stroke-width="1.3"/>'
                        f'  <line x1="{cx - 4:.1f}" y1="{top_e:.1f}" x2="{cx + 4:.1f}" y2="{top_e:.1f}" stroke="{text_primary}" stroke-width="1.3"/>'
                    )
                    label_y = top_e - 4.0
                else:
                    label_y = cy - 6.0
                if i < len(sigs) and sigs[i]:
                    ann.append(
                        f'  <text x="{cx:.1f}" y="{max(py + 10, label_y):.1f}" font-family="{escape(font_family)}" '
                        f'font-size="{min_fs:.1f}" font-weight="600" fill="{text_primary}" text-anchor="middle">{escape(str(sigs[i]))}</text>'
                    )

        for i, cat in enumerate(categories):
            cx = px + i * step_x
            ann.append(
                f'  <text x="{cx:.1f}" y="{py + ph + 15:.1f}" font-family="{escape(font_family)}" '
                f'font-size="{min_fs:.1f}" fill="{axis_color}" text-anchor="middle">{escape(cat)}</text>'
            )

    elif ctype == "scatter":
        # Scatter plot: categorical x positions by default, optional numeric x_values per series.
        all_vals: List[float] = []
        all_xs: List[float] = []
        for s in series:
            vals = [float(v) for v in s.get("values", [])]
            xs = s.get("x_values")
            errs = s.get("errors", [])
            for i, v in enumerate(vals):
                all_vals.append(v)
                if i < len(errs):
                    e = float(errs[i])
                    if e > 0:
                        all_vals.append(v + e)
                        all_vals.append(v - e)
                if xs and i < len(xs):
                    all_xs.append(float(xs[i]))
        use_numeric_x = bool(all_xs)
        if use_numeric_x:
            x_min = float(chart.get("x_min", min(all_xs)))
            x_max = float(chart.get("x_max", max(all_xs)))
            if x_max <= x_min:
                x_max = x_min + 1.0
        max_v = float(chart.get("y_max") or (max(all_vals) * 1.15 if all_vals else 1.0))
        min_v = float(chart.get("y_min", 0.0))
        if max_v <= min_v:
            max_v = min_v + 1.0

        for t in range(5):
            frac = t / 4.0
            val = min_v + frac * (max_v - min_v)
            ty = py + ph - frac * ph
            geom.append(f'  <line x1="{px:.1f}" y1="{ty:.1f}" x2="{px + pw:.1f}" y2="{ty:.1f}" stroke="{grid_color}" stroke-width="1"/>')
            ann.append(
                f'  <text x="{px - 6:.1f}" y="{ty + 4:.1f}" font-family="{escape(font_family)}" '
                f'font-size="{min_fs:.1f}" fill="{text_muted}" text-anchor="end">{escape(_fmt_tick(val, max_v - min_v))}</text>'
            )
        geom.append(f'  <line x1="{px:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{py + ph:.1f}" stroke="{axis_color}" stroke-width="1.5"/>')
        geom.append(f'  <line x1="{px:.1f}" y1="{py + ph:.1f}" x2="{px + pw:.1f}" y2="{py + ph:.1f}" stroke="{axis_color}" stroke-width="1.5"/>')

        marker_shapes = ["circle", "square", "diamond", "triangle"]
        n_cat = max(1, len(categories))
        for s_idx, s in enumerate(series):
            color = s.get("color") or series_colors[s_idx % len(series_colors)]
            s_name = str(s.get("name", f"Series {s_idx + 1}"))
            shape = marker_shapes[s_idx % len(marker_shapes)]
            legend_entries.append({"label": s_name, "color": color, "shape": "marker", "marker": shape, "source_id": src_id})
            vals = [float(v) for v in s.get("values", [])]
            errs = [float(e) for e in s.get("errors", [])]
            sigs = s.get("significance", [])
            xs = s.get("x_values")
            for i, v in enumerate(vals):
                if use_numeric_x and xs and i < len(xs):
                    cx = px + ((float(xs[i]) - x_min) / (x_max - x_min)) * pw
                else:
                    cx = px + (i / max(1, n_cat - 1)) * pw
                cy = py + ph - ((v - min_v) / (max_v - min_v)) * ph
                if shape == "square":
                    geom.append(f'  <rect x="{cx - 3.8:.1f}" y="{cy - 3.8:.1f}" width="7.6" height="7.6" fill="{escape(color)}" stroke="#FFFFFF" stroke-width="1.2"/>')
                elif shape == "diamond":
                    geom.append(f'  <polygon points="{cx:.1f},{cy - 4.5:.1f} {cx + 4.5:.1f},{cy:.1f} {cx:.1f},{cy + 4.5:.1f} {cx - 4.5:.1f},{cy:.1f}" fill="{escape(color)}" stroke="#FFFFFF" stroke-width="1.2"/>')
                elif shape == "triangle":
                    geom.append(f'  <polygon points="{cx:.1f},{cy - 4.8:.1f} {cx + 4.8:.1f},{cy + 3.6:.1f} {cx - 4.8:.1f},{cy + 3.6:.1f}" fill="{escape(color)}" stroke="#FFFFFF" stroke-width="1.2"/>')
                else:
                    geom.append(f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.2" fill="{escape(color)}" stroke="#FFFFFF" stroke-width="1.2"/>')
                if i < len(errs) and errs[i] > 0:
                    eh = (errs[i] / (max_v - min_v)) * ph
                    top_e = max(py, cy - eh)
                    bot_e = min(py + ph, cy + eh)
                    geom.append(
                        f'  <line x1="{cx:.1f}" y1="{top_e:.1f}" x2="{cx:.1f}" y2="{bot_e:.1f}" stroke="{text_primary}" stroke-width="1.3"/>'
                        f'  <line x1="{cx - 4:.1f}" y1="{top_e:.1f}" x2="{cx + 4:.1f}" y2="{top_e:.1f}" stroke="{text_primary}" stroke-width="1.3"/>'
                    )
                    label_y = top_e - 4.0
                else:
                    label_y = cy - 6.0
                if i < len(sigs) and sigs[i]:
                    ann.append(
                        f'  <text x="{cx:.1f}" y="{max(py + 10, label_y):.1f}" font-family="{escape(font_family)}" '
                        f'font-size="{min_fs:.1f}" font-weight="600" fill="{text_primary}" text-anchor="middle">{escape(str(sigs[i]))}</text>'
                    )

        if use_numeric_x:
            for t in range(5):
                frac = t / 4.0
                xv = x_min + frac * (x_max - x_min)
                cx = px + frac * pw
                ann.append(
                    f'  <text x="{cx:.1f}" y="{py + ph + 15:.1f}" font-family="{escape(font_family)}" '
                    f'font-size="{min_fs:.1f}" fill="{axis_color}" text-anchor="middle">{escape(_fmt_tick(xv, x_max - x_min))}</text>'
                )
        else:
            for i, cat in enumerate(categories):
                cx = px + (i / max(1, n_cat - 1)) * pw
                ann.append(
                    f'  <text x="{cx:.1f}" y="{py + ph + 15:.1f}" font-family="{escape(font_family)}" '
                    f'font-size="{min_fs:.1f}" fill="{axis_color}" text-anchor="middle">{escape(cat)}</text>'
                )

    elif ctype == "heatmap":
        matrix: List[List[float]] = chart.get("matrix", [[0.0]])
        row_labels: List[str] = chart.get("row_labels", [f"R{i+1}" for i in range(len(matrix))])
        col_labels: List[str] = chart.get("col_labels", [f"C{j+1}" for j in range(len(matrix[0]))])
        flat = [float(v) for row in matrix for v in row]
        vmin = float(chart.get("vmin", min(flat) if flat else 0.0))
        vmax = float(chart.get("vmax", max(flat) if flat else 1.0))
        if vmax <= vmin:
            vmax = vmin + 1.0
        ramp = palette["sequential"]
        nr, nc = len(matrix), max(1, len(matrix[0]))
        cw, ch_cell = pw / nc, ph / nr
        for r_i, row in enumerate(matrix):
            for c_i, val in enumerate(row):
                frac = max(0.0, min(1.0, (float(val) - vmin) / (vmax - vmin)))
                ramp_idx = min(len(ramp) - 1, int(frac * len(ramp)))
                cell_col = ramp[ramp_idx]
                rx = px + c_i * cw
                ry = py + r_i * ch_cell
                geom.append(
                    f'  <rect x="{rx:.1f}" y="{ry:.1f}" width="{cw - 1.5:.1f}" height="{ch_cell - 1.5:.1f}" '
                    f'rx="2" fill="{escape(cell_col)}" data-value="{val}"{src_attr}/>'
                )
                txt_col = "#FFFFFF" if frac > 0.55 else text_primary
                ann.append(
                    f'  <text x="{rx + cw / 2.0:.1f}" y="{ry + ch_cell / 2.0 + 4:.1f}" '
                    f'font-family="{escape(font_family)}" font-size="{min_fs:.1f}" font-weight="600" '
                    f'fill="{txt_col}" text-anchor="middle">{float(val):g}</text>'
                )
            row_lab = row_labels[r_i] if r_i < len(row_labels) else f"R{r_i + 1}"
            ann.append(
                f'  <text x="{px - 6:.1f}" y="{py + r_i * ch_cell + ch_cell / 2.0 + 4:.1f}" '
                f'font-family="{escape(font_family)}" font-size="{min_fs:.1f}" fill="{axis_color}" text-anchor="end">{escape(row_lab)}</text>'
            )
        for c_i, clab in enumerate(col_labels):
            ann.append(
                f'  <text x="{px + (c_i + 0.5) * cw:.1f}" y="{py + ph + 16:.1f}" '
                f'font-family="{escape(font_family)}" font-size="{min_fs:.1f}" fill="{axis_color}" text-anchor="middle">{escape(clab)}</text>'
            )

    # Axis titles
    if y_label:
        yl = f"{y_label} ({unit})" if unit and unit not in y_label else y_label
        cy = py + ph / 2.0
        ann.append(
            f'  <text x="{x + 15:.1f}" y="{cy:.1f}" font-family="{escape(font_family)}" '
            f'font-size="{min_fs:.1f}" font-weight="600" fill="{axis_color}" text-anchor="middle" '
            f'transform="rotate(-90 {x + 15:.1f} {cy:.1f})">{escape(yl)}</text>'
        )
    if x_label:
        ann.append(
            f'  <text x="{px + pw / 2.0:.1f}" y="{y + h - 6:.1f}" font-family="{escape(font_family)}" '
            f'font-size="{min_fs:.1f}" font-weight="600" fill="{axis_color}" text-anchor="middle">{escape(x_label)}</text>'
        )

    geom.append("</g>")
    ann.append("</g>")
    return "\n".join(geom), "\n".join(ann), legend_entries


# ---------------------------------------------------------------------------
# Spatial & Mechanistic Schematic Diagram Engine (Compartments + Nodes + Edges)
# ---------------------------------------------------------------------------

def render_schematic_svg(
    schematic: Dict[str, Any],
    sch_id: str,
    x: float,
    y: float,
    w: float,
    h: float,
    palette: Dict[str, Any],
    font_family: str,
    min_fs: float = 14.0,
    default_src: str = "",
) -> Tuple[str, str, str, List[Dict[str, Any]]]:
    """
    Render a true spatial/mechanistic scientific diagram (compartments, membrane/interface boundaries,
    positioned entity nodes, and labeled directional/inhibitory/transport arrows).
    Returns: (entities_svg, connectors_svg, annotations_svg, provenance_items)
    """
    src_id = str(schematic.get("source_id", default_src))
    src_attr = f' data-source-id="{escape(src_id)}"' if src_id else ""
    ent_parts: List[str] = [
        f'<g id="{escape(sch_id)}" data-element-role="spatial-schematic"{src_attr}>',
        f'  <rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8" fill="#FFFFFF" stroke="{palette["panel_border"]}" stroke-width="1.2"/>',
    ]
    conn_parts: List[str] = [f'<g id="{escape(sch_id)}-edges" data-element-role="schematic-edges"{src_attr}>']
    ann_parts: List[str] = [f'<g id="{escape(sch_id)}-labels" data-element-role="schematic-annotations"{src_attr}>']
    prov_items: List[Dict[str, Any]] = []

    # 1. Spatial Compartments (e.g. Extracellular, Membrane, Cytoplasm, Nucleus, Electrolyte, Catalyst)
    for c_idx, comp in enumerate(schematic.get("compartments", [])):
        cid = comp.get("id") or f"{sch_id}-comp-{c_idx + 1}"
        cy = y + float(comp.get("y_frac", 0.0)) * h
        ch = float(comp.get("h_frac", 0.5)) * h
        tint = comp.get("tint") or ("#F0F9FF" if c_idx % 2 == 0 else "#F8FAFC")
        boundary = (comp.get("boundary") or "dashed").lower()
        ent_parts.append(
            f'  <rect id="{escape(cid)}" x="{x + 2:.1f}" y="{cy + 2:.1f}" width="{w - 4:.1f}" height="{max(12.0, ch - 4):.1f}" '
            f'rx="6" fill="{escape(tint)}" stroke="none"/>'
        )
        if c_idx > 0:
            if boundary == "bilayer":
                # Draw stylized lipid bilayer boundary line
                ent_parts.append(
                    f'  <line x1="{x + 4:.1f}" y1="{cy - 3:.1f}" x2="{x + w - 4:.1f}" y2="{cy - 3:.1f}" stroke="{palette["accent_method"]}" stroke-width="2.2"/>'
                    f'  <line x1="{x + 4:.1f}" y1="{cy + 3:.1f}" x2="{x + w - 4:.1f}" y2="{cy + 3:.1f}" stroke="{palette["accent_method"]}" stroke-width="2.2"/>'
                )
            elif boundary == "solid":
                ent_parts.append(
                    f'  <line x1="{x + 4:.1f}" y1="{cy:.1f}" x2="{x + w - 4:.1f}" y2="{cy:.1f}" stroke="{palette["panel_border"]}" stroke-width="1.8"/>'
                )
            else:
                ent_parts.append(
                    f'  <line x1="{x + 4:.1f}" y1="{cy:.1f}" x2="{x + w - 4:.1f}" y2="{cy:.1f}" stroke="{palette["panel_border"]}" stroke-width="1.5" stroke-dasharray="5,4"/>'
                )
        clab = str(comp.get("label", ""))
        if clab:
            ann_parts.append(
                f'  <text x="{x + 10:.1f}" y="{cy + min_fs + 3:.1f}" font-family="{escape(font_family)}" '
                f'font-size="{min_fs:.1f}" font-weight="600" fill="{palette["text_muted"]}" text-anchor="start">{escape(clab)}</text>'
            )

    # 2. Positioned Scientific Nodes
    node_centers: Dict[str, Tuple[float, float, float, float]] = {}
    for n_idx, node in enumerate(schematic.get("nodes", [])):
        nid = str(node.get("id") or f"{sch_id}-node-{n_idx + 1}")
        nsrc = str(node.get("source_id", src_id))
        nsrc_attr = f' data-source-id="{escape(nsrc)}"' if nsrc else ""
        nx = x + max(0.12, min(0.88, float(node.get("x_frac", 0.5)))) * w
        ny = y + max(0.16, min(0.86, float(node.get("y_frac", 0.5)))) * h
        label = format_scientific_text(str(node.get("label", nid)))
        shape = (node.get("shape") or "pill").lower()
        color = node.get("color") or palette["series"][n_idx % len(palette["series"])]
        icon_kind = node.get("icon", "")

        lbl_w = estimate_text_width(label, min_fs)
        icon_pad = 26.0 if icon_kind else 0.0
        nw = max(68.0, min(w * 0.48, lbl_w + 22.0 + icon_pad))
        nh = max(32.0, min_fs * 2.15)
        if shape == "circle":
            r = max(24.0, min(38.0, nw * 0.45))
            ent_parts.append(
                f'  <circle id="{escape(nid)}" cx="{nx:.1f}" cy="{ny:.1f}" r="{r:.1f}" '
                f'fill="{escape(color)}1E" stroke="{escape(color)}" stroke-width="2.2" data-element-role="schematic-node"{nsrc_attr}/>'
            )
            node_centers[nid] = (nx, ny, r, r)
            text_x = nx
        else:
            rx = nh / 2.0 if shape == "pill" else 7.0
            ent_parts.append(
                f'  <rect id="{escape(nid)}" x="{nx - nw / 2.0:.1f}" y="{ny - nh / 2.0:.1f}" '
                f'width="{nw:.1f}" height="{nh:.1f}" rx="{rx:.1f}" '
                f'fill="{escape(color)}1A" stroke="{escape(color)}" stroke-width="2.0" data-element-role="schematic-node"{nsrc_attr}/>'
            )
            if icon_kind:
                ent_parts.append(
                    "  " + render_icon(
                        icon_kind, f"{nid}-icon",
                        nx - nw / 2.0 + 6.0, ny - 11.0, size=22.0,
                        primary=color, secondary=palette["accent_problem"], accent=palette["accent_results"],
                        source_id=nsrc,
                    )
                )
            node_centers[nid] = (nx, ny, nw / 2.0, nh / 2.0)
            text_x = nx + (11.0 if icon_kind else 0.0)

        ann_parts.append(
            f'  <text id="{escape(nid)}-label" x="{text_x:.1f}" y="{ny + min_fs * 0.36:.1f}" '
            f'font-family="{escape(font_family)}" font-size="{min_fs:.1f}" font-weight="700" '
            f'fill="{palette["text_primary"]}" text-anchor="middle" data-element-role="node-label"{nsrc_attr}>{escape(label)}</text>'
        )
        prov_items.append({"element_id": nid, "role": "schematic-node", "name": label, "source_id": nsrc})

    # 3. Labeled Causal / Spatial Edges (supports straight and curved Bezier arrows)
    for e_idx, edge in enumerate(schematic.get("edges", [])):
        u = str(edge.get("from", ""))
        v = str(edge.get("to", ""))
        if u not in node_centers or v not in node_centers:
            continue
        x1, y1, rx1, ry1 = node_centers[u]
        x2, y2, rx2, ry2 = node_centers[v]
        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy) or 1.0
        ux, uy = dx / dist, dy / dist
        sx = x1 + ux * (rx1 + 3.0)
        sy = y1 + uy * (ry1 + 3.0)
        ex = x2 - ux * (rx2 + 5.0)
        ey = y2 - uy * (ry2 + 5.0)

        rel = (edge.get("relation") or "activation").lower()
        curve = float(edge.get("curve", 0.0) or 0.0)
        esrc = str(edge.get("source_id", src_id))
        esrc_attr = f' data-source-id="{escape(esrc)}"' if esrc else ""
        stroke_col = palette["accent_problem"] if rel == "inhibition" else palette["accent_method"]
        marker_end = "url(#arrow-inhibit)" if rel == "inhibition" else "url(#arrow-flow)"
        marker_start = ' marker-start="url(#arrow-flow)"' if rel == "bidirectional" else ""
        dash = ' stroke-dasharray="5,3"' if rel in ("transport", "hypothesis") else ""

        if abs(curve) > 1e-3:
            # Quadratic Bezier curve offset perpendicular to (dx, dy)
            px_perp, py_perp = -uy, ux
            ctrl_x = (sx + ex) / 2.0 + px_perp * dist * curve
            ctrl_y = (sy + ey) / 2.0 + py_perp * dist * curve
            conn_parts.append(
                f'  <path id="{escape(sch_id)}-edge-{e_idx + 1}" d="M {sx:.1f},{sy:.1f} Q {ctrl_x:.1f},{ctrl_y:.1f} {ex:.1f},{ey:.1f}" '
                f'fill="none" stroke="{escape(stroke_col)}" stroke-width="2.2"{dash}{marker_start} marker-end="{marker_end}" '
                f'data-relation="{escape(rel)}"{esrc_attr}/>'
            )
            mx = 0.25 * sx + 0.5 * ctrl_x + 0.25 * ex
            my = 0.25 * sy + 0.5 * ctrl_y + 0.25 * ey - 6.0
        else:
            conn_parts.append(
                f'  <line id="{escape(sch_id)}-edge-{e_idx + 1}" x1="{sx:.1f}" y1="{sy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" '
                f'stroke="{escape(stroke_col)}" stroke-width="2.2"{dash}{marker_start} marker-end="{marker_end}" '
                f'data-relation="{escape(rel)}"{esrc_attr}/>'
            )
            mx, my = (sx + ex) / 2.0, (sy + ey) / 2.0 - 6.0

        elab = format_scientific_text(str(edge.get("label", "")))
        if elab:
            ann_parts.append(
                f'  <text x="{mx:.1f}" y="{my:.1f}" font-family="{escape(font_family)}" '
                f'font-size="{min_fs:.1f}" font-weight="600" fill="{escape(stroke_col)}" '
                f'text-anchor="middle"{esrc_attr}>{escape(elab)}</text>'
            )

    ent_parts.append("</g>")
    conn_parts.append("</g>")
    ann_parts.append("</g>")
    return "\n".join(ent_parts), "\n".join(conn_parts), "\n".join(ann_parts), prov_items


# ---------------------------------------------------------------------------
# Main SVG Compiler
# ---------------------------------------------------------------------------

def compile_ga_svg(spec: Dict[str, Any], spec_dir: Path) -> Tuple[str, Dict[str, Any]]:
    preset_name = spec.get("preset", "general_academic_widescreen")
    palette_name = spec.get("palette", "okabe_ito_academic")
    layout_name = spec.get("layout", "horizontal_4stage")

    preset = get_preset(preset_name)
    palette = get_palette(palette_name)

    canvas_w = float(spec.get("width_px") or preset["width_px"])
    canvas_h = float(spec.get("height_px") or preset["height_px"])
    margin = float(preset.get("margin_px", 28))
    gutter = float(preset.get("gutter_px", 22))
    font_family = spec.get("font_family") or preset["font_family"]

    header_h = 74.0 if spec.get("subtitle") else 56.0
    footer_h = 56.0
    min_fs = max(12.0, float(preset.get("min_font_pt", 14.0)))

    panels = spec.get("panels", [])
    panel_rects = compute_panel_rects(
        layout_name, panels, canvas_w, canvas_h, margin, gutter, header_h, footer_h
    )

    role_accents = {
        "problem": palette["accent_problem"],
        "method": palette["accent_method"],
        "results": palette["accent_results"],
        "conclusion": palette["accent_conclusion"],
    }

    layer_bg: List[str] = []
    layer_panels: List[str] = []
    layer_entities: List[str] = []
    layer_charts: List[str] = []
    layer_connectors: List[str] = []
    layer_annotations: List[str] = []
    layer_legends: List[str] = []

    provenance_elements: List[Dict[str, Any]] = []
    auto_legend_entries: List[Dict[str, str]] = list(spec.get("legend", []))

    # --- 01 Background & Header Banner ---
    layer_bg.append(
        f'  <rect id="canvas-bg" x="0" y="0" width="{canvas_w:.0f}" height="{canvas_h:.0f}" fill="{palette["canvas_bg"]}"/>'
    )
    layer_bg.append(
        f'  <rect id="header-banner" x="0" y="0" width="{canvas_w:.0f}" height="{header_h:.1f}" fill="{palette["header_bg"]}"/>'
    )
    layer_bg.append(
        f'  <rect id="footer-strip" x="0" y="{canvas_h - footer_h:.1f}" width="{canvas_w:.0f}" height="{footer_h:.1f}" '
        f'fill="{palette["panel_bg"]}" stroke="{palette["panel_border"]}" stroke-width="1"/>'
    )

    # Header Title & Subtitle
    title = spec.get("title", "Scientific Graphical Abstract")
    subtitle = spec.get("subtitle", "")
    title_pt = float(preset.get("recommended_title_pt", 22))
    title_lines = wrap_text(title, canvas_w - 2 * margin - 140, title_pt, max_lines=1)
    t_svg, t_bot = svg_text_block(
        "ga-main-title", margin, 36.0, title_lines, title_pt,
        palette["header_text"], font_family, font_weight="700", role="title",
        source_id=str(spec.get("title_source_id", ""))
    )
    layer_annotations.append("  " + t_svg)
    if subtitle:
        sub_lines = wrap_text(subtitle, canvas_w - 2 * margin - 140, min_fs, max_lines=1)
        s_svg, _ = svg_text_block(
            "ga-subtitle", margin, 58.0, sub_lines, min_fs,
            "#CBD5E1", font_family, font_weight="400", role="subtitle"
        )
        layer_annotations.append("  " + s_svg)

    # Optional Study Tag / Domain Badge on top-right
    if spec.get("study_badge"):
        badge_txt = str(spec["study_badge"])
        bw = min(260.0, estimate_text_width(badge_txt, min_fs) + 24.0)
        bx = canvas_w - margin - bw
        layer_bg.append(
            f'  <rect id="study-badge-bg" x="{bx:.1f}" y="{(header_h - 28) / 2.0:.1f}" '
            f'width="{bw:.1f}" height="28" rx="14" fill="#FFFFFF20" stroke="#FFFFFF55" stroke-width="1"/>'
        )
        layer_annotations.append(
            f'  <text id="study-badge-text" x="{bx + bw / 2.0:.1f}" y="{header_h / 2.0 + 4.5:.1f}" '
            f'font-family="{escape(font_family)}" font-size="{min_fs:.1f}" font-weight="600" '
            f'fill="#FFFFFF" text-anchor="middle">{escape(badge_txt)}</text>'
        )

    # --- 02 Panels, 03 Entities, 04 Charts, 06 Annotations ---
    panel_title_pt = float(preset.get("recommended_panel_title_pt", 16))
    body_pt = float(preset.get("recommended_body_pt", 13))

    for idx, (panel, rect) in enumerate(zip(panels, panel_rects)):
        pid = panel.get("id") or f"panel-{idx + 1}"
        role = (panel.get("role") or "method").lower()
        accent = panel.get("accent_color") or role_accents.get(role, palette["accent_method"])
        px, py, pw, ph = rect["x"], rect["y"], rect["w"], rect["h"]
        step_label = panel.get("step_label") or f"{idx + 1}"
        p_title = panel.get("title") or f"Panel {idx + 1}"
        p_src = str(panel.get("source_id", ""))

        provenance_elements.append({
            "element_id": pid,
            "role": role,
            "title": p_title,
            "source_id": p_src,
            "bounds": rect,
        })

        # Panel card
        layer_panels.append(
            f'  <g id="{escape(pid)}" data-element-role="panel" data-narrative-role="{escape(role)}"'
            f'{f" data-source-id=\"{escape(p_src)}\"" if p_src else ""}>\n'
            f'    <rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" rx="12" '
            f'fill="{palette["panel_bg"]}" stroke="{palette["panel_border"]}" stroke-width="1.5"/>\n'
            f'    <path d="M{px + 12:.1f},{py:.1f} L{px + pw - 12:.1f},{py:.1f} '
            f'Q{px + pw:.1f},{py:.1f} {px + pw:.1f},{py + 12:.1f} L{px + pw:.1f},{py + 42:.1f} '
            f'L{px:.1f},{py + 42:.1f} L{px:.1f},{py + 12:.1f} Q{px:.1f},{py:.1f} {px + 12:.1f},{py:.1f} Z" '
            f'fill="{escape(accent)}18" stroke="none"/>\n'
            f'    <rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="5" rx="2.5" fill="{escape(accent)}"/>\n'
            f'    <circle cx="{px + 24:.1f}" cy="{py + 23:.1f}" r="12" fill="{escape(accent)}"/>\n'
            f'  </g>'
        )

        # Panel step number & title
        layer_annotations.append(
            f'  <text id="{escape(pid)}-step" x="{px + 24:.1f}" y="{py + 28.0:.1f}" '
            f'font-family="{escape(font_family)}" font-size="{min_fs:.1f}" font-weight="700" '
            f'fill="#FFFFFF" text-anchor="middle">{escape(str(step_label))}</text>'
        )
        pt_lines = wrap_text(p_title, pw - 56, panel_title_pt, max_lines=1)
        pt_svg, _ = svg_text_block(
            f"{pid}-title", px + 44.0, py + 28.0, pt_lines, panel_title_pt,
            palette["text_primary"], font_family, font_weight="700", role="panel-title", source_id=p_src
        )
        layer_annotations.append("  " + pt_svg)

        cursor_y = py + 56.0
        inner_x = px + 16.0
        inner_w = pw - 32.0
        bottom_limit = py + ph - 14.0

        # Panel summary / key statement
        if panel.get("summary"):
            sum_lines = wrap_text(panel["summary"], inner_w, body_pt, max_lines=3)
            s_svg, cursor_y = svg_text_block(
                f"{pid}-summary", inner_x, cursor_y + 10.0, sum_lines, body_pt,
                palette["text_secondary"], font_family, role="panel-summary", source_id=p_src
            )
            layer_annotations.append("  " + s_svg)
            cursor_y += 12.0

        # Entities (cards with pure-vector scientific icons + causal flow inside panel)
        entities = panel.get("entities", [])
        if entities:
            has_chart = bool(panel.get("chart"))
            has_highlights = bool(panel.get("highlights"))
            ent_area_h = (bottom_limit - cursor_y) * (0.42 if has_chart else (0.68 if has_highlights else 0.92))
            ent_area_h = max(84.0, min(ent_area_h, bottom_limit - cursor_y - 10))
            n_ent = len(entities)
            # Stack vertically if narrow or <=3 items with descriptions, else 2-col
            if n_ent <= 3 or inner_w < 340:
                card_gap = 16.0
                max_card_h = 136.0 if n_ent <= 2 else 118.0
                card_h = max(62.0, min(max_card_h, (ent_area_h - card_gap * (n_ent - 1)) / n_ent))
                total_stack_h = n_ent * card_h + (n_ent - 1) * card_gap
                stack_start_y = cursor_y + max(0.0, (ent_area_h - total_stack_h) * 0.35)
                for e_idx, ent in enumerate(entities):
                    eid = ent.get("id") or f"{pid}-ent-{e_idx + 1}"
                    esrc = str(ent.get("source_id", p_src))
                    cy = stack_start_y + e_idx * (card_h + card_gap)
                    layer_entities.append(
                        f'  <rect id="{escape(eid)}-card" x="{inner_x:.1f}" y="{cy:.1f}" '
                        f'width="{inner_w:.1f}" height="{card_h:.1f}" rx="9" fill="#FFFFFF" '
                        f'stroke="{palette["panel_border"]}" stroke-width="1.2" '
                        f'data-element-role="entity-card" data-source-id="{escape(esrc)}"/>'
                    )
                    icon_sz = min(54.0, card_h - 18.0)
                    icon_y = cy + (card_h - icon_sz) / 2.0
                    layer_entities.append(
                        "  " + render_icon(
                            ent.get("icon", "molecule"),
                            f"{eid}-icon",
                            inner_x + 12.0,
                            icon_y,
                            size=icon_sz,
                            primary=ent.get("color") or accent,
                            secondary=palette["accent_problem"],
                            accent=palette["accent_results"],
                            source_id=esrc,
                        )
                    )
                    tx = inner_x + icon_sz + 24.0
                    tw = inner_w - icon_sz - 34.0
                    name_lines = wrap_text(ent.get("name", "Entity"), tw, max(14.0, min_fs), max_lines=1)
                    detail_txt = ent.get("detail", "")
                    if ent.get("scale"):
                        detail_txt = f"{detail_txt} [{ent['scale']}]".strip()
                    d_lines = wrap_text(detail_txt, tw, min_fs, max_lines=3) if detail_txt else []
                    block_h = (min_fs + 4.0) + (len(d_lines) * (min_fs * 1.28) + 4.0 if d_lines else 0.0)
                    text_start_y = cy + max(20.0, (card_h - block_h) / 2.0 + min_fs * 0.9)
                    n_svg, n_bot = svg_text_block(
                        f"{eid}-name", tx, text_start_y, name_lines, max(14.0, min_fs),
                        palette["text_primary"], font_family, font_weight="700",
                        role="entity-name", source_id=esrc
                    )
                    layer_annotations.append("  " + n_svg)
                    if d_lines:
                        d_svg, _ = svg_text_block(
                            f"{eid}-detail", tx, n_bot + min_fs * 0.85, d_lines, min_fs,
                            palette["text_secondary"], font_family,
                            role="entity-detail", source_id=esrc
                        )
                        layer_annotations.append("  " + d_svg)

                    # Intra-panel downward connector arrow between consecutive entities if flow=true
                    if e_idx < n_ent - 1 and panel.get("entity_flow", True):
                        rel_type = (ent.get("relation_to_next") or "flow").lower()
                        ax = inner_x + inner_w / 2.0
                        ay1 = cy + card_h + 1.0
                        ay2 = cy + card_h + card_gap - 2.0
                        marker = "url(#arrow-inhibit)" if rel_type == "inhibition" else "url(#arrow-flow)"
                        dash = ' stroke-dasharray="4,2"' if rel_type == "hypothesis" else ""
                        layer_connectors.append(
                            f'  <line id="{escape(eid)}-conn" x1="{ax:.1f}" y1="{ay1:.1f}" '
                            f'x2="{ax:.1f}" y2="{ay2:.1f}" stroke="{escape(accent)}" '
                            f'stroke-width="2.0"{dash} marker-end="{marker}" '
                            f'data-relation="{escape(rel_type)}" data-source-id="{escape(esrc)}"/>'
                        )

                    provenance_elements.append({
                        "element_id": eid,
                        "role": "entity",
                        "name": ent.get("name", ""),
                        "source_id": esrc,
                    })
                cursor_y = stack_start_y + total_stack_h + 12.0
            else:
                # 2-column compact entity grid
                cols = 2
                rows = math.ceil(n_ent / cols)
                cg = 8.0
                cw = (inner_w - cg) / 2.0
                ch = max(48.0, (ent_area_h - cg * (rows - 1)) / rows)
                for e_idx, ent in enumerate(entities):
                    eid = ent.get("id") or f"{pid}-ent-{e_idx + 1}"
                    esrc = str(ent.get("source_id", p_src))
                    r_i, c_i = divmod(e_idx, cols)
                    ex = inner_x + c_i * (cw + cg)
                    ey = cursor_y + r_i * (ch + cg)
                    layer_entities.append(
                        f'  <rect id="{escape(eid)}-card" x="{ex:.1f}" y="{ey:.1f}" '
                        f'width="{cw:.1f}" height="{ch:.1f}" rx="7" fill="#FFFFFF" '
                        f'stroke="{palette["panel_border"]}" stroke-width="1.2" '
                        f'data-source-id="{escape(esrc)}"/>'
                    )
                    icon_sz = min(34.0, ch - 10.0)
                    layer_entities.append(
                        "  " + render_icon(
                            ent.get("icon", "molecule"), f"{eid}-icon",
                            ex + 6.0, ey + (ch - icon_sz) / 2.0, size=icon_sz,
                            primary=ent.get("color") or accent, source_id=esrc
                        )
                    )
                    tx = ex + icon_sz + 12.0
                    tw = cw - icon_sz - 16.0
                    n_lines = wrap_text(ent.get("name", ""), tw, 11.5, max_lines=2)
                    n_svg, _ = svg_text_block(
                        f"{eid}-name", tx, ey + 18.0, n_lines, 11.5,
                        palette["text_primary"], font_family, font_weight="700", source_id=esrc
                    )
                    layer_annotations.append("  " + n_svg)
                    provenance_elements.append({
                        "element_id": eid, "role": "entity", "name": ent.get("name", ""), "source_id": esrc
                    })
                cursor_y += ent_area_h + 10.0

        # Optional Spatial / Mechanistic Schematic Diagram (Compartments + Nodes + Causal Arrows)
        if panel.get("schematic"):
            sch_rem_h = bottom_limit - cursor_y - (76.0 if panel.get("highlights") else (26.0 if panel.get("scale_bar") else 6.0))
            sch_h = max(140.0, sch_rem_h)
            s_ent, s_conn, s_ann, s_prov = render_schematic_svg(
                panel["schematic"], f"{pid}-schematic", inner_x, cursor_y, inner_w, sch_h,
                palette, font_family, min_fs=min_fs, default_src=p_src
            )
            layer_entities.append("  " + s_ent)
            layer_connectors.append("  " + s_conn)
            layer_annotations.append("  " + s_ann)
            provenance_elements.extend(s_prov)
            cursor_y += sch_h + 10.0

        # Optional Source-Preserving Embedded Image (e.g. microscopy / primary biological figure)
        if panel.get("source_image"):
            simg = panel["source_image"]
            img_rel = simg.get("path", "")
            img_path = Path(img_rel)
            if not img_path.is_absolute():
                img_path = spec_dir / img_rel
            img_src_id = str(simg.get("source_id", p_src))
            img_h = float(simg.get("height_px") or max(120.0, min(260.0, (bottom_limit - cursor_y) * 0.55)))
            if img_path.is_file():
                mime, _ = mimetypes.guess_type(str(img_path))
                mime = mime or "image/png"
                b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
                crop_meta = simg.get("crop")
                crop_attr = f' data-crop="{escape(json.dumps(crop_meta))}"' if crop_meta else ""
                layer_entities.append(
                    f'  <g id="{escape(pid)}-source-image" data-element-role="source-image" '
                    f'data-source-id="{escape(img_src_id)}"{crop_attr}>\n'
                    f'    <rect x="{inner_x:.1f}" y="{cursor_y:.1f}" width="{inner_w:.1f}" height="{img_h:.1f}" '
                    f'rx="8" fill="#FFFFFF" stroke="{palette["panel_border"]}" stroke-width="1.2"/>\n'
                    f'    <image x="{inner_x + 4:.1f}" y="{cursor_y + 4:.1f}" width="{inner_w - 8:.1f}" '
                    f'height="{img_h - 8:.1f}" preserveAspectRatio="xMidYMid meet" '
                    f'href="data:{mime};base64,{b64}"/>\n'
                    f'  </g>'
                )
                provenance_elements.append({
                    "element_id": f"{pid}-source-image",
                    "role": "source-image",
                    "file": str(img_rel),
                    "crop": crop_meta,
                    "source_id": img_src_id,
                })
                cursor_y += img_h + 10.0

        # Embedded Native Vector Chart
        if panel.get("chart"):
            rem_h = bottom_limit - cursor_y - (76.0 if panel.get("highlights") else 6.0)
            chart_h = max(140.0, rem_h)
            c_geom, c_ann, c_leg = render_chart_svg(
                panel["chart"], f"{pid}-chart", inner_x, cursor_y, inner_w, chart_h,
                palette, font_family, spec_dir, min_fs=min_fs
            )
            layer_charts.append("  " + c_geom)
            layer_annotations.append("  " + c_ann)
            # Add chart series to auto legend if not already present
            existing_labels = {item.get("label") for item in auto_legend_entries}
            for item in c_leg:
                if item["label"] not in existing_labels:
                    auto_legend_entries.append(item)
                    existing_labels.add(item["label"])
            provenance_elements.append({
                "element_id": f"{pid}-chart",
                "role": "chart",
                "title": panel["chart"].get("title", ""),
                "source_id": str(panel["chart"].get("source_id", p_src)),
            })
            cursor_y += chart_h + 10.0

        # Quantitative Highlights / Key Metric Callout Boxes
        highlights = panel.get("highlights", [])
        if highlights and cursor_y < bottom_limit - 36.0:
            avail_h = max(44.0, min(84.0, bottom_limit - cursor_y))
            n_hi = len(highlights)
            hg = 8.0
            hw = (inner_w - hg * (n_hi - 1)) / n_hi
            for h_idx, hi in enumerate(highlights):
                hid = f"{pid}-hi-{h_idx + 1}"
                hsrc = str(hi.get("source_id", p_src))
                hx = inner_x + h_idx * (hw + hg)
                layer_entities.append(
                    f'  <rect id="{escape(hid)}-box" x="{hx:.1f}" y="{cursor_y:.1f}" '
                    f'width="{hw:.1f}" height="{avail_h:.1f}" rx="8" fill="{escape(accent)}12" '
                    f'stroke="{escape(accent)}" stroke-width="1.2" data-source-id="{escape(hsrc)}"/>'
                )
                val_txt = str(hi.get("value", "[UNREPORTED]"))
                lab_txt = str(hi.get("label", ""))
                v_lines = wrap_text(val_txt, hw - 10, max(16.0, min_fs + 2.0), max_lines=1)
                v_svg, v_bot = svg_text_block(
                    f"{hid}-val", hx + hw / 2.0, cursor_y + 24.0, v_lines, max(16.0, min_fs + 2.0),
                    accent, font_family, font_weight="700", anchor="middle", source_id=hsrc
                )
                layer_annotations.append("  " + v_svg)
                l_lines = wrap_text(lab_txt, hw - 10, min_fs, max_lines=1)
                l_svg, _ = svg_text_block(
                    f"{hid}-lab", hx + hw / 2.0, v_bot + min_fs * 0.9, l_lines, min_fs,
                    palette["text_secondary"], font_family, anchor="middle", source_id=hsrc
                )
                layer_annotations.append("  " + l_svg)
                provenance_elements.append({
                    "element_id": hid,
                    "role": "metric-highlight",
                    "value": val_txt,
                    "label": lab_txt,
                    "source_id": hsrc,
                })
            cursor_y += avail_h + 8.0

        # Optional Scale Bar inside panel
        if panel.get("scale_bar"):
            sb = panel["scale_bar"]
            sb_len = float(sb.get("length_px", 56))
            sb_lab = str(sb.get("label", "10 μm"))
            sb_x = px + pw - sb_len - 18.0
            sb_y = py + ph - 16.0
            layer_legends.append(
                f'  <g id="{escape(pid)}-scalebar" data-element-role="scale-bar" data-source-id="{escape(p_src)}">\n'
                f'    <line x1="{sb_x:.1f}" y1="{sb_y:.1f}" x2="{sb_x + sb_len:.1f}" y2="{sb_y:.1f}" '
                f'stroke="{palette["text_primary"]}" stroke-width="3"/>\n'
                f'    <line x1="{sb_x:.1f}" y1="{sb_y - 4:.1f}" x2="{sb_x:.1f}" y2="{sb_y + 4:.1f}" stroke="{palette["text_primary"]}" stroke-width="1.5"/>\n'
                f'    <line x1="{sb_x + sb_len:.1f}" y1="{sb_y - 4:.1f}" x2="{sb_x + sb_len:.1f}" y2="{sb_y + 4:.1f}" stroke="{palette["text_primary"]}" stroke-width="1.5"/>\n'
                f'  </g>'
            )
            layer_annotations.append(
                f'  <text x="{sb_x + sb_len / 2.0:.1f}" y="{sb_y - 6:.1f}" font-family="{escape(font_family)}" '
                f'font-size="{min_fs:.1f}" font-weight="600" fill="{palette["text_primary"]}" text-anchor="middle">{escape(sb_lab)}</text>'
            )

    # --- 05 Inter-Panel Narrative Reading Connectors ---
    if layout_name == "grid_2x2" and len(panel_rects) == 4:
        pairs = [(0, 1), (1, 3), (0, 2), (2, 3)]
        for a_i, b_i in pairs:
            ra, rb = panel_rects[a_i], panel_rects[b_i]
            if abs(ra["y"] - rb["y"]) < 10:
                x1, y1 = ra["x"] + ra["w"] + 2, ra["y"] + ra["h"] / 2.0
                x2, y2 = rb["x"] - 3, rb["y"] + rb["h"] / 2.0
            else:
                x1, y1 = ra["x"] + ra["w"] / 2.0, ra["y"] + ra["h"] + 2
                x2, y2 = rb["x"] + rb["w"] / 2.0, rb["y"] - 3
            layer_connectors.append(
                f'  <line id="flow-{a_i+1}-to-{b_i+1}" x1="{x1:.1f}" y1="{y1:.1f}" '
                f'x2="{x2:.1f}" y2="{y2:.1f}" stroke="{palette["text_secondary"]}" '
                f'stroke-width="2.6" marker-end="url(#arrow-main)"/>'
            )
    else:
        for i in range(len(panel_rects) - 1):
            ra, rb = panel_rects[i], panel_rects[i + 1]
            x1 = ra["x"] + ra["w"] + 2.0
            x2 = rb["x"] - 3.0
            ym = ra["y"] + ra["h"] / 2.0
            layer_connectors.append(
                f'  <line id="flow-{i+1}-to-{i+2}" x1="{x1:.1f}" y1="{ym:.1f}" '
                f'x2="{x2:.1f}" y2="{ym:.1f}" stroke="{palette["text_secondary"]}" '
                f'stroke-width="2.8" marker-end="url(#arrow-main)"/>'
            )

    # --- 07 Footer: Synchronized Legend, Conditions & Provenance ---
    fy = canvas_h - footer_h
    lx = margin
    ly = fy + 22.0
    if auto_legend_entries:
        layer_annotations.append(
            f'  <text id="legend-heading" x="{lx:.1f}" y="{ly:.1f}" font-family="{escape(font_family)}" '
            f'font-size="{min_fs:.1f}" font-weight="700" fill="{palette["text_primary"]}">Legend:</text>'
        )
        lx += estimate_text_width("Legend:", min_fs) + 12.0
        for idx, item in enumerate(auto_legend_entries[:8]):
            col = item.get("color", palette["series"][idx % len(palette["series"])])
            lab = str(item.get("label", f"Item {idx + 1}"))
            shape = item.get("shape", "rect")
            if lx > canvas_w - margin - 120:
                break
            if shape == "line":
                dash = item.get("dash", "")
                dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
                layer_legends.append(
                    f'  <line x1="{lx:.1f}" y1="{ly - 4:.1f}" x2="{lx + 18:.1f}" y2="{ly - 4:.1f}" '
                    f'stroke="{escape(col)}" stroke-width="2.8"{dash_attr}/>'
                )
            elif shape == "marker":
                marker = item.get("marker", "circle")
                if marker == "square":
                    layer_legends.append(
                        f'  <rect x="{lx + 2:.1f}" y="{ly - 9:.1f}" width="10" height="10" fill="{escape(col)}" stroke="#FFFFFF" stroke-width="1"/>'
                    )
                elif marker == "diamond":
                    layer_legends.append(
                        f'  <polygon points="{lx + 7:.1f},{ly - 10:.1f} {lx + 12:.1f},{ly - 4:.1f} {lx + 7:.1f},{ly + 2:.1f} {lx + 2:.1f},{ly - 4:.1f}" fill="{escape(col)}" stroke="#FFFFFF" stroke-width="1"/>'
                    )
                elif marker == "triangle":
                    layer_legends.append(
                        f'  <polygon points="{lx + 7:.1f},{ly - 10:.1f} {lx + 12:.1f},{ly + 1:.1f} {lx + 2:.1f},{ly + 1:.1f}" fill="{escape(col)}" stroke="#FFFFFF" stroke-width="1"/>'
                    )
                else:
                    layer_legends.append(
                        f'  <circle cx="{lx + 7:.1f}" cy="{ly - 4:.1f}" r="5.5" fill="{escape(col)}" stroke="#FFFFFF" stroke-width="1"/>'
                    )
            else:
                layer_legends.append(
                    f'  <rect x="{lx:.1f}" y="{ly - 10:.1f}" width="14" height="10" rx="2" fill="{escape(col)}"/>'
                )
            layer_annotations.append(
                f'  <text x="{lx + 20:.1f}" y="{ly:.1f}" font-family="{escape(font_family)}" '
                f'font-size="{min_fs:.1f}" fill="{palette["text_secondary"]}">{escape(lab)}</text>'
            )
            lx += 28.0 + estimate_text_width(lab, min_fs) + 14.0

    # Experimental conditions & provenance footer line
    footer_notes: List[str] = []
    if spec.get("conditions"):
        footer_notes.append(f"Conditions: {spec['conditions']}")
    if spec.get("sources_footer"):
        footer_notes.append(f"Sources: {spec['sources_footer']}")
    elif spec.get("sources"):
        src_ids = ", ".join(str(s.get("id", "")) for s in spec["sources"][:6] if s.get("id"))
        if src_ids:
            footer_notes.append(f"Verified Sources: {src_ids}")
    footer_text = "  |  ".join(footer_notes) or "Editable Vector Graphical Abstract (SVG + Source-Bound Provenance)"
    f_lines = wrap_text(footer_text, canvas_w - 2 * margin, min_fs, max_lines=1)
    f_svg, _ = svg_text_block(
        "ga-footer-provenance", margin, fy + 44.0, f_lines, min_fs,
        palette["text_muted"], font_family, role="provenance-footer"
    )
    layer_annotations.append("  " + f_svg)

    # --- Embedded Provenance Metadata ---
    provenance_doc = {
        "schema": "ga-provenance/v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "case_id": spec.get("case_id", ""),
        "preset": preset_name,
        "palette": palette_name,
        "layout": layout_name,
        "canvas": {"width_px": canvas_w, "height_px": canvas_h},
        "sources": spec.get("sources", []),
        "uncertainties": spec.get("uncertainties", []),
        "elements": provenance_elements,
    }
    meta_json_escaped = escape(json.dumps(provenance_doc, ensure_ascii=False))

    # --- Assemble Complete Layered SVG ---
    svg_parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg"',
        f'     xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"',
        f'     xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"',
        f'     width="{canvas_w:.0f}" height="{canvas_h:.0f}" viewBox="0 0 {canvas_w:.0f} {canvas_h:.0f}">',
        f'  <title>{escape(title)}</title>',
        f'  <desc>{escape(subtitle or title)}</desc>',
        f'  <metadata id="ga-provenance-metadata">{meta_json_escaped}</metadata>',
        '  <defs>',
        f'    <marker id="arrow-main" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">',
        f'      <path d="M 0 1 L 10 5 L 0 9 z" fill="{palette["text_secondary"]}"/>',
        '    </marker>',
        f'    <marker id="arrow-flow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">',
        f'      <path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="{palette["accent_method"]}"/>',
        '    </marker>',
        f'    <marker id="arrow-inhibit" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">',
        f'      <line x1="8" y1="1" x2="8" y2="9" stroke="{palette["accent_problem"]}" stroke-width="2.5"/>',
        '    </marker>',
        '  </defs>',
        '  <g id="layer-background" inkscape:groupmode="layer" inkscape:label="01_Background_and_Grid">',
        *layer_bg,
        '  </g>',
        '  <g id="layer-panels" inkscape:groupmode="layer" inkscape:label="02_Narrative_Panels">',
        *layer_panels,
        '  </g>',
        '  <g id="layer-entities" inkscape:groupmode="layer" inkscape:label="03_Scientific_Entities_and_Schematics">',
        *layer_entities,
        '  </g>',
        '  <g id="layer-charts" inkscape:groupmode="layer" inkscape:label="04_Data_Charts_and_Encodings">',
        *layer_charts,
        '  </g>',
        '  <g id="layer-connectors" inkscape:groupmode="layer" inkscape:label="05_Causal_and_Flow_Arrows">',
        *layer_connectors,
        '  </g>',
        '  <g id="layer-annotations" inkscape:groupmode="layer" inkscape:label="06_Live_Text_and_Annotations">',
        *layer_annotations,
        '  </g>',
        '  <g id="layer-legends" inkscape:groupmode="layer" inkscape:label="07_Legends_Scales_and_Provenance">',
        *layer_legends,
        '  </g>',
        '</svg>',
    ]
    return "\n".join(svg_parts) + "\n", provenance_doc


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile ga_spec.json into layered editable SVG + provenance map.")
    parser.add_argument("--spec", required=True, help="Path to ga_spec.json")
    parser.add_argument("--out-svg", required=True, help="Output SVG path")
    parser.add_argument("--out-provenance", default="", help="Optional provenance_map.json path")
    args = parser.parse_args()

    spec_path = Path(args.spec)
    spec = load_json(spec_path)
    svg_text, prov = compile_ga_svg(spec, spec_path.parent)

    out_svg = Path(args.out_svg)
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    out_svg.write_text(svg_text, encoding="utf-8")

    prov_path = Path(args.out_provenance) if args.out_provenance else out_svg.with_name("provenance_map.json")
    prov_path.parent.mkdir(parents=True, exist_ok=True)
    prov_path.write_text(json.dumps(prov, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps({
        "status": "ok",
        "svg": str(out_svg),
        "provenance": str(prov_path),
        "element_count": len(prov.get("elements", [])),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

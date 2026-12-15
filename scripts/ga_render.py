#!/usr/bin/env python3
"""
ga_render.py - Multi-tier SVG -> High-DPI PNG & Vector/Print PDF renderer with integrity verification.

Attempts rendering in priority order so it succeeds cleanly across Linux Harbor containers,
macOS, and Windows environments:
  1. rsvg-convert (librsvg CLI - crisp vector PDF + high-DPI PNG)
  2. inkscape CLI (full SVG 1.1/2.0 support)
  3. cairosvg (Python native Cairo bindings)
  4. resvg (Rust SVG renderer CLI for PNG)
  5. Headless Chromium / Google Chrome / Microsoft Edge (exact browser SVG engine)
  6. svglib + reportlab (Python vector PDF + PNG)
  7. Matplotlib + PIL vector-primitive fallback (guaranteed offline fallback if all native SVG
     renderers are absent; honestly flagged in render_report.json as 'fallback_approximate')

Verifies real binary magic headers (\x89PNG and %PDF-) and non-zero dimensions.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def parse_svg_size(svg_path: Path) -> Tuple[int, int]:
    root = ET.fromstring(svg_path.read_text(encoding="utf-8", errors="replace"))
    vb = root.attrib.get("viewBox", "")
    if vb:
        parts = [float(x) for x in re.split(r"[\s,]+", vb.strip()) if x]
        if len(parts) == 4 and parts[2] > 0 and parts[3] > 0:
            return int(round(parts[2])), int(round(parts[3]))
    def _num(val: str, default: int) -> int:
        m = re.search(r"[\d.]+", val or "")
        return int(round(float(m.group(0)))) if m else default
    return _num(root.attrib.get("width", "1600"), 1600), _num(root.attrib.get("height", "1000"), 1000)


def sha256_file(path: Path) -> Optional[str]:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_png(path: Path) -> Dict[str, Any]:
    if not path.is_file() or path.stat().st_size < 100:
        return {"valid": False, "reason": "missing_or_too_small"}
    head = path.read_bytes()[:24]
    if not head.startswith(b"\x89PNG\r\n\x1a\n"):
        return {"valid": False, "reason": "invalid_png_magic"}
    w = int.from_bytes(head[16:20], "big")
    h = int.from_bytes(head[20:24], "big")
    return {
        "valid": w > 0 and h > 0,
        "width_px": w,
        "height_px": h,
        "size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def verify_pdf(path: Path) -> Dict[str, Any]:
    if not path.is_file() or path.stat().st_size < 200:
        return {"valid": False, "reason": "missing_or_too_small"}
    raw = path.read_bytes()
    if not raw[:8].startswith(b"%PDF-"):
        return {"valid": False, "reason": "invalid_pdf_magic"}
    page_markers = len(re.findall(rb"/Type\s*/Page\b", raw))
    return {
        "valid": True,
        "size_bytes": path.stat().st_size,
        "page_count_est": max(1, page_markers),
        "sha256": sha256_file(path),
    }


def find_browser() -> Optional[str]:
    for name in ("chromium", "chromium-browser", "google-chrome", "chrome", "msedge"):
        p = shutil.which(name)
        if p:
            return p
    if platform.system().lower() == "windows":
        for cand in (
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        ):
            if os.path.isfile(cand):
                return cand
    return None


def render_png_with_backends(svg_path: Path, out_png: Path, scale: float, attempts: List[str]) -> Optional[str]:
    w, h = parse_svg_size(svg_path)
    out_w, out_h = int(round(w * scale)), int(round(h * scale))

    # 1. rsvg-convert
    rsvg = shutil.which("rsvg-convert")
    if rsvg:
        attempts.append("rsvg-convert")
        proc = subprocess.run(
            [rsvg, "-w", str(out_w), "-h", str(out_h), "-o", str(out_png), str(svg_path)],
            capture_output=True, text=True, timeout=60, check=False,
        )
        if proc.returncode == 0 and verify_png(out_png)["valid"]:
            return "rsvg-convert"

    # 2. inkscape
    ink = shutil.which("inkscape")
    if ink:
        attempts.append("inkscape")
        proc = subprocess.run(
            [ink, str(svg_path), "--export-type=png", f"--export-filename={out_png}", f"--export-width={out_w}"],
            capture_output=True, text=True, timeout=90, check=False,
        )
        if proc.returncode == 0 and verify_png(out_png)["valid"]:
            return "inkscape"

    # 3. cairosvg
    try:
        import cairosvg  # type: ignore
        attempts.append("cairosvg")
        cairosvg.svg2png(url=str(svg_path), write_to=str(out_png), output_width=out_w, output_height=out_h)
        if verify_png(out_png)["valid"]:
            return "cairosvg"
    except Exception:
        pass

    # 4. resvg
    resvg = shutil.which("resvg")
    if resvg:
        attempts.append("resvg")
        proc = subprocess.run(
            [resvg, "--width", str(out_w), str(svg_path), str(out_png)],
            capture_output=True, text=True, timeout=60, check=False,
        )
        if proc.returncode == 0 and verify_png(out_png)["valid"]:
            return "resvg"

    # 5. Headless Chromium / Edge
    browser = find_browser()
    if browser:
        attempts.append(f"browser:{Path(browser).name}")
        with tempfile.TemporaryDirectory() as tmp:
            html_path = Path(tmp) / "render.html"
            svg_raw = svg_path.read_text(encoding="utf-8", errors="replace")
            html_path.write_text(
                f'<!DOCTYPE html><html><head><meta charset="utf-8">'
                f'<style>html,body{{margin:0;padding:0;background:#fff;overflow:hidden;}}'
                f'svg{{display:block;width:{w}px;height:{h}px;}}</style></head>'
                f'<body>{svg_raw}</body></html>',
                encoding="utf-8",
            )
            cmd = [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                f"--window-size={w},{h}",
                f"--force-device-scale-factor={scale}",
                f"--screenshot={out_png}",
                html_path.as_uri(),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
            if proc.returncode == 0 and verify_png(out_png)["valid"]:
                return f"browser:{Path(browser).name}"

    # 6. Matplotlib vector-primitive fallback (guarantees visual inspection even in minimal Python envs)
    try:
        attempts.append("matplotlib_svg_fallback")
        if _matplotlib_render_svg(svg_path, out_png=out_png, out_pdf=None, dpi=int(96 * scale)):
            if verify_png(out_png)["valid"]:
                return "matplotlib_svg_fallback"
    except Exception:
        pass

    return None


def render_pdf_with_backends(svg_path: Path, out_pdf: Path, png_fallback: Optional[Path], attempts: List[str]) -> Optional[str]:
    # 1. rsvg-convert (vector PDF)
    rsvg = shutil.which("rsvg-convert")
    if rsvg:
        attempts.append("rsvg-convert")
        proc = subprocess.run(
            [rsvg, "-f", "pdf", "-o", str(out_pdf), str(svg_path)],
            capture_output=True, text=True, timeout=60, check=False,
        )
        if proc.returncode == 0 and verify_pdf(out_pdf)["valid"]:
            return "rsvg-convert"

    # 2. inkscape (vector PDF)
    ink = shutil.which("inkscape")
    if ink:
        attempts.append("inkscape")
        proc = subprocess.run(
            [ink, str(svg_path), "--export-type=pdf", f"--export-filename={out_pdf}"],
            capture_output=True, text=True, timeout=90, check=False,
        )
        if proc.returncode == 0 and verify_pdf(out_pdf)["valid"]:
            return "inkscape"

    # 3. cairosvg (vector PDF)
    try:
        import cairosvg  # type: ignore
        attempts.append("cairosvg")
        cairosvg.svg2pdf(url=str(svg_path), write_to=str(out_pdf))
        if verify_pdf(out_pdf)["valid"]:
            return "cairosvg"
    except Exception:
        pass

    # 4. Headless Chromium / Chrome / Edge (true vector PDF with selectable text)
    browser = find_browser()
    if browser:
        attempts.append(f"browser:{Path(browser).name}")
        w, h = parse_svg_size(svg_path)
        with tempfile.TemporaryDirectory() as tmp:
            html_path = Path(tmp) / "render_pdf.html"
            svg_raw = svg_path.read_text(encoding="utf-8", errors="replace")
            html_path.write_text(
                f'<!DOCTYPE html><html><head><meta charset="utf-8">'
                f'<style>@page{{size:{w}px {h}px;margin:0;}}'
                f'html,body{{margin:0;padding:0;width:{w}px;height:{h}px;background:#fff;overflow:hidden;}}'
                f'svg{{display:block;width:{w}px;height:{h}px;}}</style></head>'
                f'<body>{svg_raw}</body></html>',
                encoding="utf-8",
            )
            cmd = [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--print-to-pdf-no-header",
                f"--print-to-pdf={out_pdf}",
                html_path.as_uri(),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
            if proc.returncode == 0 and verify_pdf(out_pdf)["valid"]:
                return f"browser:{Path(browser).name}"

    # 5. svglib + reportlab (vector PDF)
    try:
        from svglib.svglib import svg2rlg  # type: ignore
        from reportlab.graphics import renderPDF  # type: ignore
        attempts.append("svglib+reportlab")
        drawing = svg2rlg(str(svg_path))
        if drawing is not None:
            renderPDF.drawToFile(drawing, str(out_pdf))
            if verify_pdf(out_pdf)["valid"]:
                return "svglib+reportlab"
    except Exception:
        pass

    # 5. PIL high-DPI PNG -> PDF wrapper (preserves exact rendered raster inside valid PDF)
    if png_fallback and png_fallback.is_file():
        try:
            from PIL import Image  # type: ignore
            attempts.append("pil_png_to_pdf")
            img = Image.open(png_fallback).convert("RGB")
            img.save(str(out_pdf), "PDF", resolution=300.0)
            if verify_pdf(out_pdf)["valid"]:
                return "pil_png_to_pdf"
        except Exception:
            pass

    # 6. Matplotlib fallback PDF
    try:
        attempts.append("matplotlib_svg_fallback")
        if _matplotlib_render_svg(svg_path, out_png=None, out_pdf=out_pdf, dpi=300):
            if verify_pdf(out_pdf)["valid"]:
                return "matplotlib_svg_fallback"
    except Exception:
        pass

    return None


def _matplotlib_render_svg(
    svg_path: Path,
    out_png: Optional[Path],
    out_pdf: Optional[Path],
    dpi: int = 192,
) -> bool:
    """Lightweight fallback renderer for basic SVG primitives when no native SVG engine is installed."""
    import matplotlib  # type: ignore
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # type: ignore
    from matplotlib.patches import Circle, Ellipse, Polygon, Rectangle  # type: ignore

    w, h = parse_svg_size(svg_path)
    root = ET.fromstring(svg_path.read_text(encoding="utf-8", errors="replace"))

    fig = plt.figure(figsize=(w / 96.0, h / 96.0), dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    ax.axis("off")

    def strip(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    def parse_color(val: Optional[str]) -> Tuple[Optional[str], float]:
        if not val or val == "none" or val.startswith("url("):
            return None, 1.0
        if len(val) == 9 and val.startswith("#"):
            alpha = int(val[7:9], 16) / 255.0
            return val[:7], alpha
        return val, 1.0

    def walk(elem: ET.Element, tx: float = 0.0, ty: float = 0.0, sx: float = 1.0, sy: float = 1.0) -> None:
        tr = elem.attrib.get("transform", "")
        if tr:
            m_t = re.search(r"translate\(\s*([-\d.]+)(?:[\s,]+([-\d.]+))?\s*\)", tr)
            if m_t:
                tx += float(m_t.group(1)) * sx
                ty += float(m_t.group(2) or 0.0) * sy
            m_s = re.search(r"scale\(\s*([-\d.]+)(?:[\s,]+([-\d.]+))?\s*\)", tr)
            if m_s:
                sx *= float(m_s.group(1))
                sy *= float(m_s.group(2) or m_s.group(1))

        tag = strip(elem.tag)
        if tag in ("defs", "metadata", "title", "desc"):
            return

        fc, fa = parse_color(elem.attrib.get("fill"))
        ec, ea = parse_color(elem.attrib.get("stroke"))
        lw = float(elem.attrib.get("stroke-width", "1.0") or "1.0") * ((sx + sy) / 2.0)

        if tag == "rect":
            rx = tx + float(elem.attrib.get("x", 0)) * sx
            ry = ty + float(elem.attrib.get("y", 0)) * sy
            rw = float(elem.attrib.get("width", 0)) * sx
            rh = float(elem.attrib.get("height", 0)) * sy
            ax.add_patch(Rectangle((rx, ry), rw, rh, facecolor=fc or "none", edgecolor=ec or "none", linewidth=lw, alpha=fa if fc else ea))
        elif tag == "circle":
            cx = tx + float(elem.attrib.get("cx", 0)) * sx
            cy = ty + float(elem.attrib.get("cy", 0)) * sy
            r = float(elem.attrib.get("r", 0)) * ((sx + sy) / 2.0)
            ax.add_patch(Circle((cx, cy), r, facecolor=fc or "none", edgecolor=ec or "none", linewidth=lw, alpha=fa if fc else ea))
        elif tag == "ellipse":
            cx = tx + float(elem.attrib.get("cx", 0)) * sx
            cy = ty + float(elem.attrib.get("cy", 0)) * sy
            rx = float(elem.attrib.get("rx", 0)) * sx * 2
            ry = float(elem.attrib.get("ry", 0)) * sy * 2
            ax.add_patch(Ellipse((cx, cy), rx, ry, facecolor=fc or "none", edgecolor=ec or "none", linewidth=lw, alpha=fa if fc else ea))
        elif tag == "line":
            x1 = tx + float(elem.attrib.get("x1", 0)) * sx
            y1 = ty + float(elem.attrib.get("y1", 0)) * sy
            x2 = tx + float(elem.attrib.get("x2", 0)) * sx
            y2 = ty + float(elem.attrib.get("y2", 0)) * sy
            if ec:
                ax.plot([x1, x2], [y1, y2], color=ec, linewidth=lw)
        elif tag in ("polyline", "polygon"):
            pts_raw = re.findall(r"([-\d.]+)[,\s]+([-\d.]+)", elem.attrib.get("points", ""))
            pts = [(tx + float(px) * sx, ty + float(py) * sy) for px, py in pts_raw]
            if pts:
                if tag == "polygon":
                    ax.add_patch(Polygon(pts, closed=True, facecolor=fc or "none", edgecolor=ec or "none", linewidth=lw, alpha=fa if fc else ea))
                elif ec:
                    ax.plot([p[0] for p in pts], [p[1] for p in pts], color=ec, linewidth=lw)
        elif tag == "text":
            x0 = tx + float(elem.attrib.get("x", 0)) * sx
            y0 = ty + float(elem.attrib.get("y", 0)) * sy
            fs = float(elem.attrib.get("font-size", "12") or "12") * 0.72 * ((sx + sy) / 2.0)
            fw = elem.attrib.get("font-weight", "normal")
            ha_map = {"start": "left", "middle": "center", "end": "right"}
            ha = ha_map.get(elem.attrib.get("text-anchor", "start"), "left")
            rot = 0.0
            m_rot = re.search(r"rotate\(\s*([-\d.]+)", elem.attrib.get("transform", ""))
            if m_rot:
                rot = -float(m_rot.group(1))
            tspans = [c for c in list(elem) if strip(c.tag) == "tspan"]
            if tspans:
                cur_y = y0
                for ts in tspans:
                    dy = float(ts.attrib.get("dy", "0") or "0") * sy
                    cur_y += dy
                    if ts.text:
                        ax.text(x0, cur_y, ts.text, fontsize=fs, fontweight=fw, color=fc or "#0F172A", ha=ha, va="baseline", rotation=rot)
            elif elem.text:
                ax.text(x0, y0, elem.text, fontsize=fs, fontweight=fw, color=fc or "#0F172A", ha=ha, va="baseline", rotation=rot)

        for child in list(elem):
            walk(child, tx, ty, sx, sy)

    walk(root)
    if out_png:
        fig.savefig(str(out_png), dpi=dpi)
    if out_pdf:
        fig.savefig(str(out_pdf), dpi=dpi)
    plt.close(fig)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Render SVG to high-DPI PNG and PDF with integrity verification.")
    parser.add_argument("--svg", required=True, help="Input SVG file path")
    parser.add_argument("--out-png", required=True, help="Output PNG path")
    parser.add_argument("--out-pdf", required=True, help="Output PDF path")
    parser.add_argument("--scale", type=float, default=2.0, help="PNG scale factor (default: 2.0)")
    parser.add_argument("--report", default="", help="Optional render_report.json path")
    args = parser.parse_args()

    svg_path = Path(args.svg)
    out_png = Path(args.out_png)
    out_pdf = Path(args.out_pdf)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    out_pdf.parent.mkdir(parents=True, exist_ok=True)

    png_attempts: List[str] = []
    pdf_attempts: List[str] = []

    png_backend = render_png_with_backends(svg_path, out_png, args.scale, png_attempts)
    pdf_backend = render_pdf_with_backends(
        svg_path, out_pdf, out_png if png_backend else None, pdf_attempts
    )

    png_check = verify_png(out_png)
    pdf_check = verify_pdf(out_pdf)

    _vector_backends = {
        "rsvg-convert", "inkscape", "cairosvg", "resvg", "svglib+reportlab",
    }

    def _fidelity(backend: Optional[str]) -> str:
        if not backend:
            return "none"
        if backend in _vector_backends or backend.startswith("browser:"):
            return "vector"
        # matplotlib_svg_fallback renders a partial primitive subset (no <path>/<marker>/<image>);
        # pil_png_to_pdf wraps a raster PNG inside a valid PDF.
        return "approximate"

    png_approx = _fidelity(png_backend) == "approximate"
    pdf_approx = _fidelity(pdf_backend) == "approximate"
    approximate_notes = []
    if png_approx:
        approximate_notes.append(
            "PNG backend is approximate: path-based icons, arrowheads (markers), and embedded <image> may be incomplete. "
            "Install rsvg-convert/inkscape/cairosvg/resvg for full fidelity."
        )
    if pdf_approx:
        approximate_notes.append(
            "PDF backend is approximate: it wraps the rendered raster rather than embedding vector objects. "
            "Install rsvg-convert/inkscape/cairosvg or svglib+reportlab for a true vector PDF."
        )

    report = {
        "svg": str(svg_path),
        "svg_sha256": sha256_file(svg_path),
        "png": {
            "path": str(out_png),
            "backend": png_backend,
            "fidelity": _fidelity(png_backend),
            "approximate": png_approx,
            "attempts": png_attempts,
            "verification": png_check,
        },
        "pdf": {
            "path": str(out_pdf),
            "backend": pdf_backend,
            "fidelity": _fidelity(pdf_backend),
            "approximate": pdf_approx,
            "attempts": pdf_attempts,
            "verification": pdf_check,
        },
        "all_valid": bool(png_check.get("valid") and pdf_check.get("valid")),
        "approximate_notes": approximate_notes,
    }

    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["all_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

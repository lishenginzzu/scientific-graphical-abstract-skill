#!/usr/bin/env python3
"""
source_extractor.py - Raw source evidence extractor for PDF, CSV/TSV, JSON, Markdown/Text, and SVG files.

Reads ACTUAL input files directly (never assuming content from domain labels or filenames) and
writes a structured evidence bundle with exact file/page/row/element locators to support
source-bound scientific Graphical Abstract design and independent verification.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List


def extract_pdf(path: Path, max_pages: int = 25) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "file": str(path),
        "type": "pdf",
        "backend": None,
        "page_count": 0,
        "pages": [],
        "warnings": [],
    }
    # Tier 1: PyMuPDF (fitz)
    try:
        import fitz  # type: ignore
        doc = fitz.open(str(path))
        result["backend"] = "pymupdf"
        result["page_count"] = len(doc)
        for i in range(min(len(doc), max_pages)):
            text = doc[i].get_text("text")
            result["pages"].append({
                "page": i + 1,
                "char_count": len(text),
                "text": text,
            })
        doc.close()
        return result
    except Exception:
        pass

    # Tier 2: pdfplumber
    try:
        import pdfplumber  # type: ignore
        with pdfplumber.open(str(path)) as pdf:
            result["backend"] = "pdfplumber"
            result["page_count"] = len(pdf.pages)
            for i, page in enumerate(pdf.pages[:max_pages]):
                text = page.extract_text() or ""
                tables = page.extract_tables() or []
                result["pages"].append({
                    "page": i + 1,
                    "char_count": len(text),
                    "text": text,
                    "tables_preview": tables[:3],
                })
        return result
    except Exception:
        pass

    # Tier 3: pypdf
    try:
        from pypdf import PdfReader  # type: ignore
        reader = PdfReader(str(path))
        result["backend"] = "pypdf"
        result["page_count"] = len(reader.pages)
        for i, page in enumerate(reader.pages[:max_pages]):
            text = page.extract_text() or ""
            result["pages"].append({
                "page": i + 1,
                "char_count": len(text),
                "text": text,
            })
        return result
    except Exception:
        pass

    # Tier 4: pdftotext CLI
    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        try:
            proc = subprocess.run(
                [pdftotext, str(path), "-"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if proc.returncode == 0:
                raw_pages = proc.stdout.split("\x0c")
                result["backend"] = "pdftotext"
                result["page_count"] = len([p for p in raw_pages if p.strip()])
                for i, text in enumerate(raw_pages[:max_pages]):
                    if text.strip():
                        result["pages"].append({
                            "page": i + 1,
                            "char_count": len(text),
                            "text": text,
                        })
                return result
        except Exception as exc:
            result["warnings"].append(f"pdftotext failed: {exc}")

    result["warnings"].append("No PDF parser available (fitz/pdfplumber/pypdf/pdftotext missing).")
    return result


def extract_tabular(path: Path, max_rows: int = 200) -> Dict[str, Any]:
    delim = "\t" if path.suffix.lower() == ".tsv" else ","
    rows: List[Dict[str, Any]] = []
    headers: List[str] = []
    numeric_summary: Dict[str, Dict[str, float]] = {}

    with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f, delimiter=delim)
        headers = list(reader.fieldnames or [])
        for idx, row in enumerate(reader):
            if idx >= max_rows:
                break
            rows.append(dict(row))

    for col in headers:
        vals: List[float] = []
        for r in rows:
            raw = (r.get(col) or "").strip()
            try:
                vals.append(float(raw))
            except Exception:
                pass
        if vals:
            numeric_summary[col] = {
                "count": len(vals),
                "min": min(vals),
                "max": max(vals),
                "mean": round(sum(vals) / len(vals), 6),
            }

    return {
        "file": str(path),
        "type": "tabular",
        "headers": headers,
        "row_count_extracted": len(rows),
        "numeric_summary": numeric_summary,
        "rows": rows,
    }


def extract_excel(path: Path, max_rows: int = 200) -> Dict[str, Any]:
    """Best-effort Excel (.xlsx/.xls) extraction using pandas/openpyxl when available."""
    result: Dict[str, Any] = {
        "file": str(path),
        "type": "excel",
        "backend": None,
        "sheets": {},
        "warnings": [],
    }
    try:
        import pandas as pd  # type: ignore
        result["backend"] = "pandas"
        xls = pd.ExcelFile(str(path))
        for sheet in xls.sheet_names[:8]:
            df = pd.read_excel(xls, sheet_name=sheet, nrows=max_rows)
            rows = df.astype(str).where(df.notna(), "").to_dict(orient="records")
            result["sheets"][sheet] = {
                "columns": [str(c) for c in df.columns],
                "row_count_extracted": len(rows),
                "rows": rows,
            }
        return result
    except Exception as exc:
        result["warnings"].append(f"Excel extraction unavailable or failed: {exc}")
        return result


def extract_svg_inventory(path: Path) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    root = ET.fromstring(raw)

    def strip_ns(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    layers: List[Dict[str, Any]] = []
    texts: List[Dict[str, Any]] = []
    shape_counts: Dict[str, int] = {}

    for elem in root.iter():
        tag = strip_ns(elem.tag)
        if tag == "g":
            gid = elem.attrib.get("id", "")
            label = None
            for k, v in elem.attrib.items():
                if k.endswith("label"):
                    label = v
            if gid or label:
                layers.append({"id": gid, "label": label})
        elif tag == "text":
            content = "".join(elem.itertext()).strip()
            if content:
                texts.append({
                    "id": elem.attrib.get("id", ""),
                    "x": elem.attrib.get("x"),
                    "y": elem.attrib.get("y"),
                    "font_size": elem.attrib.get("font-size"),
                    "text": content,
                })
        elif tag in ("rect", "circle", "ellipse", "line", "polyline", "polygon", "path", "image"):
            shape_counts[tag] = shape_counts.get(tag, 0) + 1

    return {
        "file": str(path),
        "type": "svg",
        "width": root.attrib.get("width"),
        "height": root.attrib.get("height"),
        "viewBox": root.attrib.get("viewBox"),
        "layer_count": len(layers),
        "layers": layers[:80],
        "text_count": len(texts),
        "texts": texts[:150],
        "shape_counts": shape_counts,
    }


def extract_text_file(path: Path, max_chars: int = 50000) -> Dict[str, Any]:
    text = path.read_text(encoding="utf-8", errors="replace")
    numbers = re.findall(r"(?<!\w)[+-]?\d+(?:\.\d+)?(?:\s*(?:%|±|nm|μm|um|mm|cm|mM|μM|uM|nM|pM|mg|kg|g|mL|L|h|min|s|°C|K|kDa|bp|kb|mV|V|mA|W|Hz|fold|×))?", text)
    return {
        "file": str(path),
        "type": "text",
        "char_count": len(text),
        "truncated": len(text) > max_chars,
        "text": text[:max_chars],
        "numeric_tokens_sample": numbers[:80],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract structured raw evidence from input materials.")
    parser.add_argument("--input-dir", default="/input", help="Directory containing case materials")
    parser.add_argument("--out", required=True, help="Output JSON path for extracted evidence bundle")
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    bundle: Dict[str, Any] = {
        "source_dir": str(input_dir),
        "rule_reminder": "Raw files are the sole ground truth. Never fabricate missing numbers or rely on inaccurate domain labels.",
        "items": [],
        "errors": [],
    }

    if not input_dir.exists():
        bundle["errors"].append(f"Input directory does not exist: {input_dir}")
    else:
        for p in sorted(input_dir.rglob("*")):
            if not p.is_file():
                continue
            ext = p.suffix.lower()
            try:
                if ext == ".pdf":
                    bundle["items"].append(extract_pdf(p))
                elif ext in (".csv", ".tsv"):
                    bundle["items"].append(extract_tabular(p))
                elif ext in (".xlsx", ".xls"):
                    bundle["items"].append(extract_excel(p))
                elif ext == ".svg":
                    bundle["items"].append(extract_svg_inventory(p))
                elif ext == ".json":
                    data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                    bundle["items"].append({
                        "file": str(p),
                        "type": "json",
                        "data": data,
                    })
                elif ext in (".md", ".txt", ".yaml", ".yml", ".xml", ".fasta", ".fa"):
                    bundle["items"].append(extract_text_file(p))
                else:
                    bundle["items"].append({
                        "file": str(p),
                        "type": "binary_or_other",
                        "ext": ext,
                        "size_bytes": p.stat().st_size,
                    })
            except Exception as exc:
                bundle["errors"].append({"file": str(p), "error": str(exc)})

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(bundle, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "status": "ok",
        "out": str(out_path),
        "extracted_count": len(bundle["items"]),
        "error_count": len(bundle["errors"]),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

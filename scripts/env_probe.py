#!/usr/bin/env python3
"""
env_probe.py - Environment, tool, font, and input contract discovery for Graphical Abstract Skill.

Reads environment/resources.yaml (if present), probes installed Python modules and CLI renderers,
discovers available fonts, and parses /input/case.json + /input/task.md to lock down the exact
output_contract before any drawing begins.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List


PYTHON_MODULES = [
    "fitz",        # PyMuPDF
    "pdfplumber",
    "pypdf",
    "pypdf2",
    "cairosvg",
    "svglib",
    "reportlab",
    "PIL",
    "matplotlib",
    "numpy",
    "pandas",
    "lxml",
    "yaml",
    "playwright",
]

CLI_TOOLS = [
    "rsvg-convert",
    "inkscape",
    "resvg",
    "chromium",
    "chromium-browser",
    "google-chrome",
    "chrome",
    "msedge",
    "pdftotext",
    "pdftoppm",
    "gs",
    "fc-list",
]


def probe_python_modules() -> Dict[str, bool]:
    results: Dict[str, bool] = {}
    for mod in PYTHON_MODULES:
        try:
            importlib.import_module(mod)
            results[mod] = True
        except Exception:
            results[mod] = False
    return results


def probe_cli_tools() -> Dict[str, str]:
    found: Dict[str, str] = {}
    for tool in CLI_TOOLS:
        path = shutil.which(tool)
        if path:
            found[tool] = path
    # Check common Windows browser paths as fallback
    if platform.system().lower() == "windows":
        extra_browsers = {
            "msedge": [
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            ],
            "chrome": [
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            ],
        }
        for name, candidates in extra_browsers.items():
            if name not in found:
                for cand in candidates:
                    if os.path.isfile(cand):
                        found[name] = cand
                        break
    return found


def probe_fonts(cli_tools: Dict[str, str]) -> List[str]:
    fonts: List[str] = []
    if "fc-list" in cli_tools:
        try:
            proc = subprocess.run(
                [cli_tools["fc-list"], ":", "family"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if proc.returncode == 0:
                seen = set()
                for line in proc.stdout.splitlines():
                    for part in line.split(","):
                        fam = part.strip()
                        if fam and fam not in seen:
                            seen.add(fam)
                            fonts.append(fam)
                fonts.sort()
                return fonts[:80]
        except Exception:
            pass
    # Fallback: check matplotlib font manager if available
    try:
        from matplotlib import font_manager
        seen = sorted({f.name for f in font_manager.fontManager.ttflist})
        return seen[:80]
    except Exception:
        return ["DejaVu Sans", "Arial", "Helvetica", "Liberation Sans", "sans-serif"]


def read_resources_yaml(candidates: List[Path]) -> Dict[str, Any]:
    for path in candidates:
        if path.is_file():
            raw = path.read_text(encoding="utf-8", errors="replace")
            return {"found": True, "path": str(path), "preview": raw[:4000]}
    return {"found": False, "path": None, "preview": ""}


def inspect_input_dir(input_dir: Path) -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "input_dir": str(input_dir),
        "exists": input_dir.exists(),
        "files": [],
        "case_id": None,
        "output_contract": None,
        "task_md_preview": None,
        "has_existing_svg": False,
        "has_pdf": False,
        "has_tabular_data": False,
    }
    if not input_dir.exists():
        return info

    for p in sorted(input_dir.rglob("*")):
        if p.is_file():
            rel = str(p.relative_to(input_dir))
            ext = p.suffix.lower()
            info["files"].append({
                "relative_path": rel,
                "absolute_path": str(p),
                "size_bytes": p.stat().st_size,
                "ext": ext,
            })
            if ext == ".svg":
                info["has_existing_svg"] = True
            elif ext == ".pdf":
                info["has_pdf"] = True
            elif ext in (".csv", ".tsv", ".xlsx", ".xls", ".json"):
                if p.name != "case.json":
                    info["has_tabular_data"] = True

    case_json_path = input_dir / "case.json"
    if case_json_path.is_file():
        try:
            case_data = json.loads(case_json_path.read_text(encoding="utf-8"))
            info["case_id"] = case_data.get("case_id") or case_data.get("id")
            info["output_contract"] = case_data.get("output_contract")
            info["case_keys"] = list(case_data.keys())
        except Exception as exc:
            info["case_json_error"] = str(exc)

    task_md_path = input_dir / "task.md"
    if task_md_path.is_file():
        info["task_md_preview"] = task_md_path.read_text(
            encoding="utf-8", errors="replace"
        )[:4000]

    return info


def recommend_render_chain(py_mods: Dict[str, bool], cli_tools: Dict[str, str]) -> List[str]:
    chain: List[str] = []
    for tool in ("rsvg-convert", "inkscape", "resvg"):
        if tool in cli_tools:
            chain.append(f"cli:{tool}")
    if py_mods.get("cairosvg"):
        chain.append("python:cairosvg")
    for browser in ("chromium", "chromium-browser", "google-chrome", "chrome", "msedge"):
        if browser in cli_tools:
            chain.append(f"browser:{browser}")
            break
    if py_mods.get("svglib") and py_mods.get("reportlab"):
        chain.append("python:svglib+reportlab")
    if py_mods.get("matplotlib"):
        chain.append("python:matplotlib_fallback")
    if py_mods.get("PIL"):
        chain.append("python:pil_fallback")
    return chain


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe environment and input contract.")
    parser.add_argument("--input-dir", default="/input", help="Input directory (default: /input)")
    parser.add_argument("--work-dir", default="/app/work", help="Work directory (default: /app/work)")
    parser.add_argument("--out", default="", help="Output JSON report path")
    args = parser.parse_args()

    py_mods = probe_python_modules()
    cli_tools = probe_cli_tools()
    fonts = probe_fonts(cli_tools)

    resources_candidates = [
        Path("environment/resources.yaml"),
        Path("/app/environment/resources.yaml"),
        Path("/environment/resources.yaml"),
        Path(args.input_dir) / "environment/resources.yaml",
    ]
    resources_info = read_resources_yaml(resources_candidates)
    input_info = inspect_input_dir(Path(args.input_dir))
    render_chain = recommend_render_chain(py_mods, cli_tools)

    report = {
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "python_modules": py_mods,
        "cli_tools": cli_tools,
        "recommended_render_chain": render_chain,
        "available_fonts_sample": fonts,
        "resources_yaml": resources_info,
        "input_summary": input_info,
    }

    out_path = Path(args.out) if args.out else Path(args.work_dir) / "env_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "status": "ok",
        "report_path": str(out_path),
        "render_chain": render_chain,
        "case_id": input_info.get("case_id"),
        "input_file_count": len(input_info.get("files", [])),
        "has_existing_svg": input_info.get("has_existing_svg"),
        "has_pdf": input_info.get("has_pdf"),
        "has_tabular_data": input_info.get("has_tabular_data"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

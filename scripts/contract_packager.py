#!/usr/bin/env python3
"""
contract_packager.py - Safe result.json builder that strictly preserves original output_contract fields.

Reads /input/case.json, preserves case_id and EVERY field declared in output_contract without
dropping or renaming original keys, merges verified deliverable paths, provenance/sources,
status, uncertainties, QA audit summary, and change logs, and writes valid UTF-8 JSON.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple


def _no_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Duplicate JSON key detected: {k}")
        out[k] = v
    return out


def _reject_nonfinite(val: str) -> None:
    raise ValueError(f"Non-finite JSON number is not allowed: {val}")


def load_strict_json(path: Path) -> Dict[str, Any]:
    raw = path.read_text(encoding="utf-8-sig")
    data = json.loads(raw, object_pairs_hook=_no_duplicate_keys, parse_constant=_reject_nonfinite)
    if not isinstance(data, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return data


def atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_name = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=str(path.parent),
            prefix=".result-", suffix=".tmp", delete=False
        ) as handle:
            tmp_name = handle.name
            json.dump(data, handle, indent=2, ensure_ascii=False, allow_nan=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, str(path))
        tmp_name = None
    finally:
        if tmp_name and os.path.exists(tmp_name):
            os.unlink(tmp_name)


def deep_merge_preserve(base: Dict[str, Any], updates: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(base)
    for k, v in updates.items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = deep_merge_preserve(out[k], v)
        else:
            out[k] = v
    return out


def extract_contract_skeleton(case_data: Dict[str, Any]) -> Dict[str, Any]:
    skeleton: Dict[str, Any] = {}
    if "case_id" in case_data:
        skeleton["case_id"] = case_data["case_id"]
    elif "id" in case_data:
        skeleton["case_id"] = case_data["id"]

    oc = case_data.get("output_contract")
    if isinstance(oc, dict):
        # Handle both direct key-value templates and JSON-schema-like "properties"
        if "properties" in oc and isinstance(oc["properties"], dict):
            for k in oc["properties"].keys():
                skeleton.setdefault(k, None)
        elif "required_fields" in oc and isinstance(oc["required_fields"], list):
            for k in oc["required_fields"]:
                skeleton.setdefault(str(k), None)
        else:
            for k, v in oc.items():
                if k not in ("description", "notes", "format"):
                    skeleton.setdefault(k, v if not isinstance(v, str) else None)
    return skeleton


def main() -> int:
    parser = argparse.ArgumentParser(description="Package final result.json while preserving original output_contract.")
    parser.add_argument("--case-json", required=True, help="Path to /input/case.json")
    parser.add_argument("--payload", required=True, help="Path to agent-prepared payload JSON with deliverable fields")
    parser.add_argument("--qa-report", default="", help="Optional path to qa_report.json")
    parser.add_argument("--provenance", default="", help="Optional path to provenance_map.json")
    parser.add_argument("--changelog", default="", help="Optional path to change_log.json")
    parser.add_argument("--out", required=True, help="Output path (e.g. /app/output/result.json)")
    args = parser.parse_args()

    case_path = Path(args.case_json)
    case_data = load_strict_json(case_path) if case_path.is_file() else {}
    skeleton = extract_contract_skeleton(case_data)

    payload = load_strict_json(Path(args.payload))
    result = deep_merge_preserve(skeleton, payload)

    # Guarantee case_id is never lost
    if "case_id" in case_data and not result.get("case_id"):
        result["case_id"] = case_data["case_id"]

    # Attach honest operational metadata without overwriting existing contract keys
    result.setdefault("status", "completed")
    result.setdefault("generated_at_utc", datetime.now(timezone.utc).isoformat())
    result.setdefault("uncertainties", [])
    result.setdefault("sources", [])

    if args.qa_report and Path(args.qa_report).is_file():
        qa = json.loads(Path(args.qa_report).read_text(encoding="utf-8"))
        result.setdefault("qa_summary", {
            "passed": qa.get("passed"),
            "gates": qa.get("gates"),
            "issues": qa.get("issues", []),
            "warnings": qa.get("warnings", []),
        })

    if args.provenance and Path(args.provenance).is_file():
        prov = json.loads(Path(args.provenance).read_text(encoding="utf-8"))
        if not result.get("sources") and prov.get("sources"):
            result["sources"] = prov["sources"]
        result.setdefault("provenance_record", str(args.provenance))

    if args.changelog and Path(args.changelog).is_file():
        cl = json.loads(Path(args.changelog).read_text(encoding="utf-8"))
        result.setdefault("change_log_summary", {
            "applied_count": cl.get("applied_count"),
            "failed_count": cl.get("failed_count"),
            "summary": cl.get("summary"),
            "file": str(args.changelog),
        })

    out_path = Path(args.out)
    atomic_write_json(out_path, result)

    missing_required = [k for k, v in result.items() if k in skeleton and v is None]
    print(json.dumps({
        "status": "ok",
        "out": str(out_path),
        "case_id": result.get("case_id"),
        "contract_keys_preserved": list(skeleton.keys()),
        "null_contract_fields": missing_required,
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

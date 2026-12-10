#!/usr/bin/env python3
"""
svg_patcher.py - Source-Preserving SVG Diff-Editor for Graphical Abstracts.

Edits an existing SVG file while strictly preserving untouched layers, element IDs, typography,
styles, and original scientific attributions. Emits both the updated editable SVG and a
machine-readable change_log.json recording before/after values, source citations, and hashes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


SVG_NS = "http://www.w3.org/2000/svg"
INKSCAPE_NS = "http://www.inkscape.org/namespaces/inkscape"
SODIPODI_NS = "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"
XLINK_NS = "http://www.w3.org/1999/xlink"

ET.register_namespace("", SVG_NS)
ET.register_namespace("inkscape", INKSCAPE_NS)
ET.register_namespace("sodipodi", SODIPODI_NS)
ET.register_namespace("xlink", XLINK_NS)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def find_by_id(root: ET.Element, target_id: str) -> Optional[ET.Element]:
    for elem in root.iter():
        if elem.attrib.get("id") == target_id:
            return elem
    return None


def find_parent(root: ET.Element, child: ET.Element) -> Optional[ET.Element]:
    for elem in root.iter():
        if child in list(elem):
            return elem
    return None


def apply_patch_ops(root: ET.Element, operations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []

    for idx, op in enumerate(operations):
        action = (op.get("op") or "").strip().lower()
        source_id = str(op.get("source_id", ""))
        reason = str(op.get("reason", ""))
        rec: Dict[str, Any] = {
            "index": idx,
            "op": action,
            "source_id": source_id,
            "reason": reason,
            "applied": False,
        }

        if action == "update_text":
            target_id = op.get("target_id", "")
            new_text = str(op.get("new_text", ""))
            elem = find_by_id(root, target_id)
            if elem is not None:
                before = "".join(elem.itertext())
                tspans = [c for c in list(elem) if strip_ns(c.tag) == "tspan"]
                if tspans:
                    lines = new_text.splitlines() or [new_text]
                    tspans[0].text = lines[0]
                    for t_i, ts in enumerate(tspans[1:], start=1):
                        ts.text = lines[t_i] if t_i < len(lines) else ""
                else:
                    elem.text = new_text
                if source_id:
                    elem.set("data-source-id", source_id)
                rec.update({"target_id": target_id, "before": before, "after": new_text, "applied": True})
            else:
                rec["error"] = f"Element id '{target_id}' not found."

        elif action == "replace_text_match":
            match_str = str(op.get("match", ""))
            replace_str = str(op.get("replace", ""))
            count = 0
            for elem in root.iter():
                if elem.text and match_str in elem.text:
                    elem.text = elem.text.replace(match_str, replace_str)
                    if source_id:
                        elem.set("data-source-id", source_id)
                    count += 1
            rec.update({"match": match_str, "replace": replace_str, "replacements": count, "applied": count > 0})
            if count == 0:
                rec["error"] = f"No text node contained '{match_str}'."

        elif action == "set_attribute":
            target_id = op.get("target_id", "")
            attr = str(op.get("attribute", ""))
            val = str(op.get("value", ""))
            elem = find_by_id(root, target_id)
            if elem is not None and attr:
                before = elem.attrib.get(attr)
                elem.set(attr, val)
                if source_id:
                    elem.set("data-source-id", source_id)
                rec.update({"target_id": target_id, "attribute": attr, "before": before, "after": val, "applied": True})
            else:
                rec["error"] = f"Element '{target_id}' not found or attribute empty."

        elif action == "add_svg_fragment":
            parent_id = op.get("parent_id", "")
            fragment = str(op.get("svg_fragment", "")).strip()
            parent = find_by_id(root, parent_id) if parent_id else root
            if parent is not None and fragment:
                wrapped = f'<g xmlns="{SVG_NS}">{fragment}</g>'
                frag_root = ET.fromstring(wrapped)
                added_count = 0
                for child in list(frag_root):
                    if source_id and "data-source-id" not in child.attrib:
                        child.set("data-source-id", source_id)
                    parent.append(child)
                    added_count += 1
                rec.update({"parent_id": parent_id or "<svg-root>", "added_nodes": added_count, "applied": added_count > 0})
            else:
                rec["error"] = f"Parent '{parent_id}' not found or fragment empty."

        elif action == "remove_element":
            target_id = op.get("target_id", "")
            elem = find_by_id(root, target_id)
            if elem is not None:
                parent = find_parent(root, elem)
                if parent is not None:
                    parent.remove(elem)
                    rec.update({"target_id": target_id, "applied": True})
                else:
                    rec["error"] = f"Cannot remove root element '{target_id}'."
            else:
                rec["error"] = f"Element '{target_id}' not found."

        else:
            rec["error"] = f"Unsupported operation: '{action}'"

        records.append(rec)

    return records


def upsert_provenance_metadata(root: ET.Element, change_log: Dict[str, Any]) -> None:
    meta_elem = None
    for child in list(root):
        if strip_ns(child.tag) == "metadata":
            meta_elem = child
            break
    if meta_elem is None:
        meta_elem = ET.Element(f"{{{SVG_NS}}}metadata", {"id": "ga-provenance-metadata"})
        root.insert(0, meta_elem)

    existing: Dict[str, Any] = {}
    if meta_elem.text:
        try:
            existing = json.loads(meta_elem.text)
        except Exception:
            existing = {"previous_raw_metadata": meta_elem.text[:1000]}

    history = list(existing.get("change_history", []))
    history.append({
        "timestamp_utc": change_log["timestamp_utc"],
        "applied_count": change_log["applied_count"],
        "summary": change_log.get("summary", "Source-preserving SVG patch"),
        "operations": change_log["records"],
    })
    existing["change_history"] = history
    existing["last_modified_utc"] = change_log["timestamp_utc"]
    meta_elem.text = json.dumps(existing, ensure_ascii=False)


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply source-preserving edits to an existing SVG.")
    parser.add_argument("--in-svg", required=True, help="Input SVG file path")
    parser.add_argument("--patch", required=True, help="JSON patch specification path")
    parser.add_argument("--out-svg", required=True, help="Output patched SVG file path")
    parser.add_argument("--out-changelog", default="", help="Output change_log.json path")
    args = parser.parse_args()

    in_path = Path(args.in_svg)
    raw_in = in_path.read_text(encoding="utf-8-sig")
    root = ET.fromstring(raw_in)

    patch_spec = json.loads(Path(args.patch).read_text(encoding="utf-8-sig"))
    ops = patch_spec.get("operations", [])
    records = apply_patch_ops(root, ops)

    change_log: Dict[str, Any] = {
        "schema": "ga-changelog/v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "input_svg": str(in_path),
        "input_sha256": sha256_text(raw_in),
        "summary": patch_spec.get("summary", "Source-preserving SVG update"),
        "total_operations": len(records),
        "applied_count": sum(1 for r in records if r.get("applied")),
        "failed_count": sum(1 for r in records if not r.get("applied")),
        "records": records,
    }

    upsert_provenance_metadata(root, change_log)

    out_svg_path = Path(args.out_svg)
    out_svg_path.parent.mkdir(parents=True, exist_ok=True)
    xml_out = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")
    out_svg_path.write_text(xml_out, encoding="utf-8")
    change_log["output_svg"] = str(out_svg_path)
    change_log["output_sha256"] = sha256_text(xml_out)

    log_path = Path(args.out_changelog) if args.out_changelog else out_svg_path.with_name("change_log.json")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(json.dumps(change_log, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps({
        "status": "ok" if change_log["failed_count"] == 0 else "partial",
        "out_svg": str(out_svg_path),
        "changelog": str(log_path),
        "applied_count": change_log["applied_count"],
        "failed_count": change_log["failed_count"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

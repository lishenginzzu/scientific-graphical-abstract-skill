# Troubleshooting & Exception Recovery Playbook

This playbook defines deterministic recovery actions for the six required failure modes in Graphical Abstract generation and editing.

## 1. Missing Numerical Values or Incomplete Source Materials
- **Symptom**: A required metric, error bar, sample size (`n`), scale bar, or experimental condition is absent from all raw input files.
- **Recovery**:
  - **NEVER** fabricate, interpolate, or guess missing scientific numbers.
  - Render `[UNREPORTED]` (or omit the unverified numeric badge and show qualitative direction only if supported by source text).
  - Record an explicit entry in `ga_spec.json -> uncertainties` and `result.json -> uncertainties` stating what is missing and which files were searched.

## 2. Entity Ambiguity or Misleading Domain Labels
- **Symptom**: `case.json` metadata or a filename suggests one domain/entity name, while the actual PDF or CSV contains a different organism, molecule, material, or unit.
- **Recovery**:
  - Treat raw input files (PDF text/tables, CSV/TSV, original SVG) as the sole ground truth.
  - Log the discrepancy transparently in `uncertainties` and `provenance_map.json`.

## 3. Text Overflow or Overlapping Labels
- **Symptom**: `ga_qa_validator.py` reports `overflow_count > 0` or `overlap_count > 0`, or visual PNG inspection shows clipped text.
- **Recovery**:
  1. Shorten overly verbose descriptions (keep Graphical Abstract labels concise; move lengthy statistical caveats to caption/footer or `result.json`).
  2. Adjust panel `width_weight` in `ga_spec.json` to give dense panels (e.g., `results` chart) more horizontal width.
  3. Switch layout template from `horizontal_4stage` to `grid_2x2` (doubles available vertical space per panel) or choose a larger preset (`general_academic_widescreen` 1600×1000).
  4. Re-compile and re-run `ga_qa_validator.py` until `overflow_count == 0` and `overlap_count == 0`.

## 4. Missing Fonts or Font Substitution
- **Symptom**: Target system lacks `Arial` or `Helvetica`, causing metric drift during SVG→PNG/PDF rendering.
- **Recovery**:
  - Always use the multi-platform sans-serif fallback stack defined in `configs/journal_presets.json`:
    `DejaVu Sans, Arial, Helvetica, Liberation Sans, sans-serif`.
  - Check `env_report.json -> available_fonts_sample` (from `env_probe.py`). If a CJK title is required, prepend an installed CJK sans-serif font (e.g., `Noto Sans CJK SC`, `WenQuanYi Micro Hei`, `Microsoft YaHei`) ahead of `DejaVu Sans`.

## 5. Canvas Bounds Exceeded or Small Font Readability Failure
- **Symptom**: `typography.below_floor_count > 0` or chart bars/labels sit outside `viewBox`.
- **Recovery**:
  - Verify `preset` matches the case's canvas requirement; enforce `min_font_pt >= 10` for annotations and `>= 12` for body labels.
  - Reduce number of entities per panel (max 3–4 core entities per panel) rather than shrinking fonts below readability threshold.

## 6. Renderer Failure or Partial Deliverables Under Budget Pressure
- **Symptom**: `cairosvg` or `inkscape` is missing, or execution approaches time/request budget (900s / 64 requests).
- **Recovery**:
  - `ga_render.py` automatically cascades through 7 rendering backends (`rsvg-convert` → `inkscape` → `cairosvg` → `resvg` → headless Chromium/Edge → `svglib+reportlab` → `matplotlib_svg_fallback`).
  - If `render_report.json -> png.pdf.fidelity == "approximate"` and the case depends on `<path>`-heavy icons, `<marker>` arrowheads, or embedded source images, try installing a native renderer before finalizing: `python -m pip install cairosvg` (pure-Python cairo binding), then re-run `ga_render.py` and `ga_qa_validator.py`. Do not silently accept the approximate preview when the primary scientific content is invisible in it.
  - **Early Checkpoint Rule**: Always compile, render, and package a valid v1 deliverable (SVG + PNG + PDF + `result.json`) by step ~15–20, then run QA and refine to v2. If any backend fails completely, record the exact error in `result.json -> status` (`partial`) and `uncertainties`—never claim an unrendered file was rendered.

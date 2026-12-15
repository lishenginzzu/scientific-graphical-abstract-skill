---
name: scientific-graphical-abstract
description: Design, compile, edit, render, and audit single-page, publication-ready, fully editable scientific Graphical Abstracts (SVG + real PNG/PDF previews + source-bound provenance and result.json) from raw papers, PDFs, experimental datasets, or existing SVG figures. Use whenever a task asks to create or edit a scientific Graphical Abstract, TOC graphic, or single-page research summary figure with traceable entities, causal/spatial relations, data-bound charts, and editable vector deliverables.
---

# Scientific Graphical Abstract Skill (Source-Bound Editable SVG Engine)

This Skill guides an Agent to produce or edit **single-page, publication-ready, fully editable scientific Graphical Abstracts** that organize **Research Problem → Method/Mechanism → Core Results → Conclusion** into a self-consistent visual language, with every entity, arrow, numeric value, unit, and legend strictly traceable to raw input files.

## Scope & Hard Rules

- **In Scope**: Single-page scientific Graphical Abstract content distillation, entity/spatial/causal layout, data-to-visual encoding, layered editable SVG authoring or source-preserving SVG editing, real PNG/PDF rendering, perceptual/structural QA, and contract-compliant `result.json` packaging.
- **Out of Scope**: Full manuscript writing, statistical hypothesis testing from raw replicates, or experimental protocol design.
- **Non-Negotiable Ground-Truth Rules**:
  1. **Read Actual Raw Files First**: Always parse actual PDFs, CSV/TSV/JSON tables, text files, and existing SVGs in `/input`. **Never** assume scientific content from filenames or potentially inaccurate domain labels.
  2. **Zero Fabrication**: Never invent missing numbers, p-values, sample sizes, units, scale bars, or software states. If a value is missing from all inputs, mark it `[UNREPORTED]` and document it in `uncertainties`.
  3. **Editable Vector First**: Never submit a flat raster PNG screenshot as the editable source. Always deliver a real, layered SVG (`inkscape:groupmode="layer"`, live `<text>/<tspan>`, vector schematics/charts) **AND** real rendered `.png` + `.pdf` previews.
  4. **Contract Fidelity**: `/app/output/result.json` MUST preserve `case_id` and **every** original field declared in `/input/case.json -> output_contract`. Never drop or rename contract keys.
  5. **Early Checkpoint Discipline**: Under Harbor budgets (64 requests / 900s), save a complete, valid v1 deliverable (SVG + PNG + PDF + `result.json`) early (~step 15–20), then run QA and refine to v2.

---

## Quick Decision Tree (Choose Your Workflow Path)

After running Stage 1 (`env_probe.py`), select the path matching `/input`:

- **Path A — Declarative Structured GA (`ga_composer.py`)**:
  Best for standard 4-stage, 3-column mechanism, 2×2, or comparative Graphical Abstracts. Supports **spatial mechanistic schematics** (`panels[*].schematic` with biological/material compartments, lipid-bilayer/solid boundaries, positioned nodes, and labeled activation/inhibition/transport arrows), **native editable vector charts** (`bar`, `grouped_bar`, `horizontal_bar`, `line`, `scatter`, `heatmap` bound directly to CSV/JSON), **base64 source images** (`panels[*].source_image`), and vector icons.
- **Path B — Bespoke High-Craft Scientific SVG (for Complex Biological Pathways / Custom Apparatus)**:
  When a case requires a custom spatial biological diagram (e.g., primary biological sources like `figure03` with intricate multi-compartment anatomy, custom organelle geometry, or specialized experimental setups beyond template grids), write a clean Python script in `/app/work/build_ga.py` that emits a bespoke `1200×675` layered SVG following **the exact same canonical standards**:
  - 7 Inkscape/Illustrator layers from `configs/layer_spec.json` (`layer-background` … `layer-legends`),
  - CVD-safe & grayscale-tested colors from `configs/palettes.json`,
  - Live `<text>/<tspan>` with `font-size >= 14` (≥ 5.6 pt at 170 mm print width),
  - `data-source-id` & `data-narrative-role` attributes + embedded `<metadata>` JSON provenance,
  - Real data plotted accurately from extracted CSV/PDF tables (never hand-guessed bars),
  - Then run the exact same Stage 5 pipeline (`ga_render.py` → `ga_qa_validator.py` → `contract_packager.py`).
- **Path C — Source-Preserving Edit of an Existing SVG / Biological Figure (`svg_patcher.py`)**:
  Inspect existing layers/IDs/texts from `evidence_bundle.json` → author `patch_spec.json` → apply targeted DOM edits with `scripts/svg_patcher.py` so untouched layers, IDs, styles, and original biological/scientific sources are preserved and logged in `change_log.json`.

---

## 5-Stage Source-Bound Execution Protocol

Assume `SKILL_DIR` is `/skills/weekly-skill` (or the directory containing this `SKILL.md`), inputs are in `/input`, scratch files go to `/app/work`, and final deliverables go to `/app/output`.

### Stage 1 — Environment, Fonts & Contract Discovery
Inspect `environment/resources.yaml`, available renderers, installed fonts, and `/input/case.json` + `/input/task.md`:

```bash
python "$SKILL_DIR/scripts/env_probe.py" \
  --input-dir /input \
  --work-dir /app/work \
  --out /app/work/env_report.json
```

Read `/app/work/env_report.json` and `/input/task.md` carefully. Lock down:
- `case_id` and exact `output_contract` fields and filenames required in `/app/output`.
- Target canvas dimensions / journal preset (see `configs/journal_presets.json`).
- Available SVG→PNG/PDF renderer chain and installed fonts.

### Stage 2 — Raw Source Extraction & Fact Ledger
Extract raw text, PDF pages, CSV/TSV tables, JSON data, and existing SVG structure directly from `/input`:

```bash
python "$SKILL_DIR/scripts/source_extractor.py" \
  --input-dir /input \
  --out /app/work/evidence_bundle.json
```

From `/app/work/evidence_bundle.json`, write `/app/work/fact_ledger.json` before designing any graphic. Every claim, entity, spatial/causal link, numeric value, unit, scale bar, and experimental condition MUST have a source ID (`S1`, `S2`, ...) pointing to exact `file` + `page/table/row/section`.
- **Misleading-Label Cross-Check**: Compare any domain/topic tags in `case.json` against the actual raw PDF/CSV/SVG text. If they conflict, follow the raw files 100% and log the discrepancy in `uncertainties`.
- **Biological Mechanism Rigor** (for primary biological sources such as `figure03`): Preserve exact molecular names, subcellular compartments (extracellular / membrane / cytosol / nucleus / organelle), model/species scope (in vitro ≠ in vivo), and causal polarity (`activation →`, `inhibition ⊣`, `binding —`, `transport ⇢`; never turn correlation into causation).

### Stage 3 — Scientific Information Architecture & Visual Spec
Follow the **3-Second Thumbnail & Scientific Fidelity Rules**:
- **One clear narrative spine**: Problem → Method/Mechanism → Core Results → Conclusion (no dead-end branches; correlation ≠ causation; proposed ≠ observed).
- **One dominant visual anchor**: Give the Core Results panel the largest visual weight (`width_weight` e.g. `1.3–1.45`, ~35% area share) so readers spot the primary finding in 3 seconds rather than scanning four flat equal boxes.
- **Thumbnail-legible typography**: Default to `1200×675` (`general_academic_widescreen` / `nature_landscape`) with `font-size >= 14 u` (≥ 5.6 pt at 170 mm print width) so `thumbnail_legibility` passes cleanly.
- **Tight word budget**: Keep canvas copy concise (aim for 60–90 words outside axis/legend/footer; `ga_qa_validator.py` raises an advisory warning above 120 words). Move verbose caveats to `result.json` or captions.
- **Spatial schematics over generic text boxes**: Whenever explaining a biological pathway, catalytic interface, or device mechanism, prefer `panels[*].schematic` (compartments + positioned nodes + labeled activation/inhibition/transport arrows) or Path B bespoke vector geometry over stacked rectangular text cards.
- **Source-image integrity**: If a case supplies a primary biological/microscopy image that must appear, embed it via `panels[*].source_image` (base64-embedded, `preserveAspectRatio="xMidYMid meet"`, explicit `crop` metadata, never stretched) and keep all vector annotations/arrows/text in separate editable layers.

Select:
- **Layout template** (`templates/`):
  - `horizontal_4stage.json`: Problem → Method → Results → Conclusion (default for general papers)
  - `mechanism_3col.json`: System/Problem → Molecular/Material Mechanism → Results & Conclusion
  - `grid_2x2.json`: Dense 2×2 multi-panel summary
  - `comparison_split.json`: Control/Baseline vs Proposed + Quantitative Benchmark
- **Colorblind-safe & grayscale-tested palette** (`configs/palettes.json`):
  `okabe_ito_academic` (default), `nature_biomed`, `materials_energy`, or `tol_bright`.
- **Journal preset** (`configs/journal_presets.json`):
  `general_academic_widescreen` (1200×675, thumbnail-optimized default), `nature_landscape` (1200×675), `elsevier_standard` (1328×531), `acs_toc` (1000×562), `cell_square` (1200×1200), `rsc_standard` (1200×600).

Author `/app/work/ga_spec.json` (for Path A/B) or `/app/work/patch_spec.json` (for Path C).
- Assign explicit `role` (`problem`, `method`, `results`, `conclusion`) to panels so narrative flow is unmistakable.
- Tag every panel, entity, chart, and metric highlight with `source_id` matching `sources`.
- Use accurate causal arrow semantics via `relation_to_next`: `flow` / `activation` (solid arrow), `inhibition` (flat T-bar `⊣`), or `hypothesis` (dashed arrow).
- For data charts (`bar`, `grouped_bar`, `horizontal_bar`, `line`, `scatter`, `heatmap`), always include `y_label`, `unit`, exact `values`, `errors` (when reported), and `significance` (when reported). For `scatter`, optionally provide `series[*].x_values` (numeric x positions) and `x_min`/`x_max`; otherwise categorical `categories` are spaced evenly.

### Stage 4 — Deterministic Layered SVG Compilation OR Source-Preserving Patch

**Path A / B (Compile from `ga_spec.json`)**:
```bash
python "$SKILL_DIR/scripts/ga_composer.py" \
  --spec /app/work/ga_spec.json \
  --out-svg /app/output/graphical_abstract.svg \
  --out-provenance /app/output/provenance_map.json
```
*(Use the exact output filenames required by `output_contract` if it specifies different names.)*

**Path C (Source-Preserving Edit of existing SVG)**:
```bash
python "$SKILL_DIR/scripts/svg_patcher.py" \
  --in-svg /input/<existing.svg> \
  --patch /app/work/patch_spec.json \
  --out-svg /app/output/graphical_abstract.svg \
  --out-changelog /app/output/change_log.json
```

### Stage 5 — Multi-Tier Rendering, 11-Gate Automated QA & Contract Packaging

1. **Render real PNG (high-DPI) and 1-page vector PDF previews**:
```bash
python "$SKILL_DIR/scripts/ga_render.py" \
  --svg /app/output/graphical_abstract.svg \
  --out-png /app/output/graphical_abstract.png \
  --out-pdf /app/output/graphical_abstract.pdf \
  --scale 2.0 \
  --report /app/work/render_report.json
```

2. **Run 11-gate automated QA validator (including thumbnail legibility, SHA-256 freshness binding, and Gate 11 source-number grounding)**:
```bash
python "$SKILL_DIR/scripts/ga_qa_validator.py" \
  --svg /app/output/graphical_abstract.svg \
  --png /app/output/graphical_abstract.png \
  --pdf /app/output/graphical_abstract.pdf \
  --render-report /app/work/render_report.json \
  --evidence-bundle /app/work/evidence_bundle.json \
  --out /app/output/qa_report.json
```
Inspect `qa_report.json` (and inspect the rendered PNG visually if multimodal inspection is available). **Hard gates** (XML validity, editability, canvas overflow, export integrity, SHA-256 freshness) block `passed`; **advisory gates** (text overlap, typography floor, CVD/contrast, narrative pillars, thumbnail legibility, word budget, Gate 11 source-number grounding) are reported under `advisory_gate_failures`. **Mandatory v1 → v2 Polish**: After saving a valid v1 checkpoint early, resolve any hard or advisory failure (especially any ungrounded number, label overlap, or weak hierarchy), re-render so SHA-256 freshness stays green, and record refinements in `change_log.json`. Also check `render_report.json -> png/pdf.fidelity`; if it is `approximate`, prefer installing `rsvg-convert`/`inkscape`/`cairosvg`/`resvg` for full-fidelity vector exports.

3. **Package `/app/output/result.json` preserving ALL original contract fields**:
Write `/app/work/result_payload.json` containing all required contract values, deliverable paths, verified source list, honest `status` (`completed` or `partial`), and `uncertainties`, then run:
```bash
python "$SKILL_DIR/scripts/contract_packager.py" \
  --case-json /input/case.json \
  --payload /app/work/result_payload.json \
  --qa-report /app/output/qa_report.json \
  --provenance /app/output/provenance_map.json \
  --out /app/output/result.json
```
Verify `null_contract_fields` in stdout is empty (`[]`) before finishing.

---

## Exception Handling & Recovery Summary

See `docs/TROUBLESHOOTING_AND_RECOVERY.md` for full playbooks:
- **Missing numbers / incomplete data**: Render `[UNREPORTED]` or qualitative direction only; log in `uncertainties`. Never invent numbers.
- **Entity ambiguity / wrong domain label**: Follow raw PDF/CSV content; log the label discrepancy in `uncertainties`.
- **Text overflow / overlap**: Shorten labels, adjust panel `width_weight`, or switch to `grid_2x2` / `general_academic_widescreen`; re-validate until `overflow_count == 0`.
- **Missing fonts**: Use the multi-platform stack (`DejaVu Sans, Arial, Helvetica, Liberation Sans, sans-serif`) or an installed CJK font from `env_report.json`.
- **Renderer failure**: `ga_render.py` automatically cascades across 7 backends (`rsvg-convert` → `inkscape` → `cairosvg` → `resvg` → headless Chromium/Edge → `svglib+reportlab` → `matplotlib_svg_fallback`) and reports exact backend + binary verification honestly.

## Bundled Resources

- `configs/journal_presets.json` — Journal dimensions, DPI, font floors, and font stacks
- `configs/palettes.json` — CVD-safe & grayscale-tested scientific color palettes
- `configs/layer_spec.json` — 7-layer Inkscape/Illustrator SVG specification
- `templates/` — 4 reusable declarative layout templates (`horizontal_4stage`, `mechanism_3col`, `grid_2x2`, `comparison_split`)
- `scripts/` — 8 modular Python CLI tools (pure Python stdlib core; optional graceful acceleration with system renderers/PDF parsers)
- `docs/METHODOLOGY_AND_BENCHMARK.md` — Architecture, baseline comparison, 6-aspect rubric, and limitations
- `docs/TROUBLESHOOTING_AND_RECOVERY.md` — Detailed failure recovery playbooks
- `examples/` — Minimal illustrative example (explicitly marked as synthetic demo, not official case output)
- `tests/` — Standard-library unit tests (`python -m unittest discover -s "$SKILL_DIR/tests" -v`)

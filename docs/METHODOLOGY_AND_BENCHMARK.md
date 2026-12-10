# Methodology, Comparison, and Self-Verification Protocol

## 1. Core Architectural Innovation: Source-Bound Declarative Compilation

Baseline AI Agents typically fail at scientific Graphical Abstracts in four recurring ways:
1. **Unverified hallucination**: Inventing numbers, misreading domain labels, or reversing causal arrows.
2. **Structural instability across runs**: Writing raw SVG coordinates ad-hoc produces wildly inconsistent layouts and frequent text-box collisions across repeated runs.
3. **Non-editable or broken deliverables**: Delivering a flat Matplotlib PNG screenshot instead of a layered editable vector source, or converting text into uneditable paths.
4. **Destructive editing**: When asked to edit an existing scientific SVG, rewriting the whole file from scratch drops original layers, styles, and scientific attributions.

This Skill solves all four problems through a **5-Stage Source-Bound Pipeline**:

```
Stage 1: Environment & Contract Discovery (env_probe.py)
   ↓ locks output_contract + available renderers + system fonts
Stage 2: Raw Evidence Extraction & Fact Ledger (source_extractor.py)
   ↓ reads actual PDFs / CSVs / SVGs directly; ignores misleading domain labels
Stage 3: Narrative & Visual Encoding Plan (ga_spec.json OR patch_spec.json)
   ↓ separates scientific content/provenance from pixel geometry
Stage 4: Deterministic Layered SVG Compilation (ga_composer.py)
         OR Source-Preserving SVG Diff-Editing (svg_patcher.py)
   ↓ produces 7-layer editable SVG + provenance_map.json / change_log.json
Stage 5: Multi-Tier Render + 8-Gate Automated QA + Contract Packaging
         (ga_render.py -> ga_qa_validator.py -> contract_packager.py)
   ↓ verifies real PNG/PDF exports, zero overflow, CVD/grayscale safety, exact result.json
```

## 2. Methodological Comparison vs. Existing Approaches

| Capability | Baseline LLM (Ad-hoc SVG/Code) | Matplotlib-Only Plot | Manual BioRender / Illustrator | **This Skill (Source-Bound GA Engine)** |
| --- | --- | --- | --- | --- |
| Source-to-element traceability | Manual / often missing | None | Manual | **Automated (`data-source-id` + `<metadata>` + `provenance_map.json`)** |
| Structural consistency across repeats | Low (coordinate drift) | Medium | High (manual) | **High (deterministic template layout compiler)** |
| Native editable vector layers + live text | Inconsistent | Weak (flat or messy groups) | High | **High (7 Inkscape/Illustrator semantic layers)** |
| Real data-bound charts inside GA | Often hand-drawn fake bars | Good (but no schematic layout) | Manual import | **Native SVG charts directly hydrated from CSV/JSON data** |
| Source-preserving SVG editing + diff log | Usually rewrites entire SVG | N/A | Manual | **DOM-level `svg_patcher.py` + SHA-256 `change_log.json`** |
| CVD (colorblind) & grayscale preflight | None | Manual | Manual | **Automated Viénot CVD + WCAG contrast audit** |

## 3. Six-Aspect Reusable Self-Verification Rubric

For teams or researchers building reusable Graphical Abstract evaluation benchmarks, every deliverable should be audited across six orthogonal dimensions:

1. **Scientific Entities**: Correct nomenclature, biological/material hierarchy, and compartments verified against raw input files.
2. **Spatial & Causal Relations**: Accurate arrow directionality (activation `→`, inhibition `⊣`, catalysis, dashed hypothesis) and scale bars.
3. **Data Encoding**: Exact numeric fidelity (values, SD/SEM error bars, significance markers, units) between raw tables/CSVs and plotted bar/line/heatmap geometry.
4. **Legends & Annotations**: 1:1 color/pattern/symbol correspondence with colorblind-safe and grayscale-distinguishable encoding.
5. **Editable Source Integrity**: Valid SVG XML, semantic `<g inkscape:groupmode="layer">` hierarchy, live `<text>/<tspan>`, zero raster-only substitutes.
6. **Export & Contract Fidelity**: Verified PNG + PDF previews, zero canvas clipping/text overlap, and lossless preservation of `output_contract` + `case_id` in `result.json`.

## 4. Scope Boundaries, Known Limitations, and Maintenance

- **Out of Scope**: Full manuscript writing, statistical hypothesis testing from raw experimental replicates, or experimental protocol design.
- **Known Limitations**:
  - Complex 3D molecular ribbon renderings (e.g., PDB crystal structures) or photographic microscopy panels should be referenced cleanly rather than approximated as simple 2D icons; if a case provides an original figure image that must be embedded alongside vector overlays, keep vector overlays and live text in separate editable layers and document the source image explicitly.
  - Text-width estimation in `ga_composer.py` is calibrated for sans-serif fonts (`DejaVu Sans` / `Arial` / `Helvetica`); always inspect the rendered PNG (or `qa_report.json`) when using custom serif or CJK fonts.
  - When all native SVG renderers (`rsvg-convert`, `inkscape`, `cairosvg`, `resvg`, headless Chromium) are absent, `ga_render.py` falls back to a lightweight Matplotlib primitive renderer (PNG) or a raster-wrapped PDF (PIL) and flags the backend honestly in `render_report.json` via `png/pdf.fidelity` (`approximate`) plus `approximate_notes`. This fallback does not render `<path>`-heavy icons, `<marker>` arrowheads, or embedded `<image>` elements, so install a native renderer when a case depends on those features.
- **Maintenance**: All presets, palettes, and layer rules live in `configs/*.json` and can be extended without modifying Python code.

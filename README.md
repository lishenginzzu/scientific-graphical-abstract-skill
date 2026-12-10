# Scientific Graphical Abstract Skill (`scientific-graphical-abstract`)

A source-bound, deterministic Agent Skill for creating, editing, rendering, and auditing **single-page, publication-ready, fully editable scientific Graphical Abstracts** (layered SVG + high-DPI PNG + PDF + provenance & QA records).

## Key Features

- **Source-Bound Evidence First**: Extracts raw text, PDFs, CSV/TSV, Excel (`.xlsx`/`.xls` via pandas when available), JSON, and existing SVG layers directly from input files (`scripts/source_extractor.py`)—never trusting inaccurate domain labels or fabricating missing numbers.
- **Deterministic Layered SVG Compiler**: Compiles a declarative Semantic IR (`ga_spec.json`) into a 7-layer Inkscape/Illustrator-editable SVG (`scripts/ga_composer.py`) with live `<text>/<tspan>`, Latin+CJK line wrapping, 13 pure-vector scientific icons (`scripts/svg_icons.py`), and embedded `<metadata>` provenance.
- **Native Editable Vector Data Charts**: Renders `bar`, `grouped_bar`, `horizontal_bar`, `line`, `scatter`, and `heatmap` charts directly as editable SVG elements bound to CSV/JSON source data, complete with error bars, significance markers, units, and synchronized legends. `scatter` accepts either categorical `categories` or numeric `series[*].x_values` (`x_min`/`x_max`).
- **Source-Preserving SVG Diff-Editor**: Applies targeted DOM-level edits to existing SVGs (`scripts/svg_patcher.py`) without destroying untouched layers, styles, or original attributions, emitting a SHA-256 audited `change_log.json`.
- **7-Tier Multi-Backend Renderer**: Cascades cleanly across `rsvg-convert`, `inkscape`, `cairosvg`, `resvg`, headless Chromium/Edge, `svglib+reportlab`, and a Matplotlib fallback (`scripts/ga_render.py`) with PNG/PDF magic-byte verification and an honest `fidelity`/`approximate` flag when only the partial Matplotlib/PIL fallback is available.
- **10-Gate Automated Visual, Perceptual & Freshness QA**: Audits XML/viewBox validity, editability & source-image aspect-ratio integrity, canvas overflow, text-box overlaps, typography floors, WCAG 2.1 contrast, Viénot CVD (Protanopia/Deuteranopia/Tritanopia) color separation, 4-pillar completeness, source traceability, export integrity, **3-second 170 mm thumbnail legibility & visual hierarchy**, and **SHA-256 export freshness binding** (`scripts/ga_qa_validator.py`).
- **Atomic Lossless Contract Packager**: Preserves `case_id` and every original `output_contract` key in `result.json` using atomic temp-file replacement while rejecting duplicate keys and non-finite JSON numbers (`scripts/contract_packager.py`).

## Repository Layout

```text
.
├── SKILL.md                              # Agent Skill entrypoint (YAML frontmatter + 5-stage protocol)
├── README.md                             # Project overview & usage guide
├── configs/
│   ├── journal_presets.json              # Elsevier, Nature, ACS, Cell, RSC, General Academic presets
│   ├── palettes.json                     # CVD-safe & grayscale-verified scientific palettes
│   └── layer_spec.json                   # Canonical 7-layer Inkscape/Illustrator SVG spec
├── templates/
│   ├── horizontal_4stage.json            # Problem -> Method -> Results -> Conclusion
│   ├── mechanism_3col.json               # System -> Molecular/Material Mechanism -> Outcome
│   ├── grid_2x2.json                     # Dense 2x2 multi-panel scientific summary
│   └── comparison_split.json             # Control vs Proposed + Quantitative Benchmark
├── scripts/
│   ├── env_probe.py                      # Environment, font, renderer, and contract discovery
│   ├── source_extractor.py               # Raw PDF / CSV / TSV / JSON / SVG evidence extractor
│   ├── svg_icons.py                      # Pure-vector scientific iconography library
│   ├── ga_composer.py                    # Deterministic Semantic IR -> Layered Editable SVG compiler
│   ├── svg_patcher.py                    # Source-preserving SVG DOM diff-editor + change_log.json
│   ├── ga_render.py                      # 7-tier SVG -> PNG/PDF renderer + binary verifier
│   ├── ga_qa_validator.py                # 8-gate structural, geometry, CVD/WCAG, and source QA auditor
│   └── contract_packager.py              # Lossless result.json output_contract packager
├── docs/
│   ├── METHODOLOGY_AND_BENCHMARK.md      # Architecture, comparison matrix, 6-aspect rubric, limitations
│   └── TROUBLESHOOTING_AND_RECOVERY.md   # Exception & partial-deliverable recovery playbooks
└── examples/
    ├── minimal_example_input.json        # Synthetic illustrative input (NOT official case)
    ├── minimal_example_ga_spec.json      # Synthetic illustrative IR spec
    └── minimal_example_README.md         # Step-by-step runnable demo guide
```

## Dependencies

- **Core (Required)**: Python 3.9+ standard library only (`json`, `csv`, `xml.etree.ElementTree`, `pathlib`, `re`, `math`, `hashlib`).
- **Optional (Auto-detected by `env_probe.py`)**:
  - PDF parsing: `pymupdf` (`fitz`), `pdfplumber`, `pypdf`, or `pdftotext` CLI.
  - High-fidelity SVG→PNG/PDF rendering: `rsvg-convert`, `inkscape`, `cairosvg`, `resvg`, headless `chromium`/`chrome`/`msedge`, `svglib`+`reportlab`, or `matplotlib`+`Pillow`.

## Quick Start & Self-Tests

- Illustrative walkthrough: [examples/minimal_example_README.md](examples/minimal_example_README.md)
- Run bundled standard-library unit tests (synthetic data only, temporary directories):
```bash
python -m unittest discover -s tests -v
```

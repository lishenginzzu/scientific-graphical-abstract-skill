# Minimal Illustrative Example

> **Important Notice**: All files in `examples/` are **synthetic illustrative examples** demonstrating the Skill's CLI interface, declarative IR (`ga_spec.json`), rendering pipeline, and QA checks. They are **NOT** official competition cases, whiteboards, or precomputed formal test outputs.

## Step-by-Step Invocation

Run the following commands from the Skill root directory (e.g., `/skills/weekly-skill` inside Harbor, or your local checkout):

```bash
# 1. Compile the illustrative declarative spec into a layered editable SVG + provenance map
python scripts/ga_composer.py \
  --spec examples/minimal_example_ga_spec.json \
  --out-svg /tmp/ga_demo/graphical_abstract.svg \
  --out-provenance /tmp/ga_demo/provenance_map.json

# 2. Render real high-DPI PNG and PDF previews
python scripts/ga_render.py \
  --svg /tmp/ga_demo/graphical_abstract.svg \
  --out-png /tmp/ga_demo/graphical_abstract.png \
  --out-pdf /tmp/ga_demo/graphical_abstract.pdf \
  --report /tmp/ga_demo/render_report.json

# 3. Run automated structural, visual-bounds, CVD/grayscale, and export QA checks
python scripts/ga_qa_validator.py \
  --svg /tmp/ga_demo/graphical_abstract.svg \
  --png /tmp/ga_demo/graphical_abstract.png \
  --pdf /tmp/ga_demo/graphical_abstract.pdf \
  --out /tmp/ga_demo/qa_report.json
```

## Expected Output Artifacts (Generated at Runtime)

| File | Description |
| --- | --- |
| `graphical_abstract.svg` | 7-layer Inkscape/Illustrator-editable vector SVG with live `<text>`, native vector bar chart, error bars, scale bar, synchronized legend, and embedded `<metadata>` provenance. |
| `graphical_abstract.png` | High-DPI raster preview verified via PNG magic header and non-zero pixel dimensions. |
| `graphical_abstract.pdf` | Print-ready PDF preview verified via `%PDF-` header. |
| `provenance_map.json` | Element-by-element source mapping linking every panel, entity, chart, and numeric highlight back to `S1–S4`. |
| `qa_report.json` | Objective 8-gate audit report (XML validity, editability, overflow/overlap, typography floor, WCAG+CVD accessibility, 4-pillar completeness, traceability, export integrity). |

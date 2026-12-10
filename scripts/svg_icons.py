#!/usr/bin/env python3
"""
svg_icons.py - Pure-vector scientific iconography library for editable Graphical Abstracts.

Every icon is built from native SVG primitives (<circle>, <rect>, <path>, <line>, <polygon>, <ellipse>)
on a normalized 0..100 coordinate box and placed inside a semantic <g> group so it remains 100%
editable in Inkscape, Adobe Illustrator, and Figma. Zero raster images.
"""

from __future__ import annotations

from html import escape
from typing import Dict


def _wrap(icon_id: str, x: float, y: float, size: float, body: str, source_id: str = "") -> str:
    scale = size / 100.0
    src_attr = f' data-source-id="{escape(source_id)}"' if source_id else ""
    return (
        f'<g id="{escape(icon_id)}" data-element-role="scientific-icon"{src_attr} '
        f'transform="translate({x:.2f},{y:.2f}) scale({scale:.4f})">\n'
        f'{body}\n'
        f'</g>'
    )


def render_icon(
    kind: str,
    icon_id: str,
    x: float,
    y: float,
    size: float = 56.0,
    primary: str = "#0072B2",
    secondary: str = "#D55E00",
    accent: str = "#009E73",
    stroke: str = "#1E293B",
    source_id: str = "",
) -> str:
    """Render a named scientific vector icon centered-top-left at (x, y) with width=height=size."""
    k = (kind or "molecule").strip().lower()

    if k in ("molecule", "compound", "drug", "ligand"):
        body = f"""
  <polygon points="50,14 78,30 78,62 50,78 22,62 22,30" fill="{primary}18" stroke="{primary}" stroke-width="3.5"/>
  <line x1="50" y1="22" x2="71" y2="34" stroke="{primary}" stroke-width="2.2"/>
  <line x1="71" y1="58" x2="50" y2="70" stroke="{primary}" stroke-width="2.2"/>
  <line x1="29" y1="34" x2="29" y2="58" stroke="{primary}" stroke-width="2.2"/>
  <line x1="78" y1="30" x2="92" y2="20" stroke="{stroke}" stroke-width="3"/>
  <circle cx="92" cy="20" r="6" fill="{secondary}" stroke="{stroke}" stroke-width="2"/>
  <line x1="22" y1="62" x2="10" y2="74" stroke="{stroke}" stroke-width="3"/>
  <circle cx="10" cy="74" r="6" fill="{accent}" stroke="{stroke}" stroke-width="2"/>
  <circle cx="50" cy="14" r="5" fill="{primary}"/>
"""
    elif k in ("dna", "gene", "rna", "genome"):
        body = f"""
  <path d="M26,10 C68,26 32,48 74,64 C32,78 68,88 26,94" fill="none" stroke="{primary}" stroke-width="4.5" stroke-linecap="round"/>
  <path d="M74,10 C32,26 68,48 26,64 C68,78 32,88 74,94" fill="none" stroke="{secondary}" stroke-width="4.5" stroke-linecap="round"/>
  <line x1="34" y1="22" x2="66" y2="22" stroke="{stroke}" stroke-width="2.5"/>
  <line x1="40" y1="36" x2="60" y2="36" stroke="{stroke}" stroke-width="2.5"/>
  <line x1="34" y1="50" x2="66" y2="50" stroke="{stroke}" stroke-width="2.5"/>
  <line x1="38" y1="64" x2="62" y2="64" stroke="{stroke}" stroke-width="2.5"/>
  <line x1="34" y1="78" x2="66" y2="78" stroke="{stroke}" stroke-width="2.5"/>
"""
    elif k in ("cell", "eukaryote", "microbe", "organelle"):
        body = f"""
  <ellipse cx="50" cy="50" rx="42" ry="34" fill="{primary}1A" stroke="{primary}" stroke-width="3.5"/>
  <ellipse cx="50" cy="50" rx="36" ry="28" fill="none" stroke="{primary}" stroke-width="1.4" stroke-dasharray="4,3"/>
  <circle cx="44" cy="48" r="15" fill="{secondary}30" stroke="{secondary}" stroke-width="2.8"/>
  <circle cx="42" cy="46" r="5" fill="{secondary}"/>
  <ellipse cx="70" cy="38" rx="9" ry="5" transform="rotate(-25 70 38)" fill="{accent}40" stroke="{accent}" stroke-width="2"/>
  <ellipse cx="68" cy="64" rx="8" ry="4.5" transform="rotate(20 68 64)" fill="{accent}40" stroke="{accent}" stroke-width="2"/>
"""
    elif k in ("membrane", "bilayer", "receptor", "channel"):
        heads_top = "\n".join(
            f'  <circle cx="{cx}" cy="34" r="5" fill="{primary}" stroke="{stroke}" stroke-width="1.2"/>'
            f'<line x1="{cx-1.5}" y1="39" x2="{cx-1.5}" y2="49" stroke="{primary}" stroke-width="1.5"/>'
            f'<line x1="{cx+1.5}" y1="39" x2="{cx+1.5}" y2="49" stroke="{primary}" stroke-width="1.5"/>'
            for cx in (12, 24, 36, 64, 76, 88)
        )
        heads_bot = "\n".join(
            f'  <circle cx="{cx}" cy="68" r="5" fill="{primary}" stroke="{stroke}" stroke-width="1.2"/>'
            f'<line x1="{cx-1.5}" y1="53" x2="{cx-1.5}" y2="63" stroke="{primary}" stroke-width="1.5"/>'
            f'<line x1="{cx+1.5}" y1="53" x2="{cx+1.5}" y2="63" stroke="{primary}" stroke-width="1.5"/>'
            for cx in (12, 24, 36, 64, 76, 88)
        )
        body = f"""
{heads_top}
{heads_bot}
  <rect x="43" y="18" width="14" height="66" rx="7" fill="{secondary}35" stroke="{secondary}" stroke-width="3"/>
  <path d="M50,10 L50,88" stroke="{accent}" stroke-width="2.5" stroke-dasharray="4,3"/>
"""
    elif k in ("protein", "enzyme", "antibody", "pathway_node"):
        body = f"""
  <path d="M22,68 C10,45 25,18 48,22 C65,12 88,28 80,52 C92,72 68,90 48,80 C34,88 18,82 22,68 Z"
        fill="{primary}28" stroke="{primary}" stroke-width="3.5"/>
  <circle cx="42" cy="44" r="8" fill="{secondary}45" stroke="{secondary}" stroke-width="2.2"/>
  <circle cx="62" cy="58" r="7" fill="{accent}45" stroke="{accent}" stroke-width="2.2"/>
  <path d="M48,48 L56,54" stroke="{stroke}" stroke-width="2.2"/>
"""
    elif k in ("nanoparticle", "catalyst", "material", "crystal", "lattice"):
        body = f"""
  <circle cx="50" cy="50" r="28" fill="{primary}22" stroke="{primary}" stroke-width="3"/>
  <polygon points="50,26 70,38 70,62 50,74 30,62 30,38" fill="{primary}35" stroke="{primary}" stroke-width="2.5"/>
  <circle cx="50" cy="26" r="4.5" fill="{secondary}"/>
  <circle cx="70" cy="38" r="4.5" fill="{accent}"/>
  <circle cx="70" cy="62" r="4.5" fill="{secondary}"/>
  <circle cx="50" cy="74" r="4.5" fill="{accent}"/>
  <circle cx="30" cy="62" r="4.5" fill="{secondary}"/>
  <circle cx="30" cy="38" r="4.5" fill="{accent}"/>
  <circle cx="50" cy="50" r="6" fill="{primary}" stroke="{stroke}" stroke-width="1.8"/>
"""
    elif k in ("device", "battery", "sensor", "chip", "electrode"):
        body = f"""
  <rect x="20" y="22" width="60" height="56" rx="8" fill="{primary}1A" stroke="{primary}" stroke-width="3.5"/>
  <rect x="34" y="34" width="32" height="32" rx="4" fill="{accent}30" stroke="{accent}" stroke-width="2.5"/>
  <line x1="10" y1="36" x2="20" y2="36" stroke="{stroke}" stroke-width="3"/>
  <line x1="10" y1="50" x2="20" y2="50" stroke="{stroke}" stroke-width="3"/>
  <line x1="10" y1="64" x2="20" y2="64" stroke="{stroke}" stroke-width="3"/>
  <line x1="80" y1="36" x2="90" y2="36" stroke="{stroke}" stroke-width="3"/>
  <line x1="80" y1="50" x2="90" y2="50" stroke="{stroke}" stroke-width="3"/>
  <line x1="80" y1="64" x2="90" y2="64" stroke="{stroke}" stroke-width="3"/>
  <path d="M48,40 L42,51 L50,51 L46,60 L58,48 L50,48 Z" fill="{secondary}"/>
"""
    elif k in ("microscope", "imaging", "spectroscopy", "instrument"):
        body = f"""
  <line x1="20" y1="86" x2="80" y2="86" stroke="{stroke}" stroke-width="4.5" stroke-linecap="round"/>
  <path d="M56,24 L68,30 L52,62 L40,56 Z" fill="{primary}30" stroke="{primary}" stroke-width="3"/>
  <rect x="57" y="14" width="12" height="12" rx="2" transform="rotate(26 63 20)" fill="{secondary}" stroke="{stroke}" stroke-width="2"/>
  <path d="M62,48 C76,56 76,76 58,86" fill="none" stroke="{stroke}" stroke-width="4"/>
  <line x1="28" y1="68" x2="62" y2="68" stroke="{accent}" stroke-width="3.5" stroke-linecap="round"/>
  <circle cx="44" cy="64" r="3.5" fill="{secondary}"/>
"""
    elif k in ("flask", "synthesis", "reaction", "sample"):
        body = f"""
  <path d="M40,14 L60,14 L60,36 L82,78 C84,82 81,86 76,86 L24,86 C19,86 16,82 18,78 L40,36 Z"
        fill="{primary}18" stroke="{primary}" stroke-width="3.5" stroke-linejoin="round"/>
  <path d="M26,64 L74,64 L80,78 C81,81 79,84 75,84 L25,84 C21,84 19,81 20,78 Z"
        fill="{accent}45" stroke="none"/>
  <line x1="36" y1="14" x2="64" y2="14" stroke="{stroke}" stroke-width="3.5" stroke-linecap="round"/>
  <circle cx="44" cy="72" r="3.5" fill="{secondary}"/>
  <circle cx="57" cy="76" r="4.5" fill="{primary}"/>
  <circle cx="52" cy="54" r="2.8" fill="{accent}"/>
"""
    elif k in ("ai", "model", "network", "algorithm", "pipeline"):
        body = f"""
  <line x1="20" y1="26" x2="50" y2="20" stroke="{stroke}" stroke-width="2"/>
  <line x1="20" y1="26" x2="50" y2="50" stroke="{stroke}" stroke-width="2"/>
  <line x1="20" y1="74" x2="50" y2="50" stroke="{stroke}" stroke-width="2"/>
  <line x1="20" y1="74" x2="50" y2="80" stroke="{stroke}" stroke-width="2"/>
  <line x1="50" y1="20" x2="82" y2="38" stroke="{stroke}" stroke-width="2"/>
  <line x1="50" y1="50" x2="82" y2="38" stroke="{stroke}" stroke-width="2"/>
  <line x1="50" y1="50" x2="82" y2="66" stroke="{stroke}" stroke-width="2"/>
  <line x1="50" y1="80" x2="82" y2="66" stroke="{stroke}" stroke-width="2"/>
  <circle cx="20" cy="26" r="8" fill="{primary}" stroke="{stroke}" stroke-width="2"/>
  <circle cx="20" cy="74" r="8" fill="{primary}" stroke="{stroke}" stroke-width="2"/>
  <circle cx="50" cy="20" r="8" fill="{accent}" stroke="{stroke}" stroke-width="2"/>
  <circle cx="50" cy="50" r="8" fill="{accent}" stroke="{stroke}" stroke-width="2"/>
  <circle cx="50" cy="80" r="8" fill="{accent}" stroke="{stroke}" stroke-width="2"/>
  <circle cx="82" cy="38" r="8" fill="{secondary}" stroke="{stroke}" stroke-width="2"/>
  <circle cx="82" cy="66" r="8" fill="{secondary}" stroke="{stroke}" stroke-width="2"/>
"""
    elif k in ("chart", "metrics", "data", "result"):
        body = f"""
  <line x1="16" y1="84" x2="86" y2="84" stroke="{stroke}" stroke-width="3"/>
  <line x1="16" y1="16" x2="16" y2="84" stroke="{stroke}" stroke-width="3"/>
  <rect x="24" y="54" width="14" height="30" rx="2" fill="{primary}88" stroke="{primary}" stroke-width="2"/>
  <rect x="44" y="38" width="14" height="46" rx="2" fill="{accent}AA" stroke="{accent}" stroke-width="2"/>
  <rect x="64" y="22" width="14" height="62" rx="2" fill="{secondary}BB" stroke="{secondary}" stroke-width="2"/>
"""
    elif k in ("warning", "problem", "bottleneck", "disease"):
        body = f"""
  <polygon points="50,14 88,82 12,82" fill="{secondary}24" stroke="{secondary}" stroke-width="4" stroke-linejoin="round"/>
  <line x1="50" y1="36" x2="50" y2="60" stroke="{secondary}" stroke-width="5" stroke-linecap="round"/>
  <circle cx="50" cy="71" r="3.8" fill="{secondary}"/>
"""
    elif k in ("check", "conclusion", "impact", "target"):
        body = f"""
  <circle cx="50" cy="50" r="36" fill="{accent}20" stroke="{accent}" stroke-width="4"/>
  <polyline points="32,52 45,65 70,36" fill="none" stroke="{accent}" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/>
"""
    else:
        # Generic clean scientific entity badge
        body = f"""
  <rect x="14" y="18" width="72" height="64" rx="12" fill="{primary}20" stroke="{primary}" stroke-width="3.5"/>
  <circle cx="38" cy="50" r="10" fill="{primary}"/>
  <circle cx="64" cy="40" r="7" fill="{secondary}"/>
  <circle cx="64" cy="62" r="7" fill="{accent}"/>
  <line x1="48" y1="47" x2="57" y2="42" stroke="{stroke}" stroke-width="2.5"/>
  <line x1="48" y1="53" x2="57" y2="60" stroke="{stroke}" stroke-width="2.5"/>
"""

    return _wrap(icon_id, x, y, size, body.strip(), source_id=source_id)


AVAILABLE_ICONS: Dict[str, str] = {
    "molecule": "Small molecule / ligand / chemical ring",
    "dna": "DNA / RNA / genomic sequence",
    "cell": "Eukaryotic / microbial cell with organelles",
    "membrane": "Lipid bilayer membrane with transmembrane channel/receptor",
    "protein": "Protein / enzyme / macromolecular complex",
    "nanoparticle": "Nanoparticle / catalyst / crystalline lattice",
    "device": "Electronic / battery / sensor / microfluidic device",
    "microscope": "Microscopy / imaging / spectroscopy instrument",
    "flask": "Wet-lab synthesis / chemical reaction / sample prep",
    "ai": "Computational model / neural network / algorithm",
    "chart": "Quantitative data / benchmark / results",
    "warning": "Research gap / bottleneck / disease state",
    "check": "Validated conclusion / translational impact",
}

#!/usr/bin/env python3
"""Generate publication-grade vector architecture & protocol figures (Fig 1 & Fig 2).

Uses native 1:1 print coordinates (width=504pt = 7.00 in, viewBox="0 0 504 H")
so every font size specified in SVG equals its exact final print size in PDF points
(minimum >= 6.5 pt across all labels, titles >= 8.0 pt).

Outputs pure vector PDF-1.4 (full TrueType embedding, zero raster images, zero Type 3)
+ SVG + 300-DPI color and grayscale PNGs for visual QA.
"""
from pathlib import Path
import subprocess
import cairosvg
from PIL import Image

OUT = Path(__file__).resolve().parent
OUT.mkdir(parents=True, exist_ok=True)


def render_svg(name: str, svg_text: str) -> None:
    svg_path = OUT / f"{name}.svg"
    raw_pdf = OUT / f".{name}.raw.pdf"
    pdf_path = OUT / f"{name}.pdf"
    png_path = OUT / f"{name}_preview.png"
    gray_path = OUT / f"{name}_gray.png"
    svg_path.write_text(svg_text, encoding="utf-8")
    cairosvg.svg2pdf(url=str(svg_path), write_to=str(raw_pdf))
    subprocess.run(
        [
            "gs", "-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pdfwrite",
            "-dCompatibilityLevel=1.4", "-dEmbedAllFonts=true", "-dSubsetFonts=true",
            f"-sOutputFile={pdf_path}", str(raw_pdf),
        ],
        check=True,
    )
    raw_pdf.unlink(missing_ok=True)
    cairosvg.svg2png(url=str(svg_path), write_to=str(png_path), scale=4.0)
    Image.open(png_path).convert("L").save(gray_path)
    print(f"Rendered {name}: SVG ({svg_path.stat().st_size}B), PDF-1.4 ({pdf_path.stat().st_size}B), PNG ({Image.open(png_path).size})")


# =============================================================================
# FIGURE 1: Three-Plane Architecture & Default Zero-Code-Hosting Boundary
# Native 504 x 288 pt (7.00 x 4.00 in) — ALL fonts >= 6.5 pt
# =============================================================================
FIG1_SVG = r'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="504pt" height="288pt" viewBox="0 0 504 288">
  <defs>
    <style>
      .sans { font-family: "Liberation Sans", Helvetica, Arial, sans-serif; }
      .mono { font-family: "Liberation Mono", "DejaVu Sans Mono", monospace; }
      .zone-hdr { font-size: 8.2px; font-weight: 700; fill: #0F172A; }
      .zone-hdr-w { font-size: 8.2px; font-weight: 700; fill: #FFFFFF; }
      .card-hdr { font-size: 7.5px; font-weight: 700; fill: #0F172A; }
      .body { font-size: 6.6px; fill: #334155; }
      .body-dark { font-size: 6.6px; fill: #0F172A; }
      .body-no { font-size: 6.6px; fill: #991B1B; }
      .note { font-size: 6.5px; font-style: italic; fill: #475569; }
      .edge { font-size: 6.5px; font-weight: 700; }
    </style>
    <marker id="arr-b" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
      <path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#0B5CAD"/>
    </marker>
    <marker id="arr-t" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
      <path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#0D7C66"/>
    </marker>
    <marker id="arr-s" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
      <path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#475569"/>
    </marker>
    <marker id="arr-a" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
      <path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#B45309"/>
    </marker>
  </defs>

  <rect x="0" y="0" width="504" height="288" fill="#FFFFFF"/>

  <!-- ==================== PLANE 1: CLIENT EXECUTION & EDGE ==================== -->
  <rect x="6" y="6" width="166" height="276" rx="6" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="0.9"/>
  <rect x="6" y="6" width="166" height="21" rx="6" fill="#E2E8F0"/>
  <rect x="6" y="20" width="166" height="7" fill="#E2E8F0"/>
  <text x="13" y="19.5" class="sans zone-hdr">1. Client Execution &amp; Edge</text>

  <!-- Shared Client Box enclosing A & B so Git & LLM channels clearly serve BOTH -->
  <rect x="12" y="33" width="154" height="148" rx="5" fill="#FFFFFF" stroke="#94A3B8" stroke-width="0.85"/>
  <text x="18" y="44.5" class="sans" font-size="6.8" font-weight="700" fill="#475569">Native Agent Hosts (Independent Git)</text>

  <!-- Client A -->
  <rect x="17" y="50" width="144" height="39" rx="4" fill="#F8FAFC" stroke="#94A3B8" stroke-width="0.7"/>
  <rect x="17" y="50" width="3.5" height="39" rx="1.5" fill="#0B5CAD"/>
  <text x="25" y="61.5" class="sans card-hdr">Host A · Leader (T-1)</text>
  <text x="25" y="72.5" class="sans body">Codex CLI / OpenHands</text>
  <text x="25" y="83" class="sans body">Local workspace A</text>

  <!-- Client B -->
  <rect x="17" y="94" width="144" height="39" rx="4" fill="#F8FAFC" stroke="#94A3B8" stroke-width="0.7"/>
  <rect x="17" y="94" width="3.5" height="39" rx="1.5" fill="#0B5CAD"/>
  <text x="25" y="105.5" class="sans card-hdr">Host B · Follower (T-2)</text>
  <text x="25" y="116.5" class="sans body">Claude Code / OpenHands</text>
  <text x="25" y="127" class="sans body">Local workspace B</text>

  <!-- Shared Read-Only Edge Adapter Layer (Plane 2 in §2.2) -->
  <rect x="17" y="138" width="144" height="38" rx="4" fill="#EBF3FB" stroke="#5B9BD5" stroke-width="0.8"/>
  <text x="24" y="150" class="sans" font-size="7.1" font-weight="700" fill="#0B5CAD">2. Read-Only Edge Adapter</text>
  <text x="24" y="161" class="mono" font-size="7.1" font-weight="700" fill="#0F172A"><tspan fill="#0B5CAD">Tanral</tspan> CLI · 15-Tool MCP</text>
  <text x="24" y="171.5" class="sans body">Read-only Git + optional <tspan class="mono" font-size="7.1" font-weight="700">tanrald</tspan></text>

  <!-- Direct Local Channels (below shared client frame -> clearly serve BOTH A & B) -->
  <rect x="12" y="198" width="132" height="36" rx="4.5" fill="#ECF8F5" stroke="#0D7C66" stroke-width="0.85"/>
  <!-- Vector lock icon -->
  <rect x="18" y="211" width="8.5" height="7" rx="1.2" fill="#0D7C66"/>
  <path d="M 20 211 V 208.2 A 2.25 2.25 0 0 1 24.5 208.2 V 211" fill="none" stroke="#0D7C66" stroke-width="1.3"/>
  <text x="31" y="212" class="sans card-hdr" fill="#065F46">Trusted Git Remote</text>
  <text x="31" y="224" class="sans" font-size="6.5" fill="#065F46">Direct push/pull · Local keys</text>

  <rect x="12" y="241" width="154" height="35" rx="4.5" fill="#FFFFFF" stroke="#64748B" stroke-width="0.8" stroke-dasharray="3 2"/>
  <text x="19" y="254.5" class="sans card-hdr" fill="#334155">Direct Model Inference APIs</text>
  <text x="19" y="266.5" class="sans body">Full code context · Outside <tspan font-weight="700" fill="#0B5CAD">Tanral</tspan></text>

  <!-- Vertical connectors from shared Host A/B frame (zero box crossing!) -->
  <line x1="56" y1="182" x2="56" y2="196" stroke="#0D7C66" stroke-width="1.2" marker-start="url(#arr-t)" marker-end="url(#arr-t)"/>
  <text x="62" y="192.5" class="sans edge" fill="#0D7C66">Git I/O (A, B)</text>
  <line x1="156" y1="182" x2="156" y2="239" stroke="#475569" stroke-width="1.15" stroke-dasharray="2.5 2" marker-end="url(#arr-s)"/>
  <text x="150" y="192.5" text-anchor="end" class="sans edge" fill="#475569">LLM</text>

  <!-- ==================== TRUST BOUNDARY CORRIDOR ==================== -->
  <line x1="180" y1="10" x2="180" y2="278" stroke="#0B5CAD" stroke-width="1.2" stroke-dasharray="4.5 3"/>
  <line x1="316" y1="10" x2="316" y2="278" stroke="#0B5CAD" stroke-width="1.2" stroke-dasharray="4.5 3"/>
  <rect x="184" y="6" width="128" height="20" rx="10" fill="#0B5CAD"/>
  <text x="248" y="18.8" text-anchor="middle" class="sans" font-size="6.9" font-weight="700" fill="#FFFFFF">DEFAULT TRUST BOUNDARY</text>

  <!-- Metadata Crossing Wire -->
  <rect x="186" y="34" width="124" height="110" rx="5" fill="#EBF3FB" stroke="#0B5CAD" stroke-width="0.9"/>
  <rect x="186" y="34" width="124" height="18" rx="5" fill="#0B5CAD"/>
  <rect x="186" y="46" width="124" height="6" fill="#0B5CAD"/>
  <!-- Vector checkmark -->
  <circle cx="198" cy="43" r="4.4" fill="#FFFFFF" opacity="0.22"/>
  <path d="M 195.6 43.1 L 197.3 44.8 L 200.5 41.2" fill="none" stroke="#FFFFFF" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="206" y="45.6" class="sans" font-size="7.0" font-weight="700" fill="#FFFFFF">Metadata Crossing Wire</text>
  <text x="192" y="64" class="sans body-dark">• Task req &amp; repo name</text>
  <text x="192" y="77" class="sans body-dark">• Planned / touched globs</text>
  <text x="192" y="90" class="sans body-dark">• Workspace SHA-256</text>
  <text x="192" y="103" class="sans body-dark">• SHAs &amp; <tspan class="mono" font-size="6.5">contains</tspan> list</text>
  <text x="192" y="116" class="sans body-dark">• Diffstat + ≤16 sig lines</text>
  <text x="192" y="133" class="mono" font-size="7.1" font-weight="700" fill="#0B5CAD">HTTPS REST / SSE / WS</text>

  <!-- Never Sent / Never Held -->
  <rect x="186" y="154" width="124" height="90" rx="5" fill="#FDF1EE" stroke="#C84B31" stroke-width="0.9"/>
  <rect x="186" y="154" width="124" height="18" rx="5" fill="#C84B31"/>
  <rect x="186" y="166" width="124" height="6" fill="#C84B31"/>
  <!-- Vector X icon -->
  <circle cx="198" cy="163" r="4.4" fill="#FFFFFF" opacity="0.22"/>
  <path d="M 196 161 L 200 165 M 200 161 L 196 165" fill="none" stroke="#FFFFFF" stroke-width="1.25" stroke-linecap="round"/>
  <text x="206" y="165.6" class="sans" font-size="7.0" font-weight="700" fill="#FFFFFF">Never Sent / Held*</text>
  <path d="M 192.5 180.5 L 196 184 M 196 180.5 L 192.5 184" fill="none" stroke="#C84B31" stroke-width="1.2" stroke-linecap="round"/>
  <text x="200" y="184.5" class="sans body-no">No Git repo hosting</text>
  <path d="M 192.5 194.5 L 196 198 M 196 194.5 L 192.5 198" fill="none" stroke="#C84B31" stroke-width="1.2" stroke-linecap="round"/>
  <text x="200" y="198.5" class="sans body-no">No full source / patches</text>
  <path d="M 192.5 208.5 L 196 212 M 196 208.5 L 192.5 212" fill="none" stroke="#C84B31" stroke-width="1.2" stroke-linecap="round"/>
  <text x="200" y="212.5" class="sans body-no">No remote write tokens</text>
  <path d="M 192.5 222.5 L 196 226 M 196 222.5 L 192.5 226" fill="none" stroke="#C84B31" stroke-width="1.2" stroke-linecap="round"/>
  <text x="200" y="226.5" class="sans body-no">No shared filesystem</text>

  <!-- Conditional exception callout box -->
  <rect x="186" y="250" width="124" height="30" rx="4" fill="#FEF7EC" stroke="#D9822B" stroke-width="0.8" stroke-dasharray="2.5 2"/>
  <text x="192" y="261.5" class="sans" font-size="6.5" font-weight="700" fill="#92400E">*Optional (off by default):</text>
  <text x="192" y="273" class="sans" font-size="6.5" fill="#78350F">Accept / check add tests</text>

  <!-- ==================== PLANE 3: TANRAL CLOUD CONTROL PLANE ==================== -->
  <rect x="324" y="6" width="174" height="276" rx="6" fill="#F8FAFC" stroke="#0B5CAD" stroke-width="1"/>
  <rect x="324" y="6" width="174" height="21" rx="6" fill="#0B5CAD"/>
  <rect x="324" y="20" width="174" height="7" fill="#0B5CAD"/>
  <text x="331" y="19.5" class="sans zone-hdr-w">3. Tanral Cloud Control Plane</text>

  <!-- Contract Gateway -->
  <rect x="331" y="34" width="160" height="35" rx="5" fill="#FFFFFF" stroke="#5B9BD5" stroke-width="0.85"/>
  <text x="338" y="46.5" class="sans card-hdr">Contract Gateway</text>
  <text x="338" y="57.5" class="sans body">OpenAPI 3.1 (21 ops) · Idempotent</text>
  <text x="338" y="65.5" class="mono" font-size="6.5" fill="#0B5CAD">@tanral/contracts</text>

  <!-- Coordination Core -->
  <rect x="331" y="79" width="160" height="108" rx="5" fill="#FFFFFF" stroke="#0B5CAD" stroke-width="0.95"/>
  <text x="338" y="91.5" class="sans card-hdr">Coordination Core</text>
  <text x="338" y="102" class="sans body">Rules + Decision verdict · <tspan class="mono" font-size="6.5">rev</tspan></text>

  <!-- Mechanism 1 -->
  <rect x="337" y="108" width="148" height="22" rx="3.5" fill="#EBF3FB" stroke="#93C5FD" stroke-width="0.7"/>
  <circle cx="346" cy="119" r="5" fill="#0B5CAD"/>
  <text x="346" y="121.3" text-anchor="middle" class="sans" font-size="6.6" font-weight="700" fill="#FFFFFF">1</text>
  <text x="355" y="117.5" class="sans" font-size="6.7" font-weight="700" fill="#0B5CAD">Overlap Queueing</text>
  <text x="355" y="126.5" class="mono" font-size="6.5" fill="#334155">start_wait / wait_need</text>

  <!-- Mechanism 2 -->
  <rect x="337" y="134" width="148" height="22" rx="3.5" fill="#ECF8F5" stroke="#6EE7B7" stroke-width="0.7"/>
  <circle cx="346" cy="145" r="5" fill="#0D7C66"/>
  <text x="346" y="147.3" text-anchor="middle" class="sans" font-size="6.6" font-weight="700" fill="#FFFFFF">2</text>
  <text x="355" y="143.5" class="sans" font-size="6.7" font-weight="700" fill="#065F46">Fail-Open Admission</text>
  <text x="355" y="152.5" class="sans" font-size="6.5" fill="#334155">Warn; add paths to handoff</text>

  <!-- Mechanism 3 -->
  <rect x="337" y="160" width="148" height="22" rx="3.5" fill="#F1F5F9" stroke="#CBD5E1" stroke-width="0.7"/>
  <circle cx="346" cy="171" r="5" fill="#334155"/>
  <text x="346" y="173.3" text-anchor="middle" class="sans" font-size="6.6" font-weight="700" fill="#FFFFFF">3</text>
  <text x="355" y="169.5" class="sans" font-size="6.7" font-weight="700" fill="#1E293B">Converge &amp; Leases</text>
  <text x="355" y="178.5" class="sans" font-size="6.5" fill="#334155"><tspan class="mono">contains</tspan> · Leases (TLA+)</text>

  <!-- Gateway -> Core arrow -->
  <line x1="411" y1="69" x2="411" y2="77" stroke="#0B5CAD" stroke-width="1.2" marker-end="url(#arr-b)"/>

  <!-- Bottom 2 modules: Decision Engine + Tanral Cloud Spec -->
  <rect x="331" y="200" width="84" height="76" rx="5" fill="#FEF7EC" stroke="#D9822B" stroke-width="0.9"/>
  <text x="336" y="212.5" class="sans" font-size="7.1" font-weight="700" fill="#92400E">Decision Engine</text>
  <text x="336" y="224" class="sans" font-size="6.5" fill="#78350F">Server model call</text>
  <text x="336" y="234" class="sans" font-size="6.5" fill="#78350F">(vendor private)</text>
  <text x="336" y="246.5" class="mono" font-size="6.5" fill="#92400E">repo, req_A/B</text>
  <text x="336" y="259" class="sans" font-size="6.5" font-weight="700" fill="#B45309">Timeout→Open</text>
  <text x="336" y="270" class="sans note">No repo/patch</text>

  <rect x="419" y="200" width="72" height="76" rx="5" fill="#ECF8F5" stroke="#0D7C66" stroke-width="0.9"/>
  <text x="424" y="212.5" class="sans" font-size="6.9" font-weight="700" fill="#065F46">Tanral</text>
  <text x="424" y="222" class="sans" font-size="6.9" font-weight="700" fill="#065F46">Cloud Spec</text>
  <text x="424" y="234.5" class="sans" font-size="6.5" fill="#065F46">Decisions,</text>
  <text x="424" y="244.5" class="sans" font-size="6.5" fill="#065F46">contracts &amp;</text>
  <text x="424" y="254.5" class="sans" font-size="6.5" fill="#065F46">impact graph</text>
  <text x="424" y="269" class="sans note">(Fig. 10 bench)</text>

  <!-- Core <-> Bottom 2 arrows -->
  <line x1="373" y1="188" x2="373" y2="198" stroke="#B45309" stroke-width="1.2" marker-start="url(#arr-a)" marker-end="url(#arr-a)"/>
  <line x1="455" y1="188" x2="455" y2="198" stroke="#0D7C66" stroke-width="1.2" marker-start="url(#arr-t)" marker-end="url(#arr-t)"/>

  <!-- Cross-boundary arrows drawn on top so both arrowheads are crisp -->
  <path d="M 162 157 L 174 157 L 174 88 L 185 88" fill="none" stroke="#0B5CAD" stroke-width="1.35" marker-start="url(#arr-b)" marker-end="url(#arr-b)"/>
  <path d="M 311 52 L 330 52" fill="none" stroke="#0B5CAD" stroke-width="1.35" marker-start="url(#arr-b)" marker-end="url(#arr-b)"/>
</svg>
'''

# =============================================================================
# FIGURE 2: Stacked Full-Width (a) Protocol Sequence + (b) TLA+ 6-State Trace
# Native 504 x 424 pt (7.00 x 5.89 in) — ALL fonts >= 6.5 pt, zero overlaps
# =============================================================================
FIG2_SVG = r'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="504pt" height="424pt" viewBox="0 0 504 424">
  <defs>
    <style>
      .sans { font-family: "Liberation Sans", Helvetica, Arial, sans-serif; }
      .mono { font-family: "Liberation Mono", "DejaVu Sans Mono", monospace; }
      .ptitle { font-size: 8.5px; font-weight: 700; fill: #0F172A; }
      .lane { font-size: 7.5px; font-weight: 700; fill: #FFFFFF; }
      .msg { font-size: 6.7px; fill: #0F172A; }
      .msg-b { font-size: 6.7px; font-weight: 700; fill: #0B5CAD; }
      .msg-a { font-size: 6.7px; font-weight: 700; fill: #92400E; }
      .msg-g { font-size: 6.7px; font-weight: 700; fill: #065F46; }
      .msg-r { font-size: 6.6px; font-weight: 700; fill: #991B1B; }
      .band { font-size: 6.6px; font-weight: 700; }
      .st-h { font-size: 6.9px; font-weight: 700; fill: #0F172A; }
      .st-b { font-size: 6.5px; fill: #334155; }
      .tr-lbl { font-size: 6.5px; font-weight: 700; }
    </style>
    <marker id="a-s" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto">
      <path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#334155"/>
    </marker>
    <marker id="a-b" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto">
      <path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#0B5CAD"/>
    </marker>
    <marker id="a-a" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto">
      <path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#B45309"/>
    </marker>
    <marker id="a-t" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto">
      <path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#0D7C66"/>
    </marker>
    <marker id="a-r" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto">
      <path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#C84B31"/>
    </marker>
  </defs>

  <rect x="0" y="0" width="504" height="424" fill="#FFFFFF"/>

  <!-- ==================== PANEL (a): FULL-WIDTH PROTOCOL SEQUENCE ==================== -->
  <text x="6" y="13" class="sans ptitle">(a) Two-Stage Queueing Handoff &amp; Unidirectional Convergence</text>
  <rect x="6" y="19" width="492" height="278" rx="6" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="0.9"/>

  <!-- Phase shading bands -->
  <rect x="10" y="48" width="484" height="75" rx="4" fill="#FEF7EC" opacity="0.72"/>
  <rect x="10" y="127" width="484" height="64" rx="4" fill="#EBF3FB" opacity="0.72"/>
  <rect x="10" y="195" width="484" height="98" rx="4" fill="#ECF8F5" opacity="0.72"/>

  <!-- Left stage labels -->
  <text x="15" y="61" class="sans band" fill="#92400E">STAGE 1</text>
  <text x="15" y="70" class="sans" font-size="6.5" fill="#92400E">Pre-Plan</text>
  <text x="15" y="140" class="sans band" fill="#0B5CAD">STAGE 2</text>
  <text x="15" y="149" class="sans" font-size="6.5" fill="#0B5CAD">Overlap</text>
  <text x="15" y="158" class="sans" font-size="6.5" fill="#0B5CAD">Queue</text>
  <text x="15" y="208" class="sans band" fill="#065F46">Handoff</text>
  <text x="15" y="217" class="sans band" fill="#065F46">&amp; Converge</text>

  <!-- Swimlane headers (lifelines at x=98, 258, 412 -> wide 160pt & 154pt spans!) -->
  <rect x="54" y="25" width="88" height="19" rx="4" fill="#334155"/>
  <text x="98" y="37.2" text-anchor="middle" class="sans lane">Leader (T-1)</text>
  <rect x="196" y="25" width="124" height="19" rx="4" fill="#0B5CAD"/>
  <text x="258" y="37.2" text-anchor="middle" class="sans lane">Tanral Control Plane</text>
  <rect x="364" y="25" width="96" height="19" rx="4" fill="#334155"/>
  <text x="412" y="37.2" text-anchor="middle" class="sans lane">Follower (T-2)</text>

  <!-- Lifelines -->
  <line x1="98" y1="44" x2="98" y2="291" stroke="#94A3B8" stroke-width="0.95" stroke-dasharray="3 2.5"/>
  <line x1="258" y1="44" x2="258" y2="291" stroke="#5B9BD5" stroke-width="1.05" stroke-dasharray="3 2.5"/>
  <line x1="412" y1="44" x2="412" y2="291" stroke="#94A3B8" stroke-width="0.95" stroke-dasharray="3 2.5"/>

  <!-- Follower waiting bar on T-2 lifeline + right-side callout -->
  <rect x="408" y="76" width="8" height="39" rx="2" fill="#D9822B" opacity="0.88"/>
  <rect x="408" y="146" width="8" height="47" rx="2" fill="#0B5CAD" opacity="0.88"/>
  <line x1="421" y1="76" x2="426" y2="76" stroke="#0B5CAD" stroke-width="0.9"/>
  <line x1="426" y1="76" x2="426" y2="193" stroke="#0B5CAD" stroke-width="0.9"/>
  <line x1="421" y1="193" x2="426" y2="193" stroke="#0B5CAD" stroke-width="0.9"/>
  <rect x="430" y="110" width="60" height="48" rx="4" fill="#FFFFFF" stroke="#0B5CAD" stroke-width="0.8"/>
  <text x="460" y="122" text-anchor="middle" class="sans" font-size="7.5" font-weight="700" fill="#0B5CAD">97.6%</text>
  <text x="460" y="132" text-anchor="middle" class="sans" font-size="6.5" fill="#334155">median</text>
  <text x="460" y="141.5" text-anchor="middle" class="sans" font-size="6.5" fill="#334155">per-pair wait</text>
  <text x="460" y="151.5" text-anchor="middle" class="sans" font-size="6.5" fill="#64748B">(N=30)</text>

  <!-- Stage 1 messages (generous vertical spacing, zero collisions!) -->
  <line x1="98" y1="60" x2="254" y2="60" stroke="#334155" stroke-width="1.1" marker-end="url(#a-s)"/>
  <text x="176" y="57" text-anchor="middle" class="mono msg">task_start(req_A) → GO</text>

  <line x1="412" y1="70" x2="262" y2="70" stroke="#334155" stroke-width="1.1" marker-end="url(#a-s)"/>
  <text x="337" y="67" text-anchor="middle" class="mono msg">task_start(req_B)</text>

  <line x1="258" y1="82" x2="404" y2="82" stroke="#B45309" stroke-width="1.1" stroke-dasharray="3 1.5" marker-end="url(#a-a)"/>
  <text x="331" y="79" text-anchor="middle" class="mono msg-a">start_wait (30/30)</text>

  <!-- Async Decision Engine / project_revision recheck note cleanly positioned at y=88..100 -->
  <rect x="190" y="87" width="136" height="12.5" rx="2.5" fill="#FFFFFF" stroke="#E6A85C" stroke-width="0.65"/>
  <text x="258" y="95.7" text-anchor="middle" class="sans" font-size="6.5" fill="#92400E">Decision Engine · rev recheck</text>

  <line x1="98" y1="111" x2="254" y2="111" stroke="#334155" stroke-width="1.1" marker-end="url(#a-s)"/>
  <text x="176" y="108" text-anchor="middle" class="mono msg">task_plan(paths_A)</text>

  <line x1="258" y1="114" x2="404" y2="114" stroke="#0B5CAD" stroke-width="1.1" marker-end="url(#a-b)"/>
  <text x="331" y="121.8" text-anchor="middle" class="sans" font-size="6.5" font-weight="700" fill="#0B5CAD">start_released (paths_A + req_A)</text>

  <!-- Stage 2 messages -->
  <line x1="412" y1="139" x2="262" y2="139" stroke="#334155" stroke-width="1.1" marker-end="url(#a-s)"/>
  <text x="337" y="136" text-anchor="middle" class="mono msg">task_plan(paths_B)</text>

  <line x1="258" y1="150" x2="404" y2="150" stroke="#0B5CAD" stroke-width="1.1" stroke-dasharray="3 1.5" marker-end="url(#a-b)"/>
  <text x="331" y="147" text-anchor="middle" class="mono msg-b">wait_need (29/30)</text>

  <line x1="408" y1="162" x2="262" y2="162" stroke="#0B5CAD" stroke-width="1.05" marker-end="url(#a-b)"/>
  <text x="335" y="159" text-anchor="middle" class="mono msg">task_wait (event subscribe)</text>

  <!-- Leader fail-open note -->
  <rect x="56" y="151" width="166" height="22" rx="3.5" fill="#FFFFFF" stroke="#0D7C66" stroke-width="0.8"/>
  <text x="139" y="160.5" text-anchor="middle" class="sans" font-size="6.6" font-weight="700" fill="#065F46">Fail-Open: undeclared paths allowed</text>
  <text x="139" y="170" text-anchor="middle" class="sans" font-size="6.5" fill="#334155">Warn; add touched paths to handoff</text>

  <line x1="98" y1="186" x2="254" y2="186" stroke="#0B5CAD" stroke-width="1.2" marker-end="url(#a-b)"/>
  <text x="176" y="183" text-anchor="middle" class="mono msg-b">task_done(sha_A, summary)</text>

  <!-- Handoff & Converge -->
  <line x1="258" y1="205" x2="408" y2="205" stroke="#0D7C66" stroke-width="1.2" marker-end="url(#a-t)"/>
  <text x="333" y="202" text-anchor="middle" class="mono msg-g">wait_released (event wakeup)</text>

  <rect x="336" y="210" width="150" height="13" rx="3" fill="#FFFFFF" stroke="#0D7C66" stroke-width="0.75"/>
  <text x="411" y="219" text-anchor="middle" class="sans" font-size="6.5" font-weight="700" fill="#065F46">T-2 pulls sha_A via local Git</text>

  <line x1="412" y1="234" x2="262" y2="234" stroke="#0D7C66" stroke-width="1.2" marker-end="url(#a-t)"/>
  <text x="337" y="231" text-anchor="middle" class="mono msg-g">task_done(sha_B, contains)</text>

  <!-- Explicit UML alt box for 409 PULL_FIRST (tall enough so zero label/arrow overlap!) -->
  <rect x="251" y="239" width="236" height="30" rx="3" fill="#FDF1EE" stroke="#C84B31" stroke-width="0.8" stroke-dasharray="3 1.5"/>
  <rect x="251" y="239" width="84" height="11" rx="2" fill="#C84B31"/>
  <text x="293" y="246.8" text-anchor="middle" class="sans" font-size="6.5" font-weight="700" fill="#FFFFFF">alt [missing sha_A]</text>
  <text x="342" y="259" text-anchor="middle" class="mono msg-r">409 PULL_FIRST (1/30) → pull &amp; retry</text>
  <line x1="258" y1="264" x2="408" y2="264" stroke="#C84B31" stroke-width="1.1" stroke-dasharray="2.5 1.5" marker-end="url(#a-r)"/>

  <!-- Normal convergence branch strictly within 98..258 span -->
  <line x1="258" y1="262" x2="102" y2="262" stroke="#0D7C66" stroke-width="1.2" marker-end="url(#a-t)"/>
  <text x="178" y="259" text-anchor="middle" class="mono msg-g">converge_released</text>

  <line x1="98" y1="280" x2="254" y2="280" stroke="#0D7C66" stroke-width="1.2" marker-end="url(#a-t)"/>
  <text x="176" y="276.8" text-anchor="middle" class="sans" font-size="6.5" font-weight="700" fill="#065F46">T-1 fast-forward &amp; task_done → converged (28/30)</text>

  <!-- ==================== PANEL (b): HORIZONTAL TLA+ 6-STATE COUNTEREXAMPLE ==================== -->
  <text x="6" y="312" class="sans ptitle">(b) TLA+ 6-State Crash-Resume Counterexample (StrongConvergenceCounterexample.cfg)</text>
  <rect x="6" y="318" width="492" height="101" rx="6" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="0.9"/>

  <!-- Wide 42pt gaps between 132pt boxes so transition labels never touch borders! -->
  <!-- S0 (12..144) -->
  <rect x="12" y="326" width="132" height="32" rx="4.5" fill="#FFFFFF" stroke="#64748B" stroke-width="0.9"/>
  <text x="18" y="337.5" class="mono st-h">S0: Init</text>
  <text x="18" y="350" class="mono st-b">A: active(0) | B: wait(0)</text>

  <!-- 1: Crash (144..186) -->
  <line x1="145" y1="342" x2="183" y2="342" stroke="#C84B31" stroke-width="1.2" marker-end="url(#a-r)"/>
  <text x="165" y="337.5" text-anchor="middle" class="sans tr-lbl" fill="#C84B31">1. Crash</text>

  <!-- S1 (186..318) -->
  <rect x="186" y="326" width="132" height="32" rx="4.5" fill="#FDF1EE" stroke="#C84B31" stroke-width="0.95"/>
  <text x="192" y="337.5" class="mono st-h" fill="#991B1B">S1: Leader Crashed</text>
  <text x="192" y="350" class="mono st-b">A: crashed | B: waiting</text>

  <!-- 2: Expire (318..360) -->
  <line x1="319" y1="342" x2="357" y2="342" stroke="#B45309" stroke-width="1.2" marker-end="url(#a-a)"/>
  <text x="339" y="337.5" text-anchor="middle" class="sans tr-lbl" fill="#92400E">2. Expire</text>

  <!-- S2 (360..492) -->
  <rect x="360" y="326" width="132" height="32" rx="4.5" fill="#FEF7EC" stroke="#D9822B" stroke-width="0.95"/>
  <text x="366" y="337.5" class="mono st-h" fill="#92400E">S2: Lease Expired</text>
  <text x="366" y="350" class="mono st-b">A: expired | B: released</text>

  <!-- Connector S2 -> S3 -->
  <path d="M 426 358 L 426 364 L 78 364 L 78 370" fill="none" stroke="#0D7C66" stroke-width="1.15" marker-end="url(#a-t)"/>
  <rect x="200" y="359.5" width="104" height="10" rx="2" fill="#F8FAFC"/>
  <text x="252" y="367" text-anchor="middle" class="sans tr-lbl" fill="#065F46">3. FinishDownstreamB</text>

  <!-- S3 (12..144) -->
  <rect x="12" y="372" width="132" height="40" rx="4.5" fill="#ECF8F5" stroke="#0D7C66" stroke-width="0.9"/>
  <text x="18" y="383.5" class="mono st-h" fill="#065F46">S3: Follower Delivers</text>
  <text x="18" y="395.5" class="mono st-b">B: done, head[B]=1</text>
  <text x="18" y="406.5" class="mono st-b">publishedHead = 1</text>

  <!-- 4: Resume (144..186) -->
  <line x1="145" y1="392" x2="183" y2="392" stroke="#0B5CAD" stroke-width="1.2" marker-end="url(#a-b)"/>
  <text x="165" y="387.5" text-anchor="middle" class="sans tr-lbl" fill="#0B5CAD">4. Resume</text>

  <!-- S4 (186..318) -->
  <rect x="186" y="372" width="132" height="40" rx="4.5" fill="#EBF3FB" stroke="#0B5CAD" stroke-width="0.9"/>
  <text x="192" y="383.5" class="mono st-h" fill="#0B5CAD">S4: Leader Resumed</text>
  <text x="192" y="395.5" class="mono st-b">A: active, resumes[A]=1</text>
  <text x="192" y="406.5" class="mono st-b">B: done (head[B]=1)</text>

  <!-- 5: FinishA (318..360) -->
  <line x1="319" y1="392" x2="357" y2="392" stroke="#C84B31" stroke-width="1.2" marker-end="url(#a-r)"/>
  <text x="339" y="387.5" text-anchor="middle" class="sans tr-lbl" fill="#C84B31">5. FinishA</text>

  <!-- S5: Violation (360..492) -->
  <rect x="360" y="372" width="132" height="40" rx="4.5" fill="#FDF1EE" stroke="#C84B31" stroke-width="1.2"/>
  <rect x="360" y="372" width="132" height="14" rx="4" fill="#C84B31"/>
  <rect x="360" y="381" width="132" height="5" fill="#C84B31"/>
  <text x="426" y="381.6" text-anchor="middle" class="sans" font-size="6.5" font-weight="700" fill="#FFFFFF">S5: StrongConvergence VIOLATED</text>
  <text x="366" y="396.5" class="mono" font-size="6.6" font-weight="700" fill="#991B1B">head[A]=2 ≠ head[B]=1</text>
  <text x="366" y="407" class="sans" font-size="6.5" fill="#334155">Both done; HEADs still differ</text>
</svg>
'''

if __name__ == "__main__":
    render_svg("fig1_architecture", FIG1_SVG)
    render_svg("fig2_protocol_tla", FIG2_SVG)

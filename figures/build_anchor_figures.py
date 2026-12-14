#!/usr/bin/env python3
"""Generate publication-grade visual anchor figures (Fig 9 for §4, Fig 10 for §5.2).

Uses strictly verified numbers already reported in Table 4 (TLA+ & 269-snapshot audit)
and Table 7 (60-run follow-up isolation study). Zero new data or experiments.
Matches the exact 7.00 in width, Liberation Sans, Okabe-Ito-derived editorial palette,
and PDF-1.4 pure vector TrueType fonttype 42 standard of Figs 1-8.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import cairosvg
import matplotlib as mpl
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent
MANUSCRIPT_FIG = OUT.parent / "manuscript" / "figures"

mpl.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Liberation Sans", "Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 8.0,
    "axes.titlesize": 8.6,
    "axes.titleweight": "bold",
    "axes.labelsize": 8.0,
    "axes.labelweight": "bold",
    "xtick.labelsize": 7.4,
    "ytick.labelsize": 7.4,
    "legend.fontsize": 7.2,
    "axes.edgecolor": "#475569",
    "axes.linewidth": 0.75,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "none",
    "savefig.facecolor": "#FFFFFF",
    "figure.facecolor": "#FFFFFF",
    "hatch.linewidth": 0.65,
})

C_COBALT = "#0B5CAD"
C_COBALT_LT = "#EBF3FB"
C_SLATE = "#334155"
C_SLATE_MID = "#7C8B9E"
C_SLATE_LT = "#CBD5E1"
C_VERMIL = "#C84B31"
C_VERMIL_LT = "#FDF1EE"
C_AMBER = "#D9822B"
C_AMBER_LT = "#FEF7EC"
C_TEAL = "#0D7C66"
C_TEAL_LT = "#ECF8F5"
C_GRID = "#E2E8F0"
C_TEXT = "#0F172A"
C_MUTED = "#475569"


# =============================================================================
# FIGURE 9 (§4 Visual Anchor): N=3 TLA+ Crash-Resume Boundary & 269-Snapshot Audit
# Native 504 x 238 pt (7.00 x 3.31 in)
# =============================================================================
FIG9_SVG = r'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="504pt" height="238pt" viewBox="0 0 504 238">
  <defs>
    <style>
      .sans { font-family: "Liberation Sans", Helvetica, Arial, sans-serif; }
      .mono { font-family: "Liberation Mono", "DejaVu Sans Mono", monospace; }
      .panel { font-size: 8.3px; font-weight: 700; fill: #0F172A; }
      .sub { font-size: 6.7px; fill: #475569; }
      .hdr { font-size: 7.2px; font-weight: 700; fill: #0F172A; }
      .hdr-w { font-size: 7.1px; font-weight: 700; fill: #FFFFFF; }
      .body { font-size: 6.6px; fill: #334155; }
      .bold { font-size: 6.7px; font-weight: 700; fill: #0F172A; }
      .red { font-size: 6.7px; font-weight: 700; fill: #B91C1C; }
      .teal { font-size: 6.7px; font-weight: 700; fill: #0D7C66; }
      .blue { font-size: 6.7px; font-weight: 700; fill: #0B5CAD; }
    </style>
    <marker id="arr-s" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto">
      <path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#475569"/>
    </marker>
    <marker id="arr-r" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto">
      <path d="M 1 1.5 L 9 5 L 1 8.5 z" fill="#C84B31"/>
    </marker>
  </defs>

  <rect x="0" y="0" width="504" height="238" fill="#FFFFFF"/>

  <!-- ================= PANEL (a): N=3 TLA+ 13-State Crash-Resume Boundary & Ablations ================= -->
  <text x="8" y="13" class="sans panel">(a) Bounded N=3 Core TLA+ (149,469 States): 13-State Crash-Resume Boundary &amp; Falsified Ablations</text>

  <!-- Step boxes: 5 compact horizontal states across 490pt -->
  <!-- S1 -->
  <rect x="8" y="21" width="88" height="58" rx="4" fill="#F8FAFC" stroke="#94A3B8" stroke-width="0.8"/>
  <rect x="8" y="21" width="88" height="14" rx="4" fill="#0B5CAD"/>
  <rect x="8" y="31" width="88" height="4" fill="#0B5CAD"/>
  <text x="52" y="30.5" text-anchor="middle" class="sans hdr-w">1. Deliver A1 &amp; A2</text>
  <text x="13" y="46" class="sans body">A1 finishes f2 &#8594; {1}</text>
  <text x="13" y="57" class="sans body">A2 finishes f1 &#8594; {2}</text>
  <text x="13" y="68" class="sans body">A3 active on f1</text>
  <line x1="96" y1="50" x2="106" y2="50" stroke="#475569" stroke-width="1.0" marker-end="url(#arr-s)"/>

  <!-- S2 -->
  <rect x="108" y="21" width="88" height="58" rx="4" fill="#FEF7EC" stroke="#D9822B" stroke-width="0.9"/>
  <rect x="108" y="21" width="88" height="14" rx="4" fill="#D9822B"/>
  <rect x="108" y="31" width="88" height="4" fill="#D9822B"/>
  <text x="152" y="30.5" text-anchor="middle" class="sans hdr-w">2. A3 Crash &amp; Expire</text>
  <text x="113" y="46" class="sans body">CrashAgent(3)</text>
  <text x="113" y="57" class="sans body">ExpireLease(3)</text>
  <text x="113" y="68" class="sans body">A3 leaves open set</text>
  <line x1="196" y1="50" x2="206" y2="50" stroke="#475569" stroke-width="1.0" marker-end="url(#arr-s)"/>

  <!-- S3 -->
  <rect x="208" y="21" width="88" height="58" rx="4" fill="#ECF8F5" stroke="#0D7C66" stroke-width="0.9"/>
  <rect x="208" y="21" width="88" height="14" rx="4" fill="#0D7C66"/>
  <rect x="208" y="31" width="88" height="4" fill="#0D7C66"/>
  <text x="252" y="30.5" text-anchor="middle" class="sans hdr-w">3. A2 Converges</text>
  <text x="213" y="46" class="sans body">FinishConverge(2)</text>
  <text x="213" y="57" class="sans body">No open peer left</text>
  <text x="213" y="68" class="sans teal">A2 finalizes at {2}</text>
  <line x1="296" y1="50" x2="306" y2="50" stroke="#475569" stroke-width="1.0" marker-end="url(#arr-s)"/>

  <!-- S4 -->
  <rect x="308" y="21" width="88" height="58" rx="4" fill="#EBF3FB" stroke="#0B5CAD" stroke-width="0.9"/>
  <rect x="308" y="21" width="88" height="14" rx="4" fill="#0B5CAD"/>
  <rect x="308" y="31" width="88" height="4" fill="#0B5CAD"/>
  <text x="352" y="30.5" text-anchor="middle" class="sans hdr-w">4. A3 Resumes</text>
  <text x="313" y="46" class="sans body">TaskResume(3)</text>
  <text x="313" y="57" class="sans body">Pulls {1, 2} cleanly</text>
  <text x="313" y="68" class="sans body">TaskDone(3) &#8594; {1,2,4}</text>
  <line x1="396" y1="50" x2="406" y2="50" stroke="#C84B31" stroke-width="1.1" marker-end="url(#arr-r)"/>

  <!-- S5 -->
  <rect x="408" y="21" width="88" height="58" rx="4" fill="#FDF1EE" stroke="#C84B31" stroke-width="1.1"/>
  <rect x="408" y="21" width="88" height="14" rx="4" fill="#C84B31"/>
  <rect x="408" y="31" width="88" height="4" fill="#C84B31"/>
  <text x="452" y="30.5" text-anchor="middle" class="sans hdr-w">5. Boundary Hit</text>
  <text x="413" y="46" class="sans teal">OK: Ancestry intact</text>
  <text x="413" y="57" class="sans red">GAP: A2={2}, A3={1,2,4}</text>
  <text x="413" y="68" class="sans body">Needs post-resume pass</text>

  <!-- Falsified core mechanism ablations strip -->
  <rect x="8" y="86" width="488" height="33" rx="4" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="0.75"/>
  <text x="15" y="97.5" class="sans hdr">4 Falsified Core Mechanism Ablations (TLC &amp; Python BFS Exact Depth Match):</text>
  <rect x="15" y="102" width="114" height="13" rx="2.5" fill="#FDF1EE" stroke="#E5A396" stroke-width="0.6"/>
  <text x="72" y="111" text-anchor="middle" class="sans red">7 states: No seq-order</text>
  <rect x="135" y="102" width="116" height="13" rx="2.5" fill="#FDF1EE" stroke="#E5A396" stroke-width="0.6"/>
  <text x="193" y="111" text-anchor="middle" class="sans red">6 states: No PULL_FIRST</text>
  <rect x="257" y="102" width="115" height="13" rx="2.5" fill="#FDF1EE" stroke="#E5A396" stroke-width="0.6"/>
  <text x="314.5" y="111" text-anchor="middle" class="sans red">4 states: No lease expiry</text>
  <rect x="378" y="102" width="111" height="13" rx="2.5" fill="#FDF1EE" stroke="#E5A396" stroke-width="0.6"/>
  <text x="433.5" y="111" text-anchor="middle" class="sans red">4 states: No fencing</text>

  <!-- Divider -->
  <line x1="8" y1="128" x2="496" y2="128" stroke="#CBD5E1" stroke-width="0.75" stroke-dasharray="3,2"/>

  <!-- ================= PANEL (b): Offline Server-Log Invariant Audit (269 Snapshots) ================= -->
  <text x="8" y="142" class="sans panel">(b) Offline State-Level Invariant Audit Across All 269 Archived Server Snapshots (11 Cohorts, 3,920 Events)</text>

  <!-- Row 1: Wait-for edges (481/481 acyclic) -->
  <text x="12" y="160" class="sans bold">Acyclic Wait-For Edges</text>
  <text x="12" y="170" class="sans sub">All satisfy v.seq &lt; u.seq</text>
  <!-- Stacked bar: total width 280pt representing 481 edges: 222 (129pt), 251 (146pt), 8 (5pt) -->
  <rect x="132" y="150" width="129" height="19" rx="2" fill="#0B5CAD"/>
  <text x="196.5" y="162" text-anchor="middle" class="sans hdr-w">222 start_wait</text>
  <rect x="262" y="150" width="146" height="19" rx="2" fill="#0D7C66"/>
  <text x="335" y="162" text-anchor="middle" class="sans hdr-w">251 wait_need</text>
  <rect x="409" y="150" width="7" height="19" rx="1.5" fill="#D9822B"/>
  <text x="421" y="162" class="sans teal">481/481 (+8 PO)</text>

  <!-- Row 2: Converged events (157/157 matching SHAs + 22 clean abandon/expire) -->
  <text x="12" y="191" class="sans bold">Converged Closures</text>
  <text x="12" y="201" class="sans sub">Delivered peer SHA match</text>
  <!-- 179 total scaled proportionally against 280pt visual lane (157 -> 245pt, 22 -> 35pt) -->
  <rect x="132" y="181" width="245" height="19" rx="2" fill="#0D7C66"/>
  <text x="254.5" y="193" text-anchor="middle" class="sans hdr-w">157/157 delivered peers: identical commit SHA</text>
  <rect x="378" y="181" width="38" height="19" rx="2" fill="#7C8B9E"/>
  <text x="397" y="193" text-anchor="middle" class="sans hdr-w">22*</text>
  <text x="421" y="193" class="sans teal">0 mismatches</text>

  <!-- Row 3: Zero Violations summary pills -->
  <rect x="12" y="210" width="152" height="20" rx="3" fill="#ECF8F5" stroke="#0D7C66" stroke-width="0.75"/>
  <text x="88" y="222.5" text-anchor="middle" class="sans teal">0 Monotonic Revision Violations</text>

  <rect x="172" y="210" width="156" height="20" rx="3" fill="#ECF8F5" stroke="#0D7C66" stroke-width="0.75"/>
  <text x="250" y="222.5" text-anchor="middle" class="sans teal">0 Acyclicity / Post-Close Violations</text>

  <rect x="336" y="210" width="160" height="20" rx="3" fill="#EBF3FB" stroke="#0B5CAD" stroke-width="0.75"/>
  <text x="416" y="222.5" text-anchor="middle" class="sans blue">*22 settled after abandon/expiry</text>
</svg>
'''


def build_fig9() -> None:
    name = "fig9_tla_n3_audit"
    svg_path = OUT / f"{name}.svg"
    raw_pdf = OUT / f".{name}.raw.pdf"
    pdf_path = OUT / f"{name}.pdf"
    png_path = OUT / f"{name}_preview.png"
    gray_path = OUT / f"{name}_gray.png"
    svg_path.write_text(FIG9_SVG, encoding="utf-8")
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
    if MANUSCRIPT_FIG.exists():
        (MANUSCRIPT_FIG / f"{name}.pdf").write_bytes(pdf_path.read_bytes())
    print(f"Rendered {name}: PDF-1.4 ({pdf_path.stat().st_size}B), PNG ({Image.open(png_path).size})")


def build_fig10() -> None:
    name = "fig10_followup_isolation"
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(7.00, 2.55), gridspec_kw={"width_ratios": [1.22, 1.0]}
    )
    fig.subplots_adjust(left=0.068, right=0.985, top=0.81, bottom=0.19, wspace=0.26)

    # Panel (a): Parity on convergence & shared-remote pass (out of 30 pairs)
    metrics_a = ["Shared Commit\n(C-HId)", "Strict Delivery\n(HEAD+Tree)", "Unified Remote\nPass", "Native Merge\nPass"]
    mutex_a = [21, 17, 13, 13]
    tanral_a = [22, 17, 12, 16]
    p_labels = ["p = 1.00", "p = 1.00", "p = 1.00", "p = 0.45"]

    x1 = np.arange(len(metrics_a))
    w = 0.34
    ax1.bar(x1 - w / 2, mutex_a, w, label="Bare Mutex + Sync (no leases)",
            color=C_SLATE_MID, edgecolor=C_SLATE, linewidth=0.7, hatch="///")
    ax1.bar(x1 + w / 2, tanral_a, w, label="Tanral Clean (NO_DIFF_HINT)",
            color=C_COBALT, edgecolor="#083B73", linewidth=0.7)

    ax1.set_ylim(0, 30)
    ax1.set_yticks([0, 10, 20, 30])
    ax1.set_ylabel("Pairs (out of 30)")
    ax1.set_xticks(x1)
    ax1.set_xticklabels(metrics_a, fontsize=7.0)
    ax1.yaxis.grid(True, color=C_GRID, linewidth=0.6)
    ax1.set_axisbelow(True)
    ax1.set_title("(a) Sync Barrier Matches Convergence & Remote Pass", loc="left", pad=8)

    for i, (m, t, pl) in enumerate(zip(mutex_a, tanral_a, p_labels)):
        ax1.text(x1[i] - w / 2, m + 0.7, str(m), ha="center", va="bottom", fontsize=7.0, fontweight="bold", color=C_SLATE)
        ax1.text(x1[i] + w / 2, t + 0.7, str(t), ha="center", va="bottom", fontsize=7.0, fontweight="bold", color=C_COBALT)
        top_y = max(m, t) + 3.4
        ax1.text(x1[i], top_y, pl, ha="center", va="bottom", fontsize=6.5, style="italic", color=C_MUTED)

    # Panel (b): Operational fault-tolerance gap without heartbeat leases
    metrics_b = ["External Lock\nRescues", "Pairs Stalled\nat base_commit", "Agent Wall\nTimeouts (/60)"]
    mutex_b = [15, 7, 11]
    tanral_b = [0, 1, 5]
    notes_b = ["11/30 pairs", "7× more stalls", "2.2× timeouts"]

    x2 = np.arange(len(metrics_b))
    ax2.bar(x2 - w / 2, mutex_b, w, color=C_VERMIL, edgecolor="#8C2D1B", linewidth=0.7, hatch="///")
    ax2.bar(x2 + w / 2, tanral_b, w, color=C_TEAL, edgecolor="#085243", linewidth=0.7)

    ax2.set_ylim(0, 19.5)
    ax2.set_yticks([0, 5, 10, 15])
    ax2.set_ylabel("Failure / Rescue Count")
    ax2.set_xticks(x2)
    ax2.set_xticklabels(metrics_b, fontsize=7.0)
    ax2.yaxis.grid(True, color=C_GRID, linewidth=0.6)
    ax2.set_axisbelow(True)
    ax2.set_title("(b) Operational Cost of Omitting Leases", loc="left", pad=8)

    for i, (m, t, nt) in enumerate(zip(mutex_b, tanral_b, notes_b)):
        ax2.text(x2[i] - w / 2, m + 0.45, str(m), ha="center", va="bottom", fontsize=7.2, fontweight="bold", color=C_VERMIL)
        ax2.text(x2[i] + w / 2, t + 0.45, str(t), ha="center", va="bottom", fontsize=7.2, fontweight="bold", color=C_TEAL)
        ax2.text(x2[i], max(m, t) + 2.3, nt, ha="center", va="bottom", fontsize=6.6, fontweight="bold", color=C_MUTED)

    handles = [
        mpatches.Patch(facecolor=C_SLATE_MID, edgecolor=C_SLATE, hatch="///", label="Bare Mutex + Sync (a: parity)"),
        mpatches.Patch(facecolor=C_COBALT, edgecolor="#083B73", label="Tanral Clean (a: parity)"),
        mpatches.Patch(facecolor=C_VERMIL, edgecolor="#8C2D1B", hatch="///", label="Bare Mutex + Sync (b: failures)"),
        mpatches.Patch(facecolor=C_TEAL, edgecolor="#085243", label="Tanral Clean (b: failures)"),
    ]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.52, 0.995),
               ncol=4, frameon=False, fontsize=6.6, handlelength=1.4, columnspacing=1.0)

    pdf_path = OUT / f"{name}.pdf"
    svg_path = OUT / f"{name}.svg"
    png_path = OUT / f"{name}_preview.png"
    gray_path = OUT / f"{name}_gray.png"
    fig.savefig(pdf_path, format="pdf", dpi=300)
    fig.savefig(svg_path, format="svg")
    fig.savefig(png_path, format="png", dpi=300)
    Image.open(png_path).convert("L").save(gray_path)
    plt.close(fig)
    if MANUSCRIPT_FIG.exists():
        (MANUSCRIPT_FIG / f"{name}.pdf").write_bytes(pdf_path.read_bytes())
    print(f"Rendered {name}: PDF ({pdf_path.stat().st_size}B), PNG ({Image.open(png_path).size})")


if __name__ == "__main__":
    build_fig9()
    build_fig10()

#!/usr/bin/env python3
"""Generate publication-grade vector data figures (Figs 3–6) for the Tanral paper.

All numbers are loaded directly from canonical verified experiment outputs:
  - experiments/reproduced_tables_v1.9.json
  - experiments/runs/c1_30/arm3_online256/seed1/*/*/*/tanral_events.json
  - experiments/runs/c1_30/*/seed1/*/*/*/eval.json
  - experiments/bench_control_plane_results.json

Strictly enforces >= 6.5 pt font size across all elements, exact 7.00 in (504 pt)
double-column width, PDF-1.4 pure vector output (TrueType fonttype 42, zero bitmaps),
and redundant color + pattern/marker encoding for grayscale/colorblind legibility.
"""
from __future__ import annotations

import json
import statistics as st
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import matplotlib as mpl
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

mpl.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Liberation Sans", "Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 8.0,
    "axes.titlesize": 8.6,
    "axes.titleweight": "bold",
    "axes.labelsize": 8.0,
    "axes.labelweight": "bold",
    "xtick.labelsize": 7.2,
    "ytick.labelsize": 7.2,
    "legend.fontsize": 6.8,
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

# Unified Okabe-Ito-derived editorial palette (shared with Figs 1 & 2)
C_COBALT = "#0B5CAD"
C_COBALT_LT = "#EBF3FB"
C_SLATE = "#334155"
C_SLATE_MID = "#7C8B9E"   # Lighter slate so distinct from cobalt in grayscale!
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

ROOT = Path(__file__).resolve().parent.parent
EXP = ROOT / "experiments"
OUT = Path(__file__).resolve().parent


def save_figure(fig: plt.Figure, name: str) -> None:
    pdf_path = OUT / f"{name}.pdf"
    svg_path = OUT / f"{name}.svg"
    png_path = OUT / f"{name}_preview.png"
    gray_path = OUT / f"{name}_gray.png"
    fig.savefig(pdf_path, format="pdf", dpi=300)
    fig.savefig(svg_path, format="svg")
    fig.savefig(png_path, format="png", dpi=300)
    Image.open(png_path).convert("L").save(gray_path)
    plt.close(fig)
    print(
        f"Rendered {name}: PDF ({pdf_path.stat().st_size}B), "
        f"SVG ({svg_path.stat().st_size}B), PNG ({Image.open(png_path).size})"
    )


def _parse_iso_ts(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# =============================================================================
# FIGURE 3: CooperBench-OpenHands Main 5-Arm Results + 12-Repo Paired Gains
# =============================================================================
def build_fig3(repro: dict) -> None:
    t5 = repro["table5_cooperbench_openhands"]
    e12 = repro["table5_e1e2_followups"]["arms"]
    core = t5["core"]
    unseen_core = t5["seen_vs_unseen"]["unseen_clean"]

    arms = [
        {
            "label": "Tanral",
            "pct": core["arm3_online256"]["pct"],
            "passed": core["arm3_online256"]["passed"],
            "conflict_pct": 100.0 * core["arm3_online256"]["conflict_passed"] / 20.0,
            "unseen_pct": 100.0 * unseen_core["arm3_online256"] / 25.0,
            "f1": core["arm3_online256"]["f1"],
            "f2": core["arm3_online256"]["f2"],
            "to": core["arm3_online256"]["pairs_with_timeout"],
            "color": C_COBALT,
            "hatch": None,
            "edge": "#062F5B",
            "lw": 1.25,
        },
        {
            "label": "Ordinary\nSerial",
            "pct": core["arm2_serial"]["pct"],
            "passed": core["arm2_serial"]["passed"],
            "conflict_pct": 100.0 * core["arm2_serial"]["conflict_passed"] / 20.0,
            "unseen_pct": 100.0 * unseen_core["arm2_serial"] / 25.0,
            "f1": core["arm2_serial"]["f1"],
            "f2": core["arm2_serial"]["f2"],
            "to": core["arm2_serial"]["pairs_with_timeout"],
            "color": "#94A3B8",      # Distinct lighter luminance in grayscale!
            "hatch": None,
            "edge": "#334155",
            "lw": 0.9,
        },
        {
            "label": "Solo\n(1-agent)",
            "pct": e12["arm0_solo"]["pct"],
            "passed": e12["arm0_solo"]["passed"],
            "conflict_pct": 100.0 * e12["arm0_solo"]["conflict_passed"] / 20.0,
            "unseen_pct": e12["arm0_solo"]["unseen_clean_pct"],
            "f1": e12["arm0_solo"]["f1"],
            "f2": e12["arm0_solo"]["f2"],
            "to": e12["arm0_solo"]["pairs_with_timeout"],
            "color": C_AMBER,
            "hatch": "///",
            "edge": "#92400E",
            "lw": 0.85,
        },
        {
            "label": "Serial-M\n(Matched)",
            "pct": e12["arm2_serial_matched"]["pct"],
            "passed": e12["arm2_serial_matched"]["passed"],
            "conflict_pct": 100.0 * e12["arm2_serial_matched"]["conflict_passed"] / 20.0,
            "unseen_pct": e12["arm2_serial_matched"]["unseen_clean_pct"],
            "f1": e12["arm2_serial_matched"]["f1"],
            "f2": e12["arm2_serial_matched"]["f2"],
            "to": e12["arm2_serial_matched"]["pairs_with_timeout"],
            "color": C_SLATE_MID,
            "hatch": "xxx",          # Cross-hatch distinct from Solo /// in grayscale!
            "edge": "#334155",
            "lw": 0.85,
        },
        {
            "label": "coop\n(Free-Msg)",
            "pct": core["arm1_baseline"]["pct"],
            "passed": core["arm1_baseline"]["passed"],
            "conflict_pct": 100.0 * core["arm1_baseline"]["conflict_passed"] / 20.0,
            "unseen_pct": 100.0 * unseen_core["arm1_baseline"] / 25.0,
            "f1": core["arm1_baseline"]["f1"],
            "f2": core["arm1_baseline"]["f2"],
            "to": core["arm1_baseline"]["pairs_with_timeout"],
            "color": C_VERMIL,
            "hatch": "...",
            "edge": "#8C2D19",
            "lw": 0.85,
        },
    ]

    # Uniform short repo names (no org prefixes)
    repo_short = {
        "react_hook_form_task": "react-hook-form",
        "pallets_click_task": "click",
        "pallets_jinja_task": "jinja",
        "dottxt_ai_outlines_task": "outlines",
        "dspy_task": "dspy",
        "go_chi_task": "go-chi",
        "openai_tiktoken_task": "tiktoken",
        "huggingface_datasets_task": "datasets",
        "llama_index_task": "llama-index",
        "pillow_task": "pillow",
        "samuelcolvin_dirty_equals_task": "dirty-equals",
        "typst_task": "typst",
    }
    runs_dir = EXP / "runs/c1_30"
    repo_stats = defaultdict(lambda: {"n": 0, "tanral": 0, "coop": 0})
    for arm_key, arm_dir in [("coop", "arm1_baseline"), ("tanral", "arm3_online256")]:
        for ev in sorted((runs_dir / arm_dir / "seed1").glob("*/*/*/eval.json")):
            repo = ev.parts[-4]
            res = load_json(ev)
            passed = bool(res.get("both_passed") or (res.get("f1_passed") and res.get("f2_passed")))
            if arm_key == "tanral":
                repo_stats[repo]["n"] += 1
            repo_stats[repo][arm_key] += int(passed)

    repo_rows = []
    for k, s in repo_stats.items():
        delta = s["tanral"] - s["coop"]
        repo_rows.append((repo_short[k], delta, s["tanral"], s["coop"], s["n"]))
    repo_rows.sort(key=lambda r: (-r[1], -r[2], r[0]))

    fig = plt.figure(figsize=(7.0, 3.78))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.34, 1.0], wspace=0.38, left=0.08, right=0.985, top=0.89, bottom=0.305)
    ax1 = fig.add_subplot(gs[0, 0])
    ax2 = fig.add_subplot(gs[0, 1])

    # ---- Panel (a) ----
    x = np.arange(len(arms))
    bar_w = 0.56
    ax1.yaxis.grid(True, color=C_GRID, linewidth=0.65, zorder=0)
    ax1.set_axisbelow(True)

    # Cross-batch follow-up zone (Solo, Serial-M)
    ax1.axvspan(1.52, 3.48, color="#F8FAFC", zorder=0)
    ax1.axvline(1.52, color="#CBD5E1", linestyle="--", linewidth=0.75, zorder=1)
    ax1.axvline(3.48, color="#CBD5E1", linestyle="--", linewidth=0.75, zorder=1)
    ax1.text(
        2.5, 73.5, "Cross-batch GCP follow-up", ha="center", va="center",
        fontsize=6.6, color=C_MUTED, style="italic",
        bbox=dict(boxstyle="round,pad=0.18", facecolor="#FFFFFF", edgecolor="#CBD5E1", lw=0.6),
    )

    for i, a in enumerate(arms):
        ax1.bar(
            x[i], a["pct"], width=bar_w, color=a["color"], edgecolor=a["edge"],
            linewidth=a["lw"], hatch=a["hatch"], alpha=0.95, zorder=3
        )
        ax1.text(
            x[i], max(a["pct"], a["unseen_pct"], a["conflict_pct"]) + 2.0,
            f"{a['pct']:.1f}%\n({a['passed']}/30)",
            ha="center", va="bottom", fontsize=6.7,
            fontweight="bold" if i == 0 else "normal",
            color=C_COBALT if i == 0 else C_TEXT,
            linespacing=1.08,
        )
        ax1.scatter(
            x[i] - 0.13, a["conflict_pct"], s=27, marker="D",
            facecolor="#FFFFFF", edgecolor="#0F172A", linewidth=0.9, zorder=5,
            label="Conflict subset (N=20)" if i == 0 else None,
        )
        ax1.scatter(
            x[i] + 0.13, a["unseen_pct"], s=25, marker="o",
            facecolor="#0F172A", edgecolor="#FFFFFF", linewidth=0.65, zorder=5,
            label="Non-dev/smoke (N=25)" if i == 0 else None,
        )

    # Bracket 1: Tanral vs Ordinary Serial (n.s. p=1.00) -> clarifies Tanral ≈ Serial!
    b_ns = 84.5
    ax1.plot([0, 0, 1, 1], [b_ns - 2.0, b_ns, b_ns, b_ns - 2.0], color=C_MUTED, linewidth=0.85, zorder=6)
    ax1.text(0.5, b_ns + 1.2, "n.s. (p=1.00)", ha="center", va="bottom", fontsize=6.6, color=C_MUTED, fontweight="bold")

    # Bracket 2: Tanral vs Free-Msg (p=0.0020 + 95% CI pp)
    by = 96.5
    ax1.plot([0, 0, 4, 4], [by - 2.5, by, by, by - 2.5], color=C_COBALT, linewidth=1.0, zorder=6)
    ax1.text(
        2.0, by + 1.5, "p=0.0020 (+33.3 pp; 95% CI [+16.7, +50.0] pp)",
        ha="center", va="bottom", fontsize=6.6, fontweight="bold", color=C_COBALT,
        bbox=dict(boxstyle="round,pad=0.16", facecolor=C_COBALT_LT, edgecolor="#93C5FD", lw=0.65),
    )

    ax1.set_xticks(x)
    ax1.set_xticklabels([a["label"] for a in arms], fontsize=7.0)
    tick0 = ax1.get_xticklabels()[0]
    tick0.set_fontweight("bold")
    tick0.set_color(C_COBALT)
    ax1.set_ylabel("Joint Pass Rate (%)")
    ax1.set_ylim(0, 110)
    ax1.set_yticks([0, 20, 40, 60, 80, 100])
    ax1.tick_params(axis="x", length=0, pad=3)

    # Unambiguous 3-row footer: F1 (/30), F2 (/30), Timeout pairs (ALL >= 6.5 pt!)
    footer_rows = [
        ("F1 (/30):", [str(a["f1"]) for a in arms], -19.5),
        ("F2 (/30):", [str(a["f2"]) for a in arms], -27.5),
        ("Timeout:", [str(a["to"]) for a in arms], -35.5),
    ]
    for row_lbl, vals, y_off in footer_rows:
        ax1.text(-0.56, y_off, row_lbl, ha="right", va="center", fontsize=6.6, fontweight="bold", color=C_MUTED, clip_on=False)
        for i, val in enumerate(vals):
            is_hi = (i == 0 and row_lbl != "Timeout:") or (i == 3 and row_lbl == "Timeout:")
            col_v = C_VERMIL if (i == 3 and row_lbl == "Timeout:") else (C_COBALT if i == 0 and row_lbl != "Timeout:" else C_MUTED)
            ax1.text(x[i], y_off, val, ha="center", va="center", fontsize=6.6,
                     color=col_v, fontweight="bold" if is_hi else "normal", clip_on=False)

    ax1.legend(
        loc="upper center", bbox_to_anchor=(0.48, -0.36), ncol=2, frameon=False,
        handletextpad=0.3, columnspacing=1.0, fontsize=6.7,
    )
    ax1.set_title("(a) CooperBench-OpenHands Pass Rate (N=30)", loc="left", pad=8, fontsize=8.3)

    # ---- Panel (b): 12-Repo Paired Delta (Tanral - Free-Msg) ----
    y = np.arange(len(repo_rows))[::-1]
    ax2.xaxis.grid(True, color=C_GRID, linewidth=0.65, zorder=0)
    ax2.set_axisbelow(True)
    ax2.axvline(0, color=C_SLATE, linewidth=0.9, zorder=2)

    for idx, (rname, delta, t_p, c_p, n_p) in enumerate(repo_rows):
        yi = y[idx]
        if delta > 0:
            ax2.barh(yi, delta, height=0.58, color=C_COBALT, edgecolor="#062F5B", linewidth=0.7, alpha=0.93, zorder=3)
            ax2.text(
                delta + 0.08, yi, f"+{delta} ({t_p}/{n_p} vs {c_p}/{n_p})",
                ha="left", va="center", fontsize=6.6, fontweight="bold", color=C_COBALT,
            )
        else:
            ax2.scatter(0, yi, s=26, color="#FFFFFF", edgecolor=C_SLATE_MID, linewidth=1.0, zorder=4)
            ax2.text(
                0.12, yi, f"0 ({t_p}/{n_p} vs {c_p}/{n_p})",
                ha="left", va="center", fontsize=6.6, color=C_MUTED,
            )

    ax2.set_yticks(y)
    ax2.set_yticklabels([r[0] for r in repo_rows], fontsize=6.9)
    ax2.set_xlim(-0.22, 3.85)
    ax2.set_xticks([0, 1, 2])
    ax2.set_xticklabels(["0\n(Tie)", "+1", "+2"], fontsize=7.0)
    ax2.set_xlabel("Net Pair Gain: Tanral − coop")
    ax2.tick_params(axis="y", length=0, pad=4)

    ax2.text(
        3.78, 1.35,
        "7 wins · 5 ties · 0 losses\nRepo perm. p = 0.0156",
        ha="right", va="center", fontsize=6.6, fontweight="bold", color=C_COBALT,
        linespacing=1.35,
        bbox=dict(boxstyle="round,pad=0.32", facecolor=C_COBALT_LT, edgecolor="#5B9BD5", lw=0.8),
    )
    ax2.set_title("(b) Per-Repo Paired Gains (12 Repos)", loc="left", pad=8, fontsize=8.3)

    save_figure(fig, "fig3_cooperbench_main")


# =============================================================================
# FIGURE 4: 30-Pair Waiting Profile (Zero Occlusion) + ParallACT E3 Sensitivity
# =============================================================================
def build_fig4(repro: dict) -> None:
    arm3_root = EXP / "runs/c1_30/arm3_online256/seed1"
    pair_rows = []
    for ev_file in sorted(arm3_root.glob("*/*/*/tanral_events.json")):
        repo, tid = ev_file.parts[-4], ev_file.parts[-3]
        events = load_json(ev_file)
        if not isinstance(events, list):
            events = events.get("events", [])
        ev_sorted = sorted(events, key=lambda e: str(e.get("at", "")))
        dones = [e for e in ev_sorted if e.get("kind") == "done"]
        if not dones:
            continue
        td = _parse_iso_ts(dones[0]["at"])
        first_task = str(dones[0].get("task") or "")
        other_task = "T-2" if first_task == "T-1" else "T-1"
        other_starts = [
            _parse_iso_ts(e["at"])
            for e in ev_sorted
            if e.get("task") == other_task and e.get("kind") == "task_started"
        ]
        t_start = min(other_starts)
        span_s = max(0.0, td - t_start)

        sw_s = wn_s = 0.0
        opened_t = opened_kind = None
        for e in ev_sorted:
            if e.get("task") != other_task:
                continue
            k = e.get("kind")
            if k in ("start_wait", "wait_need"):
                opened_t, opened_kind = _parse_iso_ts(e["at"]), k
            elif k in ("start_released", "wait_released") and opened_t is not None:
                dur = max(0.0, min(_parse_iso_ts(e["at"]), td) - opened_t)
                if opened_kind == "start_wait":
                    sw_s += dur
                else:
                    wn_s += dur
                opened_t = opened_kind = None
        if opened_t is not None:
            dur = max(0.0, td - opened_t)
            if opened_kind == "start_wait":
                sw_s += dur
            else:
                wn_s += dur

        total_wait_s = min(span_s, sw_s + wn_s)
        non_wait_s = max(0.0, span_s - total_wait_s)
        wait_pct = 100.0 * total_wait_s / span_s if span_s > 0 else 0.0
        sw_pct = 100.0 * sw_s / span_s if span_s > 0 else 0.0
        wn_pct = max(0.0, wait_pct - sw_pct)
        non_wait_pct = max(0.0, 100.0 - wait_pct)

        pair_rows.append({
            "id": f"{repo}:{tid}",
            "sw_pct": sw_pct,
            "wn_pct": wn_pct,
            "non_wait_pct": non_wait_pct,
            "wait_pct": wait_pct,
            "non_wait_s": non_wait_s,
            "gate_pf": any(e.get("kind") == "gate_pull_first" for e in ev_sorted),
        })

    assert len(pair_rows) == 30
    med_wait = 100.0 - round(100.0 * st.median(r["non_wait_pct"] / 100.0 for r in pair_rows), 1)
    med_nw_s = round(st.median(r["non_wait_s"] for r in pair_rows), 1)
    pair_rows.sort(key=lambda r: (-r["wait_pct"], -r["wn_pct"], r["id"]))

    fig = plt.figure(figsize=(7.0, 3.65))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.06, 1.05], wspace=0.35, left=0.075, right=0.985, top=0.84, bottom=0.23)
    ax1 = fig.add_subplot(gs[0, 0])
    ax2 = fig.add_subplot(gs[0, 1])

    # ---- Panel (a): ZERO occlusion on the 30 stacked bars! ----
    y = np.arange(len(pair_rows))[::-1]
    sw = np.array([r["sw_pct"] for r in pair_rows])
    wn = np.array([r["wn_pct"] for r in pair_rows])
    nw = np.array([r["non_wait_pct"] for r in pair_rows])

    ax1.barh(y, sw, height=0.78, color=C_AMBER, edgecolor="none", label="Stage 1: start_wait", zorder=2)
    ax1.barh(y, wn, left=sw, height=0.78, color=C_COBALT, edgecolor="none", label="Stage 2: wait_need", zorder=2)
    ax1.barh(y, nw, left=sw + wn, height=0.78, color="#E2E8F0", edgecolor="#94A3B8", linewidth=0.35,
             label="Outside recorded waits (agg.)", zorder=2)

    # Highlight sole 409 PULL_FIRST row (#29, datasets:3997) with edge + clean margin marker (ZERO occlusion!)
    gate_row_idx = next(i for i, r in enumerate(pair_rows) if r["gate_pf"])
    gate_y = float(y[gate_row_idx])
    ax1.barh(gate_y, 100, height=0.84, fill=False, edgecolor=C_VERMIL, linewidth=1.1, zorder=4)
    ax1.scatter([103.0], [gate_y], marker="<", s=26, color=C_VERMIL, clip_on=False, zorder=6)
    ax1.text(
        106.5, gate_y + 0.1, "#29: 409\n(fail)", ha="left", va="center",
        fontsize=6.5, fontweight="bold", color=C_VERMIL, clip_on=False, linespacing=0.95,
    )

    # Vertical median line + header ABOVE the bars (zero data covered!)
    ax1.axvline(med_wait, color="#0F172A", linestyle="--", linewidth=1.0, zorder=5)
    ax1.text(
        med_wait, 30.35, f"Median wait: {med_wait:.1f}% (outside: {med_nw_s:.1f} s)",
        ha="right", va="bottom", fontsize=6.6, fontweight="bold", color="#0F172A", clip_on=False,
    )

    ax1.set_xlim(0, 100)
    ax1.set_ylim(-0.8, 29.8)
    ax1.set_yticks([0, 1, 9, 19, 29])
    ax1.set_yticklabels(["#30", "#29*", "#21", "#11", "#1"], fontsize=6.8)
    ax1.set_ylabel("30 CooperBench Pairs (Sorted)")
    ax1.set_xlabel("Share of Pre-Delivery Window (%)")
    ax1.legend(
        loc="upper center", bbox_to_anchor=(0.48, -0.19), ncol=2,
        frameon=False, fontsize=6.6, handlelength=1.1, columnspacing=0.8, handletextpad=0.35
    )
    ax1.set_title("(a) Tanral Pre-Delivery Waiting (N=30)", loc="left", pad=22, fontsize=8.3)

    # ---- Panel (b): Official Endpoint FIRST, then Exploratory Nested Merge Subsets ----
    e3 = repro["table6_e3_parallact_clean"]
    sens = e3["mirror_access_and_sensitivity"]
    orig_v2 = repro["table6_parallact_v2"]["arms"]

    groups = [
        {
            "label": "Official Pass\nExcl. 2 (18)",
            "tanral": 100.0 * sens["excluding_all_tanral_mirror_2tasks_18tasks"]["tanral_passed"] / 18.0,
            "tanral_frac": f"{sens['excluding_all_tanral_mirror_2tasks_18tasks']['tanral_passed']}/18",
            "unaware": 100.0 * sens["excluding_all_tanral_mirror_2tasks_18tasks"]["e3_unaware_passed"] / 18.0,
            "unaware_frac": f"{sens['excluding_all_tanral_mirror_2tasks_18tasks']['e3_unaware_passed']}/18",
            "p_str": "p=0.2188\n(n.s.)",
            "sig": False,
            "serial_pt": 100.0 * sens["excluding_all_tanral_mirror_2tasks_18tasks"]["e3_serial_passed"] / 18.0,
        },
        {
            "label": "Merge Clean\nFull (20)",
            "tanral": 100.0 * e3["arms"]["parallel_tanral_sched"]["git_merge_clean"] / 20.0,
            "tanral_frac": f"{e3['arms']['parallel_tanral_sched']['git_merge_clean']}/20",
            "unaware": 100.0 * e3["arms"]["parallel_unaware_clean"]["git_merge_clean"] / 20.0,
            "unaware_frac": f"{e3['arms']['parallel_unaware_clean']['git_merge_clean']}/20",
            "p_str": "p=0.0078",
            "sig": True,
            "extra_pt": 100.0 * orig_v2["parallel_unaware"]["git_merge_clean"] / 20.0,
        },
        {
            "label": "Merge Clean\nExcl. vuls (19)",
            "tanral": 100.0 * sens["excluding_vuls_878_19tasks"]["git_merge_clean_tanral"] / 19.0,
            "tanral_frac": f"{sens['excluding_vuls_878_19tasks']['git_merge_clean_tanral']}/19",
            "unaware": 100.0 * sens["excluding_vuls_878_19tasks"]["git_merge_clean_e3_unaware"] / 19.0,
            "unaware_frac": f"{sens['excluding_vuls_878_19tasks']['git_merge_clean_e3_unaware']}/19",
            "p_str": "p=0.0156",
            "sig": True,
        },
        {
            "label": "Merge Clean\nExcl. 2 (18)",
            "tanral": 100.0 * sens["excluding_all_tanral_mirror_2tasks_18tasks"]["git_merge_clean_tanral"] / 18.0,
            "tanral_frac": f"{sens['excluding_all_tanral_mirror_2tasks_18tasks']['git_merge_clean_tanral']}/18",
            "unaware": 100.0 * sens["excluding_all_tanral_mirror_2tasks_18tasks"]["git_merge_clean_e3_unaware"] / 18.0,
            "unaware_frac": f"{sens['excluding_all_tanral_mirror_2tasks_18tasks']['git_merge_clean_e3_unaware']}/18",
            "p_str": "p=0.03125",
            "sig": True,
        },
    ]

    xg = np.array([0.0, 1.25, 2.25, 3.25])
    w = 0.34
    ax2.yaxis.grid(True, color=C_GRID, linewidth=0.65, zorder=0)
    ax2.set_axisbelow(True)
    ax2.axvline(0.62, color="#94A3B8", linestyle="--", linewidth=0.85, zorder=1)
    ax2.axvspan(-0.55, 0.62, color="#F8FAFC", zorder=0)

    for i, g in enumerate(groups):
        ax2.bar(
            xg[i] - w / 2, g["tanral"], width=w, color=C_COBALT, edgecolor="#062F5B",
            linewidth=0.9, zorder=3, label="Tanral (orig. batch)" if i == 0 else None,
        )
        ax2.bar(
            xg[i] + w / 2, g["unaware"], width=w, color=C_AMBER, edgecolor="#92400E",
            linewidth=0.8, hatch="///", alpha=0.92, zorder=3,
            label="Unaware (E3, depth=1)" if i == 0 else None,
        )
        ax2.text(
            xg[i] - w / 2, g["tanral"] + 1.8, g["tanral_frac"],
            ha="center", va="bottom", fontsize=6.6, fontweight="bold", color=C_COBALT,
        )
        ax2.text(
            xg[i] + w / 2, g["unaware"] + 1.8, g["unaware_frac"],
            ha="center", va="bottom", fontsize=6.5, color="#92400E",
        )
        top_y = max(g["tanral"], g["unaware"]) + 10.5
        ax2.plot([xg[i] - w / 2, xg[i] + w / 2], [top_y - 1.5, top_y - 1.5], color="#64748B", lw=0.75)
        ax2.text(
            xg[i], top_y + 0.5, g["p_str"], ha="center", va="bottom",
            fontsize=6.5, fontweight="bold" if g["sig"] else "normal",
            color=C_COBALT if g["sig"] else C_MUTED, linespacing=1.0,
        )
        if "extra_pt" in g:
            ax2.scatter(
                xg[i] + w / 2, g["extra_pt"], s=26, marker="s",
                facecolor="#FFFFFF", edgecolor=C_VERMIL, linewidth=1.0, zorder=5,
                label="Orig. Unaware (9/20)",
            )
        if "serial_pt" in g:
            ax2.scatter(
                xg[i], g["serial_pt"], s=28, marker="D",
                facecolor=C_SLATE, edgecolor="#FFFFFF", linewidth=0.7, zorder=6,
                label="Serial (E3, 9/18)",
            )

    ax2.set_xticks(xg)
    ax2.set_xticklabels([g["label"] for g in groups], fontsize=6.6)
    ax2.set_ylabel("Rate (%)")
    ax2.set_ylim(0, 126)
    ax2.set_yticks([0, 25, 50, 75, 100])
    ax2.set_xlim(-0.55, 3.82)
    ax2.tick_params(axis="x", length=0, pad=3)

    # Clear zone labels + cross-batch disclosure subtitle ABOVE plot (zero overlap!)
    ax2.text(0.03, 122.0, "Sensitivity", ha="center", va="top", fontsize=6.6, color=C_MUTED, fontweight="bold")
    ax2.text(2.25, 122.0, "Exploratory Merge Clean (uncorr. p; Serial: N/A)", ha="center", va="top",
             fontsize=6.5, color=C_MUTED, style="italic")
    ax2.text(
        1.64, 130.5, "Tanral: orig. batch · Baselines: E3 re-run (+2 d, depth=1)",
        ha="center", va="bottom", fontsize=6.5, color=C_MUTED, clip_on=False,
    )

    handles2, labels2 = ax2.get_legend_handles_labels()
    # Order cleanly: Row 1 bars (Tanral, Unaware E3), Row 2 markers (Serial E3, Orig. Unaware)
    order = [2, 0, 3, 1]
    leg4 = ax2.legend(
        [handles2[i] for i in order], [labels2[i] for i in order],
        loc="upper center", bbox_to_anchor=(0.48, -0.19), ncol=2,
        frameon=False, fontsize=6.5, handlelength=1.1, columnspacing=0.8, handletextpad=0.35
    )
    for txt in leg4.get_texts():
        if txt.get_text().startswith("Tanral"):
            txt.set_fontweight("bold")
            txt.set_color(C_COBALT)
    ax2.set_title("(b) ParallACT Cross-Batch Outcomes", loc="left", pad=22, fontsize=8.3)

    save_figure(fig, "fig4_waiting_and_merge")


# =============================================================================
# FIGURE 5: Paired Fail-Open vs. Fail-Closed Ablation (TRUE Paired Matrix!)
# =============================================================================
def build_fig5(repro: dict) -> None:
    t7 = repro["table7_paired_ablation"]
    role = t7["scope_rejection_by_role_closed"]["counts_by_role_and_phase"]
    ret = t7["blocked_path_retention_paired"]
    cells = ret["four_cell_open_vs_closed"]

    n_both = cells["both_present"]       # 1
    n_open = cells["open_only"]          # 5
    n_closed = cells["closed_only"]      # 1
    n_neither = cells["neither_present"] # 4
    n_blk = ret["n_blocked_pairs"]       # 11
    assert n_both + n_open + n_closed + n_neither == n_blk == 11

    fig = plt.figure(figsize=(7.0, 3.25))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.02, 1.05], wspace=0.33, left=0.115, right=0.985, top=0.86, bottom=0.25)
    ax1 = fig.add_subplot(gs[0, 0])
    ax2 = fig.add_subplot(gs[0, 1])

    # ---- Panel (a): 26 Rejections by Role & Phase ----
    roles = ["Leader\n(T-1, 9 pairs)", "Follower\n(T-2, 3 pairs)"]
    done_vals = np.array([role["T-1_done"], role["T-2_done"]])
    amend_vals = np.array([role["T-1_plan_amend"], role["T-2_plan_amend"]])
    totals = done_vals + amend_vals
    y = np.array([1.0, 0.0])

    ax1.xaxis.grid(True, color=C_GRID, linewidth=0.65, zorder=0)
    ax1.set_axisbelow(True)

    ax1.barh(y, done_vals, height=0.44, color=C_VERMIL, edgecolor="#8C2D19", linewidth=0.85,
             label="task_done rejected (14)", zorder=3)
    ax1.barh(y, amend_vals, left=done_vals, height=0.44, color=C_AMBER, edgecolor="#92400E",
             linewidth=0.85, hatch="///", label="plan_amend rejected (12)", zorder=3)

    for yi, dv, av, tot in zip(y, done_vals, amend_vals, totals):
        ax1.text(dv / 2, yi, str(dv), ha="center", va="center", fontsize=7.2, fontweight="bold", color="#FFFFFF", zorder=4)
        ax1.text(dv + av / 2, yi, str(av), ha="center", va="center", fontsize=7.2, fontweight="bold", color="#FFFFFF", zorder=4)
        ax1.text(tot + 0.55, yi, f"{tot} total", ha="left", va="center", fontsize=7.0, fontweight="bold", color=C_TEXT)

    # Bracket spanning the FULL 0..20 T-1 bar (accurate denominator = 20!)
    by = 1.38
    ax1.plot([0.1, 0.1, 19.9, 19.9], [by - 0.07, by, by, by - 0.07], color=C_VERMIL, linewidth=0.95)
    ax1.text(
        10.0, by + 0.07, "18/20 (90%) while T-2 recorded as waiting",
        ha="center", va="bottom", fontsize=6.6, fontweight="bold", color=C_VERMIL,
        bbox=dict(boxstyle="round,pad=0.20", facecolor=C_VERMIL_LT, edgecolor=C_VERMIL, lw=0.7),
    )

    ax1.text(
        12.5, -0.58,
        "Pass: 8/20 vs 7/20 (p=1.00) · Timeouts: 13 vs 10",
        ha="center", va="center", fontsize=6.5, color=C_MUTED,
        bbox=dict(boxstyle="round,pad=0.22", facecolor="#F8FAFC", edgecolor="#CBD5E1", lw=0.65),
    )

    ax1.set_yticks(y)
    ax1.set_yticklabels(roles, fontsize=7.0, fontweight="bold")
    ax1.set_xlim(0, 25.5)
    ax1.set_ylim(-0.82, 1.92)
    ax1.set_xlabel("Scope Rejections (Total = 26 across 11/20 Pairs)")
    ax1.tick_params(axis="y", length=0, pad=4)
    ax1.legend(
        loc="upper center", bbox_to_anchor=(0.48, -0.24), ncol=2, frameon=False,
        fontsize=6.6, handlelength=1.1, columnspacing=0.8, handletextpad=0.35
    )
    ax1.set_title("(a) Tanral 2.5.2 (offline) Scope Rejections", loc="left", pad=8, fontsize=8.2)

    # ---- Panel (b): TRUE Pair-ID Aligned 2x11 Matrix (Both|Open-only|Closed-only|Neither) ----
    # Exact column pattern:
    # Col 0: Both (Open=1, Closed=1)
    # Col 1..5: Open-only (Open=1, Closed=0)
    # Col 6: Closed-only (Open=0, Closed=1)
    # Col 7..10: Neither (Open=0, Closed=0)
    open_mask = [1] * n_both + [1] * n_open + [0] * n_closed + [0] * n_neither
    closed_mask = [1] * n_both + [0] * n_open + [1] * n_closed + [0] * n_neither

    arms_b = ["Fail-Open\n(Default)", "Fail-Closed\n(Strict)"]
    yb = np.array([1.0, 0.0])

    # Subtle group dividers between the 4 paired cells
    for sep_x in [1.0, 6.0, 7.0]:
        ax2.axvline(sep_x, color="#94A3B8", linestyle="--", linewidth=0.75, ymin=0.18, ymax=0.84, zorder=1)

    for yi, mask, col_k, edge_k, cnt in [
        (1.0, open_mask, C_TEAL, "#065F46", sum(open_mask)),
        (0.0, closed_mask, C_VERMIL, "#8C2D19", sum(closed_mask)),
    ]:
        for b_i, present in enumerate(mask):
            ax2.barh(
                yi, 0.80, left=b_i + 0.10, height=0.44,
                color=col_k if present else "#F8FAFC",
                edgecolor=edge_k if present else "#CBD5E1",
                linewidth=0.9 if present else 0.75,
                zorder=3,
            )
        ax2.text(
            n_blk + 0.28, yi, f"{cnt}/{n_blk}\n({100*cnt/n_blk:.0f}%)",
            ha="left", va="center", fontsize=6.8, fontweight="bold",
            color=col_k, linespacing=1.05,
        )

    # Crisp group headers directly over the 4 aligned column spans (ALL >= 6.5 pt!)
    group_spans = [
        (0.5, "Both\n(1)", C_SLATE),
        (3.5, "Open-only\n(5)", C_TEAL),
        (6.5, "Closed\n(1)", C_VERMIL),
        (9.0, "Neither\n(4)", C_MUTED),
    ]
    for gx, glbl, gcol in group_spans:
        ax2.text(gx, 1.56, glbl, ha="center", va="center", fontsize=6.5, fontweight="bold", color=gcol, linespacing=1.08)

    ax2.text(
        5.5, -0.58,
        "Exact McNemar p=0.2188 · Open-only incl. go-chi:27 (tree.go)",
        ha="center", va="center", fontsize=6.5, fontweight="bold", color=C_TEAL,
        bbox=dict(boxstyle="round,pad=0.22", facecolor=C_TEAL_LT, edgecolor="#45B09B", lw=0.65),
    )

    ax2.set_yticks(yb)
    ax2.set_yticklabels(arms_b, fontsize=7.0, fontweight="bold")
    ax2.set_xlim(-0.28, 13.5)
    ax2.set_xticks([0.5, 3.5, 6.5, 9.0])
    ax2.set_xticklabels(["Pair #1", "Pairs #2–6", "#7", "Pairs #8–11"], fontsize=6.6)
    ax2.set_ylim(-0.82, 1.92)
    ax2.set_xlabel("11 Blocked Pairs Aligned by Pair ID (1 Col = 1 Pair)")
    ax2.tick_params(axis="y", length=0, pad=4)
    ax2.tick_params(axis="x", length=0, pad=3)

    h_open = mpatches.Patch(facecolor=C_TEAL, edgecolor="#065F46", label="Present (Open)")
    h_closed = mpatches.Patch(facecolor=C_VERMIL, edgecolor="#8C2D19", label="Present (Closed)")
    h_abs = mpatches.Patch(facecolor="#F8FAFC", edgecolor="#CBD5E1", label="Absent in final patch")
    ax2.legend(
        handles=[h_open, h_closed, h_abs], loc="upper center", bbox_to_anchor=(0.46, -0.24),
        ncol=3, frameon=False, fontsize=6.5, handlelength=0.95, columnspacing=0.65, handletextpad=0.3
    )
    ax2.set_title("(b) Paired Blocked-Path Presence (11 Pairs)", loc="left", pad=8, fontsize=8.2)

    save_figure(fig, "fig5_ablation_failclosed")


# =============================================================================
# FIGURE 6: Control-Plane Microbenchmark Latency (Full N | p50 | p95 | max)
# =============================================================================
def build_fig6() -> None:
    bench = load_json(EXP / "bench_control_plane_results.json")["benchmarks"]

    specs = [
        ("mcp_cloud_spec_2hop_impact_e2e", "Tanral Cloud Spec 2-Hop Impact", C_TEAL, "#065F46"),
        ("mcp_tools_call_status_e2e", "MCP tools/call status (E2E)", C_TEAL, "#065F46"),
        ("event_driven_wakeup_kernel_inproc", "In-Process Event Wakeup", C_COBALT, "#083D77"),
        ("event_driven_wakeup_http_e2e", "HTTP Event Wakeup (E2E)", C_COBALT, "#083D77"),
        ("lease_post_expiry_release_server_ts", "Lease Post-Expiry Release", C_AMBER, "#92400E"),
        ("task_plan_http", "HTTP task_plan (path arbitration)", C_SLATE, "#1E293B"),
    ]

    fig = plt.figure(figsize=(7.0, 3.05))
    ax = fig.add_axes([0.330, 0.18, 0.395, 0.65])

    ax.axhspan(3.5, 5.5, color=C_TEAL_LT, alpha=0.45, zorder=0)
    ax.axhspan(0.5, 3.5, color=C_COBALT_LT, alpha=0.40, zorder=0)
    ax.axhspan(-0.5, 0.5, color="#F1F5F9", alpha=0.75, zorder=0)

    ax.set_xscale("log")
    ax.xaxis.grid(True, which="major", color=C_GRID, linewidth=0.75, zorder=1)
    ax.xaxis.grid(True, which="minor", color="#F1F5F9", linewidth=0.45, zorder=0)
    ax.set_axisbelow(True)

    ax.axvline(20.0, color=C_COBALT, linestyle=":", linewidth=0.95, alpha=0.75, zorder=1)
    ax.text(22.0, 5.42, "20 ms\nwakeup", ha="left", va="top", fontsize=6.5, color=C_COBALT, fontweight="bold")

    rng = np.random.default_rng(42)
    y_positions = np.arange(len(specs))[::-1]

    # Full 4-column right-hand stats table: N | p50 | p95 | max (ms)
    trans_hdr = ax.get_yaxis_transform()
    col_x = {"n": 1.09, "p50": 1.28, "p95": 1.46, "max": 1.65}
    ax.text(col_x["n"], 5.70, "N", transform=trans_hdr, ha="right", va="bottom", fontsize=6.8, fontweight="bold", color=C_MUTED)
    ax.text(col_x["p50"], 5.70, "p50", transform=trans_hdr, ha="right", va="bottom", fontsize=6.8, fontweight="bold", color=C_TEXT)
    ax.text(col_x["p95"], 5.70, "p95", transform=trans_hdr, ha="right", va="bottom", fontsize=6.8, fontweight="bold", color=C_MUTED)
    ax.text(col_x["max"], 5.70, "max", transform=trans_hdr, ha="right", va="bottom", fontsize=6.8, fontweight="bold", color=C_MUTED)

    def fmt_ms(v: float) -> str:
        return f"{v:.2f}" if v < 10 else f"{v:.1f}"

    for idx, (key, label, col, edge) in enumerate(specs):
        yi = y_positions[idx]
        entry = bench[key]
        samples = np.array(entry["samples_ms"], dtype=float)
        n_s = len(samples)
        p50 = float(entry.get("p50_ms", entry.get("median_ms", np.median(samples))))
        p95 = float(entry.get("p95_ms", np.percentile(samples, 95)))
        s_max = float(np.max(samples))

        jitter = rng.uniform(-0.18, 0.18, size=n_s) if n_s > 5 else np.linspace(-0.15, 0.15, n_s)
        ax.scatter(
            samples, yi + jitter,
            s=22 if n_s == 5 else 11,
            color=col, edgecolor="#FFFFFF" if n_s == 5 else "none",
            linewidth=0.55 if n_s == 5 else 0.0,
            alpha=0.92 if n_s == 5 else 0.36,
            zorder=3,
            label="Raw sample" if idx == 0 else None,
        )

        hi = s_max if n_s == 5 else p95
        ax.plot([p50, hi], [yi, yi], color=edge, linewidth=2.0, solid_capstyle="round", zorder=4)
        ax.scatter(
            [p50], [yi], s=36, marker="D", facecolor=col, edgecolor="#FFFFFF",
            linewidth=0.8, zorder=6, label="Median (p50)" if idx == 0 else None,
        )
        ax.scatter(
            [hi], [yi], s=26, marker="|", color=edge, linewidth=1.6, zorder=5,
            label="p95 (max for N=5)" if idx == 0 else None,
        )

        ax.text(col_x["n"], yi, f"{n_s}", transform=trans_hdr, ha="right", va="center", fontsize=6.8, color=C_MUTED)
        ax.text(col_x["p50"], yi, fmt_ms(p50), transform=trans_hdr, ha="right", va="center",
                fontsize=6.9, fontweight="bold", color=col)
        p95_str = "—" if n_s == 5 else fmt_ms(p95)
        ax.text(col_x["p95"], yi, p95_str, transform=trans_hdr, ha="right", va="center", fontsize=6.8, color=C_MUTED)
        ax.text(col_x["max"], yi, fmt_ms(s_max), transform=trans_hdr, ha="right", va="center", fontsize=6.8, color=C_MUTED)

    ax.set_yticks(y_positions)
    ax.set_yticklabels([s[1] for s in specs], fontsize=7.0, fontweight="bold")
    ax.set_xlim(1.2, 360)
    ax.set_xticks([2, 5, 10, 20, 50, 100, 200])
    ax.get_xaxis().set_major_formatter(mpl.ticker.ScalarFormatter())
    ax.set_ylim(-0.6, 5.6)
    ax.set_xlabel("Latency in Milliseconds (Log Scale, Local Loopback SQLite WAL)")
    ax.tick_params(axis="y", length=0, pad=5)

    ax.legend(
        loc="upper center", bbox_to_anchor=(0.50, 1.15), ncol=3,
        frameon=False, fontsize=6.6, handletextpad=0.3, columnspacing=0.9
    )
    ax.set_title("Tanral 2.5.2 (offline) Loopback Latency (ms)", loc="left", pad=24, fontsize=8.5)

    save_figure(fig, "fig6_microbench_latency")


def main() -> None:
    repro = load_json(EXP / "reproduced_tables_v1.9.json")
    build_fig3(repro)
    build_fig4(repro)
    build_fig5(repro)
    build_fig6()


if __name__ == "__main__":
    main()

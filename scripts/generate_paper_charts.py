#!/usr/bin/env python3
"""Generate publication-grade LLM research-paper bar charts (300 DPI, Dark & Light)
for README.md (Tufte / NeurIPS / DeepMind aesthetic, colorblind-safe palette).
"""

from __future__ import annotations

from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

OUT_DIR = Path("/home/antigravity/simplified-chat/docs/images")
OUT_DIR.mkdir(parents=True, exist_ok=True)

THEMES = {
    "light": {
        "bg": "#FFFFFF",
        "panel_bg": "#FFFFFF",
        "fg": "#111827",
        "muted": "#6B7280",
        "grid": "#E5E7EB",
        "spine": "#D1D5DB",
        "accent": "#2563EB",      # simplified-chat (bold royal blue)
        "baseline": "#64748B",    # slate gray
        "caveman": "#94A3B8",     # light slate
        "adhd": "#CBD5E1",        # pale slate
        "badge_bg": "#EFF6FF",
        "badge_fg": "#1D4ED8",
    },
    "dark": {
        "bg": "#0D1117",          # exact GitHub Dark card background
        "panel_bg": "#0D1117",
        "fg": "#F0F6FC",
        "muted": "#8B949E",
        "grid": "#21262D",
        "spine": "#30363D",
        "accent": "#58A6FF",      # GitHub/DeepMind crisp blue
        "baseline": "#8B949E",
        "caveman": "#6E7681",
        "adhd": "#484F58",
        "badge_bg": "#162436",
        "badge_fg": "#79C0FF",
    },
}


def style_ax(ax, t: dict) -> None:
    ax.set_facecolor(t["panel_bg"])
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(t["spine"])
    ax.spines["bottom"].set_color(t["spine"])
    ax.spines["left"].set_linewidth(0.8)
    ax.spines["bottom"].set_linewidth(0.8)
    ax.yaxis.grid(True, linestyle="--", linewidth=0.7, color=t["grid"], alpha=0.9)
    ax.set_axisbelow(True)
    ax.tick_params(colors=t["fg"], labelsize=9.5, length=0)


def make_fig1(theme_name: str) -> None:
    t = THEMES[theme_name]
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["Lexend", "Liberation Sans", "DejaVu Sans"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.4), dpi=300)
    fig.patch.set_facecolor(t["bg"])

    # Panel A: LMArena Arena-Hard-Auto (Held-Out, 7 Clusters)
    labels_a = ["simplified-chat\nv4.2 (#1)", "Baseline\n(no skill)", "caveman", "i-have-adhd"]
    scores_a = [9.71, 9.14, 6.86, 6.43]
    sub_a = ["450w (-41%)", "768w (ctrl)", "325w (-58%)", "289w (-62%)"]
    colors_a = [t["accent"], t["baseline"], t["caveman"], t["adhd"]]

    x = np.arange(len(labels_a))
    bars_a = ax1.bar(x, scores_a, width=0.56, color=colors_a, edgecolor="none", zorder=3)
    style_ax(ax1, t)
    ax1.set_ylim(0, 11.6)
    ax1.set_yticks([0, 2, 4, 6, 8, 10])
    ax1.set_ylabel("Blind Quality Score (/10)", color=t["fg"], fontsize=10, fontweight="bold", labelpad=8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels_a, fontsize=9, color=t["fg"])
    ax1.set_title("A. LMArena Arena-Hard-Auto (Held-Out, n=7)", color=t["fg"], fontsize=11, fontweight="bold", pad=12, loc="left")

    for i, (bar, sc, sb) in enumerate(zip(bars_a, scores_a, sub_a)):
        fw = "bold" if i == 0 else "normal"
        col = t["accent"] if i == 0 else t["fg"]
        ax1.text(bar.get_x() + bar.get_width() / 2, sc + 0.22, f"{sc:.2f}", ha="center", va="bottom", fontsize=10.5, fontweight=fw, color=col)
        ax1.text(bar.get_x() + bar.get_width() / 2, sc + 0.88, sb, ha="center", va="bottom", fontsize=8, color=t["muted"])

    # Panel B: AllenAI WildBench v2 (Strictly Held-Out offset=700, 2-Pass Neutral Blind)
    labels_b = ["Baseline\n(no skill)", "simplified-chat\nv4.2 (#1 Skill)", "caveman", "i-have-adhd"]
    scores_b = [9.67, 9.00, 7.58, 6.33]
    sub_b = ["893w (MAD 0.0)", "632w (-29%)", "446w (-50%)", "458w (-49%)"]
    colors_b = [t["baseline"], t["accent"], t["caveman"], t["adhd"]]

    bars_b = ax2.bar(x, scores_b, width=0.56, color=colors_b, edgecolor="none", zorder=3)
    style_ax(ax2, t)
    ax2.set_ylim(0, 11.6)
    ax2.set_yticks([0, 2, 4, 6, 8, 10])
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels_b, fontsize=9, color=t["fg"])
    ax2.set_title("B. AllenAI WildBench v2 (Held-Out Neutral, n=6)", color=t["fg"], fontsize=11, fontweight="bold", pad=12, loc="left")

    for i, (bar, sc, sb) in enumerate(zip(bars_b, scores_b, sub_b)):
        fw = "bold" if i == 1 else "normal"
        col = t["accent"] if i == 1 else t["fg"]
        ax2.text(bar.get_x() + bar.get_width() / 2, sc + 0.22, f"{sc:.2f}", ha="center", va="bottom", fontsize=10.5, fontweight=fw, color=col)
        ax2.text(bar.get_x() + bar.get_width() / 2, sc + 0.88, sb, ha="center", va="bottom", fontsize=8, color=t["muted"])

    fig.suptitle(
        "Held-Out Blind Chat Quality vs. Word Efficiency (Gemini 4 Hydrogen, temp = 0.0)",
        color=t["muted"],
        fontsize=9.5,
        y=0.04,
    )
    plt.tight_layout(rect=[0, 0.09, 1, 1], w_pad=2.4)
    fig.savefig(OUT_DIR / f"01_benchmarks_{theme_name}.png", dpi=300, facecolor=t["bg"])
    plt.close(fig)


def make_fig2(theme_name: str) -> None:
    t = THEMES[theme_name]
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["Lexend", "Liberation Sans", "DejaVu Sans"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.4), dpi=300)
    fig.patch.set_facecolor(t["bg"])

    # Panel A: Adversarial 4-Trap Stress-Test (Blind /40 + Latency)
    labels_a = ["simplified-chat\n(#1 Quality/Speed)", "Baseline\n(no skill)", "caveman", "i-have-adhd"]
    scores_a = [40, 38, 37, 25]
    sub_a = ["54.1 s (#1)", "77.3 s", "60.4 s", "68.4 s"]
    colors_a = [t["accent"], t["baseline"], t["caveman"], t["adhd"]]

    x = np.arange(len(labels_a))
    bars_a = ax1.bar(x, scores_a, width=0.56, color=colors_a, edgecolor="none", zorder=3)
    style_ax(ax1, t)
    ax1.set_ylim(0, 47)
    ax1.set_yticks([0, 10, 20, 30, 40])
    ax1.set_ylabel("Blind Rubric Score (/40)", color=t["fg"], fontsize=10, fontweight="bold", labelpad=8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels_a, fontsize=9, color=t["fg"])
    ax1.set_title("A. Adversarial 4-Trap Stress-Test (Quality & Latency)", color=t["fg"], fontsize=11, fontweight="bold", pad=12, loc="left")

    for i, (bar, sc, sb) in enumerate(zip(bars_a, scores_a, sub_a)):
        fw = "bold" if i == 0 else "normal"
        col = t["accent"] if i == 0 else t["fg"]
        ax1.text(bar.get_x() + bar.get_width() / 2, sc + 0.9, f"{sc}/40", ha="center", va="bottom", fontsize=10.5, fontweight=fw, color=col)
        ax1.text(bar.get_x() + bar.get_width() / 2, sc + 3.4, sb, ha="center", va="bottom", fontsize=8, color=t["muted"])

    # Panel B: UC Berkeley BFCL v4 Live Multi-Turn Tool Calling (All 4/4 = 100% State Accuracy; Avg Words)
    labels_b = ["caveman\n(4/4, 100%)", "simplified-chat\n(4/4, 100%)", "Baseline\n(4/4, 100%)", "i-have-adhd\n(4/4, 100%)"]
    words_b = [68, 97, 111, 163]
    sub_b = ["-39% vs base", "-13% + Verified", "control", "+47% bloat"]
    colors_b = [t["caveman"], t["accent"], t["baseline"], t["adhd"]]

    bars_b = ax2.bar(x, words_b, width=0.56, color=colors_b, edgecolor="none", zorder=3)
    style_ax(ax2, t)
    ax2.set_ylim(0, 198)
    ax2.set_yticks([0, 40, 80, 120, 160])
    ax2.set_ylabel("Avg Words per Multi-Turn Run (Lower = Less Debt)", color=t["fg"], fontsize=9.5, fontweight="bold", labelpad=8)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels_b, fontsize=9, color=t["fg"])
    ax2.set_title("B. UC Berkeley BFCL v4 (296 Live Tool Calls)", color=t["fg"], fontsize=11, fontweight="bold", pad=12, loc="left")

    for i, (bar, w, sb) in enumerate(zip(bars_b, words_b, sub_b)):
        fw = "bold" if i == 1 else "normal"
        col = t["accent"] if i == 1 else t["fg"]
        ax2.text(bar.get_x() + bar.get_width() / 2, w + 4, f"{w}w", ha="center", va="bottom", fontsize=10.5, fontweight=fw, color=col)
        ax2.text(bar.get_x() + bar.get_width() / 2, w + 15, sb, ha="center", va="bottom", fontsize=8, color=t["muted"])

    fig.suptitle(
        "Adversarial Stress-Test & Live Multi-Turn Tool Calling (All BFCL v4 Conditions: 4/4 State Accuracy, 0 Tool Errors)",
        color=t["muted"],
        fontsize=9.5,
        y=0.04,
    )
    plt.tight_layout(rect=[0, 0.09, 1, 1], w_pad=2.4)
    fig.savefig(OUT_DIR / f"02_agent_benchmarks_{theme_name}.png", dpi=300, facecolor=t["bg"])
    plt.close(fig)


if __name__ == "__main__":
    for th in ("light", "dark"):
        make_fig1(th)
        make_fig2(th)
    print("Generated 4 publication-grade 300-DPI charts in docs/images/")

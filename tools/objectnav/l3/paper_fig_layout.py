#!/usr/bin/env python3
"""Paper figures for the L3 layout negative result (descriptive; journal L3-sequential 03/12 night).

Reads the result files (no re-computation) and draws:
  fig_layout_ps_requirement : H1 curve - change of the path before entering the target room vs nsadj (real) as a function
                              of the AUC of P_S, with the AUC reached by each zero-shot source placed on the curve;
  fig_layout_ps_sources     : AUC of each P_S source with its episode-cluster bootstrap 95 % interval, against the
                              L3 gate (0.70) and the H1 break-even (0.75) / -15 % (0.85) levels.
Writes PNG (200 dpi) and PDF to docs/objectnav/figures/ and a CSV of the plotted numbers.

  /usr/bin/python3 tools/objectnav/l3/paper_fig_layout.py
"""
import csv, re
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
RES = ROOT / 'runs/objectnav/l3-layout'
OUT = ROOT / 'docs/objectnav/figures'
SERIES = '#2a78d6'          # categorical slot 1 (reference palette, light)
INK, INK2, MUTED, GRID = '#0b0b0b', '#52514e', '#8a8984', '#e4e3df'
SURFACE = '#fcfcfb'


def h1_curve():
    pts = []
    for line in (RES / 'H1_SENSITIVITY.txt').read_text().splitlines():
        m = re.search(r'AUC ([0-9.]+) \(empirical ([0-9.]+).*vs nsadj real ([+-]\d+) %', line)
        if m:
            pts.append((float(m.group(2)), float(m.group(3))))
    return np.array(pts)


def sources():
    rows = []
    boot = (RES / 'L3_PS_BOOTSTRAP.txt').read_text()
    for name, label in (('area only', 'Unknown area only'), ('L3 full', 'Area + KB + full-frame view + objects'),
                        ('crop fix', 'Through-portal crop (SigLIP)')):
        m = re.search(re.escape(name) + r'\s+AUC ([0-9.]+) \[([0-9.]+), ([0-9.]+)\]', boot)
        rows.append((label, float(m.group(1)), float(m.group(2)), float(m.group(3))))
    for f, label in (('H3_VLM.txt', 'VLM on through-portal crop (Qwen3-VL-2B)'), ('H2_PEEK.txt', 'Peek through the portal (SigLIP + detector)')):
        m = re.search(r'AUC ([0-9.]+) \[([0-9.]+), ([0-9.]+)\]', (RES / f).read_text())
        rows.append((label, float(m.group(1)), float(m.group(2)), float(m.group(3))))
    return rows


def style(ax):
    ax.set_facecolor(SURFACE)
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)
    for s in ('left', 'bottom'):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(True, color=GRID, linewidth=0.8); ax.set_axisbelow(True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    curve = h1_curve(); src = sources()
    o = np.argsort(curve[:, 0]); be = float(np.interp(0.0, curve[o, 1][::-1], curve[o, 0][::-1]))   # AUC where change = 0
    with open(OUT / 'fig_layout_ps_data.csv', 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['kind', 'name', 'auc', 'value_or_lo', 'hi'])
        for x, y in curve: w.writerow(['h1_curve', 'noisy oracle', x, y, ''])
        for n, a, lo, hi in src: w.writerow(['source_auc_ci95', n, a, lo, hi])
        w.writerow(['h1_break_even_interpolated', 'AUC', be, '', ''])

    # Figure 1: requirement curve
    fig, ax = plt.subplots(figsize=(6.4, 3.8), facecolor=SURFACE); style(ax)
    ax.axhline(0, color=MUTED, linewidth=1.2)
    ax.plot(curve[:, 0], curve[:, 1], color=SERIES, linewidth=2, marker='o', markersize=5, zorder=3)
    order = np.argsort(curve[:, 0])
    for n, a, lo, hi in src:
        y = float(np.interp(a, curve[order, 0], curve[order, 1]))
        ax.plot([a], [y], marker='o', markersize=7, color=INK2, markeredgecolor=SURFACE, markeredgewidth=1.5, zorder=4)
    lo_s, hi_s = min(x[1] for x in src), max(x[1] for x in src)
    ax.axvspan(lo_s, hi_s, color=GRID, alpha=0.7, zorder=1)
    ax.text((lo_s + hi_s) / 2, -12, 'zero-shot sources\ntested: AUC %.2f-%.2f' % (lo_s, hi_s), ha='center', fontsize=8, color=INK2)
    ax.axvline(be, color=MUTED, linewidth=1, linestyle=(0, (3, 3)))
    ax.annotate('break-even AUC ~%.2f (interpolated)' % be, (be, 0), xytext=(be + 0.02, 6), fontsize=8, color=INK2)
    ax.set_xlabel('AUC of the branch probability $P_S$', color=INK, fontsize=10)
    ax.set_ylabel('Path before entering the target room\nvs. baseline (%)', color=INK, fontsize=10)
    ax.set_title('How good must $P_S$ be? (L3 dev40, macro simulation)', color=INK, fontsize=11, loc='left')
    ax.set_xlim(0.48, 1.0)
    fig.tight_layout()
    for ext in ('png', 'pdf'):
        fig.savefig(OUT / ('fig_layout_ps_requirement.' + ext), dpi=200, facecolor=SURFACE)
    plt.close(fig)

    # Figure 2: sources with CI
    fig, ax = plt.subplots(figsize=(6.4, 3.2), facecolor=SURFACE); style(ax); ax.grid(axis='y', visible=False)
    ys = np.arange(len(src))[::-1]
    for y, (n, a, lo, hi) in zip(ys, src):
        ax.plot([lo, hi], [y, y], color=SERIES, linewidth=2, solid_capstyle='round', zorder=3)
        ax.plot([a], [y], marker='o', markersize=8, color=SERIES, markeredgecolor=SURFACE, markeredgewidth=1.5, zorder=4)
        ax.annotate('%.3f' % a, (a, y), xytext=(0, 7), textcoords='offset points', ha='center', fontsize=8, color=INK2)
    marks = ((0.5, 'random', 'center'), (0.70, 'L3 gate 0.70', 'right'), (be, 'break-even %.2f' % be, 'left'),
             (0.85, '-15 %', 'left'))
    for x, t, ha in marks:
        ax.axvline(x, color=MUTED, linewidth=1, linestyle=(0, (3, 3)) if x > 0.5 else '-')
        off = {'center': 0.0, 'right': -0.004, 'left': 0.004}[ha]
        ax.text(x + off, len(src) - 0.4, t, ha=ha, va='bottom', fontsize=7.5, color=INK2)
    ax.set_yticks(ys); ax.set_yticklabels([s[0] for s in src], fontsize=8.5, color=INK)
    ax.set_xlim(0.45, 0.9); ax.set_ylim(-0.6, len(src))
    ax.set_xlabel('Pooled AUC of $P_S$ (95 % episode-cluster bootstrap)', color=INK, fontsize=10)
    fig.tight_layout()
    for ext in ('png', 'pdf'):
        fig.savefig(OUT / ('fig_layout_ps_sources.' + ext), dpi=200, facecolor=SURFACE)
    plt.close(fig)
    print('wrote', sorted(p.name for p in OUT.glob('fig_layout_ps_*')))


if __name__ == '__main__':
    main()

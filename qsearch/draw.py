"""Matplotlib circuit diagrams for `Circuit` objects.

Filled dot = control on |1>, open dot = control on |0>, (+) = X target,
boxed letters = single-qubit gates. Sections (QROM load, clauses, ...) start
in a fresh column and are labelled above the wires.
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .circuit import Circuit  # noqa: E402

LABELS = {"h": "H", "x": "X", "z": "Z", "t": "T", "tdg": "T†", "s": "S", "sdg": "S†"}


def layout(circ: Circuit) -> tuple[list[int], dict[int, str]]:
    """Column of every gate (no two gates overlap vertically in a column)."""
    free = [0] * circ.num_qubits
    starts = dict(circ.sections)
    cols, labels = [], {}
    for i, g in enumerate(circ.gates):
        if i in starts:
            m = max(free)
            free = [m] * circ.num_qubits
            labels[m] = starts[i]
        lo, hi = min(g.qubits), max(g.qubits)
        c = max(free[lo : hi + 1])
        for q in range(lo, hi + 1):
            free[q] = c + 1
        cols.append(c)
    return cols, labels


def draw(circ: Circuit, path: str, title: str = "", cols_per_row: int = 60,
         wire_labels: list[str] | None = None) -> None:
    cols, sec = layout(circ)
    ncols = max(cols, default=0) + 1
    nrows = (ncols + cols_per_row - 1) // cols_per_row
    labels = wire_labels or circ.qubit_labels()
    nq = circ.num_qubits
    width = min(ncols, cols_per_row) * 0.32 + 1.6
    fig, axes = plt.subplots(nrows, 1, figsize=(width, nrows * (nq * 0.32 + 0.9)), squeeze=False)
    for r, ax in enumerate(axes[:, 0]):
        c0, c1 = r * cols_per_row, min((r + 1) * cols_per_row, ncols)
        for q in range(nq):
            ax.plot([c0 - 1, c1], [-q, -q], color="0.55", lw=0.7, zorder=0)
            ax.text(c0 - 1.2, -q, labels[q], ha="right", va="center", fontsize=7, family="monospace")
        for c, lab in sec.items():
            if c0 <= c < c1:
                ax.axvline(c - 0.5, color="tab:blue", ls=":", lw=0.8)
                ax.text(c - 0.4, 0.8, lab, fontsize=7, color="tab:blue", va="bottom")
        for g, c in zip(circ.gates, cols):
            if not c0 <= c < c1:
                continue
            qs = g.qubits
            if g.controls:
                ax.plot([c, c], [-min(qs), -max(qs)], color="k", lw=0.8, zorder=1)
            for q, v in zip(g.controls, g.ctrl_state):
                ax.scatter([c], [-q], s=22, zorder=3, edgecolors="k", linewidths=0.8,
                           facecolors="k" if v else "white")
            t = g.target
            if g.name == "x" and g.controls:
                ax.scatter([c], [-t], s=110, zorder=3, facecolors="white", edgecolors="k", linewidths=0.8)
                ax.plot([c - 0.17, c + 0.17], [-t, -t], color="k", lw=0.8, zorder=4)
                ax.plot([c, c], [-t - 0.17, -t + 0.17], color="k", lw=0.8, zorder=4)
            else:
                ax.text(c, -t, LABELS.get(g.name, g.name), ha="center", va="center", fontsize=6.5, zorder=4,
                        bbox=dict(boxstyle="square,pad=0.18", fc="#fff6d5" if g.name != "h" else "#dcecff",
                                  ec="k", lw=0.6))
        ax.set_xlim(c0 - 3.5, c0 + cols_per_row if nrows > 1 else c1 + 0.5)
        ax.set_ylim(-nq + 0.3, 1.6)
        ax.axis("off")
    if title:
        axes[0, 0].set_title(title, fontsize=9, loc="left")
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)

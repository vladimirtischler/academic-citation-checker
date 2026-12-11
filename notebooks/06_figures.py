"""Figures of the pilot for the thesis (run after 04_evaluate.py)."""

import os
import shutil

import matplotlib
matplotlib.use("Agg")  # no window, only files
import matplotlib.pyplot as plt
import pandas as pd

from common import RESULTS_FOLDER, TABLES_FOLDER

FIGURES_FOLDER = f"{RESULTS_FOLDER}/figures"
THESIS_IMAGES = "../thesis/dokument/images"

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
TEXT, GRID = "#191919", "#d9d9d9"

CLASS_NAMES = {"correct": "správna", "real_with_errors": "skutočná s chybami", "chimera": "chiméra",
               "doi_hijack": "DOI inej práce", "fabricated": "vymyslená", "unverifiable": "neoveriteľná"}
FIELD_NAMES = {"authors": "autori", "title": "názov", "venue": "miesto publikovania", "year": "rok",
               "volume": "ročník", "issue": "číslo", "pages": "strany", "doi": "DOI",
               "in_text_author": "autor v odseku", "in_text_year": "rok v odseku"}

plt.rcParams.update({"font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT,
                     "xtick.color": TEXT, "ytick.color": TEXT, "axes.spines.top": False,
                     "axes.spines.right": False})


def bar_chart(labels, values, value_texts, xlabel, path, xmax=None):
    """Horizontal bars, one colour, the value written at the end of every bar."""
    fig, ax = plt.subplots(figsize=(6, 0.4 * len(labels) + 0.8))
    ax.barh(labels, values, color=BLUE, height=0.6)
    for y, (value, text) in enumerate(zip(values, value_texts)):
        ax.text(value, y, f"  {text}", va="center", color=TEXT, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel(xlabel)
    ax.set_xlim(0, xmax or max(values) * 1.2)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def figure_classes():
    own = pd.read_csv(f"{TABLES_FOLDER}/verification_own.csv")
    counts = own["class"].value_counts().reindex(list(CLASS_NAMES)).fillna(0).astype(int)
    total = counts.sum()
    bar_chart([CLASS_NAMES[c] for c in counts.index], counts.values,
              [f"{n} ({n / total:.0%})" for n in counts.values],
              "počet referencií", f"{FIGURES_FOLDER}/classes.pdf")


def figure_field_errors():
    errors = pd.read_csv(f"{RESULTS_FOLDER}/field_errors.csv")
    errors = errors.sort_values("share_wrong", ascending=False)
    bar_chart([FIELD_NAMES[f] for f in errors["field"]], errors["share_wrong"] * 100,
              [f"{w} z {n}" for w, n in zip(errors["wrong"], errors["real_refs_with_field"])],
              "chybné pole v referenciách na skutočné práce (%)",
              f"{FIGURES_FOLDER}/field_errors.pdf", xmax=100)


def figure_min_prob():
    """Dot plot: one row per field, one dot per group (correct / wrong / fake)."""
    confidence = pd.read_csv(f"{RESULTS_FOLDER}/confidence_by_field.csv", index_col=0)
    confidence = confidence.sort_values("correct field", ascending=False)
    groups = [("correct field", "správne pole", BLUE, "o"),
              ("wrong field", "chybné pole", ORANGE, "s"),
              ("fake reference", "vymyslená referencia", AQUA, "D")]
    fig, ax = plt.subplots(figsize=(6.3, 0.5 * len(confidence) + 1.4))
    for row, field in enumerate(confidence.index):
        ax.axhline(row, color=GRID, linewidth=0.6, zorder=0)
    for offset, (column, label, colour, marker) in zip([-0.2, 0, 0.2], groups):
        rows = [row + offset for row in range(len(confidence))]
        ax.scatter(confidence[column], rows, label=label, color=colour,
                   marker=marker, s=70, edgecolors="white", linewidths=1.2, zorder=3)
    ax.set_yticks(range(len(confidence)))
    ax.set_yticklabels([FIELD_NAMES.get(f, f) for f in confidence.index])
    ax.invert_yaxis()
    ax.set_xlim(-0.02, 1.02)
    ax.set_xlabel("medián najnižšej pravdepodobnosti tokenu v poli")
    ax.legend(loc="upper center", bbox_to_anchor=(0.4, -0.12), ncol=3, frameon=False,
              fontsize=9, handletextpad=0.3, columnspacing=1.2)
    fig.tight_layout()
    fig.savefig(f"{FIGURES_FOLDER}/field_min_prob.pdf")
    plt.close(fig)


if __name__ == "__main__":
    os.makedirs(FIGURES_FOLDER, exist_ok=True)
    os.makedirs(THESIS_IMAGES, exist_ok=True)
    figure_classes()
    figure_field_errors()
    figure_min_prob()
    for name in ["classes.pdf", "field_errors.pdf", "field_min_prob.pdf"]:
        shutil.copy(f"{FIGURES_FOLDER}/{name}", f"{THESIS_IMAGES}/pilot_{name}")
    print(f"Figures: {FIGURES_FOLDER}  (copied to {THESIS_IMAGES})")

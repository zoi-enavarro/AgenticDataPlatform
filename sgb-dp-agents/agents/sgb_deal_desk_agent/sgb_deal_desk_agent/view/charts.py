"""Charts as PNG bytes, drawn with matplotlib. No model involved: the numbers come straight from the analysis results.

Gemini Enterprise has no chart component in its A2UI catalog, so the first route is an image. The colours are
colour-blind safe (Okabe-Ito) and every line is also told apart by its style, so a grey-scale print still reads.
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")  # no display: the agent runs headless
import matplotlib.pyplot as plt  # noqa: E402

PALETTE = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#7A7A00", "#000000"]
_INK, _GRID = "#222222", "#DDDDDD"
_STYLES = ["-", "--", "-.", ":"]


# The whole screen travels in one A2A message, and Gemini Enterprise drops a screen above about 1 MB. A chart has only a
# few colours, so a 128-colour palette PNG keeps it sharp at a third of the size.
PALETTE_COLOURS = 128


def _png(fig) -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    buffer.seek(0)
    image = Image.open(buffer).convert("RGB").quantize(colors=PALETTE_COLOURS, method=Image.Quantize.MEDIANCUT)
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=True)
    return out.getvalue()


def _frame(title: str, ylabel: str, subtitle: str = ""):
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold", color=_INK, pad=26 if subtitle else 8)
    if subtitle:
        ax.text(0, 1.025, subtitle, transform=ax.transAxes, fontsize=8, color="#555555", va="bottom")
    ax.set_ylabel(ylabel, color=_INK, fontsize=9)
    ax.grid(axis="y", color=_GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(colors=_INK, labelsize=8)
    return fig, ax


def line_chart(title: str, ylabel: str, labels: list[str], series: list[dict], subtitle: str = "") -> bytes:
    """series: [{'name': str, 'values': [float|None per label], 'emphasis': bool, 'markers': bool}]. None leaves a gap.

    'markers' draws a dot on every value, so a value between two gaps (a single quarter) is still visible.
    """
    fig, ax = _frame(title, ylabel, subtitle)
    x = list(range(len(labels)))
    plain = 0
    for i, item in enumerate(series):
        values = [v if v is not None else float("nan") for v in item["values"]]
        strong = bool(item.get("emphasis"))
        if item.get("color"):
            color = item["color"]
        else:
            color = PALETTE[plain % len(PALETTE)]
            plain += 1
        ax.plot(
            x,
            values,
            label=item["name"],
            color=color,
            linestyle=_STYLES[(i // len(PALETTE)) % len(_STYLES)] if not strong else "-",
            linewidth=2.6 if strong else 1.3,
            marker="o" if strong or item.get("markers") else None,
            markersize=4 if strong else 3,
            alpha=1.0 if strong else 0.85,
            # Thin lines on top of the thick averages, so a supplier that equals an average stays visible.
            zorder=2 if strong else 3,
        )
    step = max(1, -(-len(labels) // 12))  # at most about 12 tick labels, however long the series is
    ticks = x[::step] if x[::step][-1:] == x[-1:] else x[::step] + x[-1:]
    ax.set_xticks(ticks)
    ax.set_xticklabels([labels[i] for i in ticks], rotation=45 if len(ticks) > 6 else 0, ha="right" if len(ticks) > 6 else "center")
    if series:
        ax.legend(fontsize=7.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=min(4, len(series)))
    return _png(fig)


def stacked_bar_chart(title: str, ylabel: str, labels: list[str], series: list[dict], subtitle: str = "") -> bytes:
    """series: [{'name': str, 'values': [float per label]}], stacked in the order given."""
    fig, ax = _frame(title, ylabel, subtitle)
    bottoms = [0.0] * len(labels)
    for i, item in enumerate(series):
        values = [v or 0.0 for v in item["values"]]
        ax.bar(labels, values, bottom=bottoms, label=item["name"], color=PALETTE[i % len(PALETTE)], width=0.7)
        bottoms = [b + v for b, v in zip(bottoms, values)]
    ax.tick_params(axis="x", rotation=45 if len(labels) > 6 else 0)
    if series:
        ax.legend(fontsize=7.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=min(4, len(series)))
    return _png(fig)


def grouped_bar_chart(title: str, ylabel: str, groups: list[str], series: list[dict], subtitle: str = "") -> bytes:
    """series: [{'name': str, 'values': [float|None per group]}], drawn side by side."""
    fig, ax = _frame(title, ylabel, subtitle)
    n = max(1, len(series))
    width = 0.8 / n
    for i, item in enumerate(series):
        offsets = [g + (i - (n - 1) / 2) * width for g in range(len(groups))]
        values = [v if v is not None else 0.0 for v in item["values"]]
        bars = ax.bar(offsets, values, width=width, label=item["name"], color=PALETTE[i % len(PALETTE)])
        for bar, raw in zip(bars, item["values"]):
            if raw is not None:
                ax.annotate(f"{raw:,.0f}", (bar.get_x() + bar.get_width() / 2, bar.get_height()), ha="center",
                            va="bottom", fontsize=7, color=_INK)
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(groups)
    if series:
        ax.legend(fontsize=7.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=min(4, len(series)))
    return _png(fig)


def is_png(data: bytes) -> bool:
    return data[:8] == b"\x89PNG\r\n\x1a\n"

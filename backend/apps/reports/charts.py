"""
Static report charts (Matplotlib, Agg backend) – bar, trend line and radar.

Colour roles follow one fixed categorical order (validated for colour-vision
deficiency on the adjacent pairlist); a district keeps its colour in every
chart because colour follows the district number, never its rank. Every
series is also named in a legend and/or direct label, so identity is never
carried by colour alone.
"""
import io
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
SINGLE = "#257de0"
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
FONT = ["Noto Sans", "Noto Sans Ethiopic", "DejaVu Sans"]

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": FONT, "font.size": 9, "axes.edgecolor": GRID,
    "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.axisbelow": True, "savefig.dpi": 200,
})


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def color_for(district_id, order):
    """order: sorted list of district ids -> stable colour slot per district."""
    try:
        return SERIES[order.index(district_id) % len(SERIES)]
    except ValueError:
        return MUTED


def composite_bar(ranking, title=""):
    """Horizontal bars of composite score, best on top, value labelled at the bar end."""
    rows = list(reversed(ranking))
    fig, ax = plt.subplots(figsize=(7, 0.45 * len(rows) + 1.0))
    vals = [float(r["composite"]) for r in rows]
    ax.barh([r["district"] for r in rows], vals, color=SINGLE, height=0.55)
    for y, (v, r) in enumerate(zip(vals, rows)):
        ax.text(v + 1, y, f"{v:.2f}%  {r['band_label']}", va="center", color=TEXT, fontsize=8)
    ax.set_xlim(0, 135)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("%")
    if title:
        ax.set_title(title, loc="left", color=TEXT, fontsize=10)
    return _png(fig)


def trend_lines(trend, names, title=""):
    """Composite per district over time: one line per district, legend + end labels."""
    order = sorted(int(k) for k in names)
    labels = [p["label"] for p in trend]
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    ids = sorted({int(k) for p in trend for k in p["values"]})
    ends = []
    for did in ids:
        ys = [float(p["values"][str(did)]) if str(did) in p["values"] else math.nan for p in trend]
        c = color_for(did, order)
        ax.plot(range(len(labels)), ys, color=c, linewidth=2, marker="o", markersize=4, label=names[str(did)])
        last = next((y for y in reversed(ys) if not math.isnan(y)), None)
        if last is not None:
            ends.append([last, names[str(did)], c])
    # direct end labels, nudged apart so they never collide
    ends.sort()
    for i in range(1, len(ends)):
        if ends[i][0] - ends[i - 1][0] < 7:
            ends[i][0] = ends[i - 1][0] + 7
    for y, name, _ in ends:
        short = name if len(name) <= 16 else name[:15] + "…"
        ax.text(len(labels) - 1 + 0.12, y, short, va="center", fontsize=7, color=TEXT)
    ax.set_xticks(range(len(labels)), labels, rotation=20, ha="right", fontsize=7)
    ax.set_ylim(0, max(125, max((e[0] for e in ends), default=0) + 5))
    ax.set_xlim(-0.2, len(labels) - 1 + 1.6)
    ax.set_ylabel("%")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=min(6, max(1, len(ids))), frameon=False,
              fontsize=7)
    if title:
        ax.set_title(title, loc="left", color=TEXT, fontsize=10)
    return _png(fig)


def radar(sectors, title=""):
    """Sector achievement profile of one district (single series)."""
    pts = [(s["name"], float(s["achievement"])) for s in sectors if s.get("achievement") is not None]
    if len(pts) < 3:
        return None
    labels, vals = zip(*pts)
    angles = [n / len(labels) * 2 * math.pi for n in range(len(labels))]
    fig = plt.figure(figsize=(4.2, 4.2))
    ax = fig.add_subplot(111, polar=True)
    ax.plot(angles + angles[:1], list(vals) + [vals[0]], color=SINGLE, linewidth=2)
    ax.fill(angles + angles[:1], list(vals) + [vals[0]], color=SINGLE, alpha=0.15)
    ax.plot(angles + angles[:1], [100] * (len(angles) + 1), color=MUTED, linewidth=0.8, linestyle="--")
    ax.set_xticks(angles, [lbl[:22] for lbl in labels], fontsize=7, color=TEXT)
    ax.set_ylim(0, 120)
    ax.set_yticks([25, 50, 75, 100], ["25", "50", "75", "100"], fontsize=6, color=MUTED)
    for a, v in zip(angles, vals):
        ax.text(a, v + 6, f"{v:.0f}", fontsize=6.5, color=TEXT, ha="center")
    if title:
        ax.set_title(title, color=TEXT, fontsize=9, pad=14)
    return _png(fig)


def qr_png(url: str) -> bytes:
    import qrcode

    img = qrcode.make(url, box_size=6, border=1)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

"""Rendering layer for the Hot Potato depreciation theory.

Each ``fig_*`` function builds one figure from the pure models in ``models.py``
and returns the matplotlib ``Figure`` (animations return the ``FuncAnimation``).
Nothing here is shown interactively or saved by default — ``render_all.py`` and
the ``__main__`` block drive saving, so the functions stay importable and
testable.

A non-interactive ("Agg") backend is selected on import so the module runs
headless (CI, web sessions) without a display.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless-safe; must precede pyplot import

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.animation import FuncAnimation  # noqa: E402

from . import models  # noqa: E402

FIGURES_DIR = Path(__file__).resolve().parent / "figures"


# --------------------------------------------------------------------------- #
# 1. Animated depreciation curves by product category
# --------------------------------------------------------------------------- #
def fig_depreciation_curves_static() -> plt.Figure:
    """Final-frame still of the depreciation curves (full 24-month sweep)."""
    t = np.linspace(0, 24, 100)
    fig, ax = plt.subplots(figsize=(12, 7))
    ax.set_xlim(0, 24)
    ax.set_ylim(0, 110)
    ax.set_xlabel("Months Since Launch", fontsize=12)
    ax.set_ylabel("Resale Value (% of Launch Price)", fontsize=12)
    ax.set_title("Hot Potato Theory: Depreciation Curves by Product Category", fontsize=14)
    ax.grid(True, alpha=0.3)
    ax.axhline(y=50, color="gray", linestyle="--", alpha=0.5, label="50% Value Threshold")
    ax.axvspan(12, 18, alpha=0.1, color="red", label="Relevance Window End")
    for name, data in models.PRODUCTS.items():
        y = models.depreciation_model(t, data["rate"])
        # Devices that have crossed the 50% "hot" line get a bolder stroke.
        crossed = y[-1] < 50
        ax.plot(t, y, lw=3.5 if crossed else 2.5, color=data["color"],
                alpha=1.0 if crossed else 0.7, label=name)
    ax.legend(loc="upper right", fontsize=9)
    fig.tight_layout()
    return fig


def fig_depreciation_curves() -> FuncAnimation:
    """Animated curves; lines thicken once they cross the 50% "hot" threshold."""
    t = np.linspace(0, 24, 100)

    fig, ax = plt.subplots(figsize=(12, 7))
    ax.set_xlim(0, 24)
    ax.set_ylim(0, 110)
    ax.set_xlabel("Months Since Launch", fontsize=12)
    ax.set_ylabel("Resale Value (% of Launch Price)", fontsize=12)
    ax.grid(True, alpha=0.3)
    ax.axhline(y=50, color="gray", linestyle="--", alpha=0.5, label="50% Value Threshold")
    ax.axvspan(12, 18, alpha=0.1, color="red", label="Relevance Window End")

    lines = {}
    for name, data in models.PRODUCTS.items():
        (line,) = ax.plot([], [], lw=2.5, color=data["color"], label=name)
        lines[name] = line
    ax.legend(loc="upper right", fontsize=9)

    def init():
        for line in lines.values():
            line.set_data([], [])
        return list(lines.values())

    def animate(frame):
        current_time = t[: frame + 1]
        for name, data in models.PRODUCTS.items():
            y_vals = models.depreciation_model(current_time, data["rate"])
            lines[name].set_data(current_time, y_vals)
            if len(y_vals) and y_vals[-1] < 50:
                lines[name].set_lw(3.5)
                lines[name].set_alpha(1.0)
            else:
                lines[name].set_lw(2.5)
                lines[name].set_alpha(0.7)
        month = int(current_time[-1]) if len(current_time) else 0
        ax.set_title(f"Hot Potato Theory: Depreciation Curves\nMonth {month}", fontsize=14)
        return list(lines.values())

    # blit=False so the title (an Axes artist, not in the returned list) updates.
    ani = FuncAnimation(
        fig, animate, frames=len(t), init_func=init, blit=False, interval=50, repeat=True
    )
    ani._fig = fig  # keep a handle for saving callers
    return ani


# --------------------------------------------------------------------------- #
# 2. The causal chain — sell-in vs sell-through and the panic that follows
# --------------------------------------------------------------------------- #
def fig_cascade() -> plt.Figure:
    r = models.simulate_cascade()
    months = range(len(r.demand))

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 10))

    ax1.plot(months, r.demand, "b-", label="Demand (Sell-Through)", lw=2.5)
    ax1.plot(months, r.inventory, "r-", label="Inventory (Sell-In)", lw=2.5)
    ax1.fill_between(
        months, r.demand, r.inventory, where=(r.inventory > r.demand),
        alpha=0.3, color="red", label="Excess Inventory (Hot Potato)",
    )
    ax1.set_ylabel("Units")
    ax1.set_title("Sell-In vs. Sell-Through: The Inventory Gap")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    ax2.plot(months, r.price, "g-", label="Price (% of Launch)", lw=2.5)
    ax2.plot(months, r.panic * 100, "orange", linestyle="--", label="Panic Factor (x100)", lw=2)
    ax2.axhline(y=50, color="red", linestyle=":", alpha=0.7, label="50% Value Threshold")
    ax2.set_xlabel("Months Since Launch")
    ax2.set_ylabel("Price / Panic")
    ax2.set_title("Price Erosion Driven by Panic and Excess Inventory")
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    fig.tight_layout()
    return fig


# --------------------------------------------------------------------------- #
# 3. New-to-used price cascade
# --------------------------------------------------------------------------- #
def fig_price_cascade() -> plt.Figure:
    prices, inventory = models.simulate_price_cascade()
    months = np.arange(len(prices))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

    ax1.plot(months, prices, "b-", lw=3)
    ax1.axvline(x=12, color="red", linestyle="--", alpha=0.7, label="New Model Launch")
    ax1.annotate(
        "~20% Overnight Drop", xy=(13, prices[13]), xytext=(15, 40),
        arrowprops=dict(facecolor="black", shrink=0.05),
    )
    ax1.set_xlabel("Months")
    ax1.set_ylabel("Used Price (% of Original)")
    ax1.set_title("New-to-Used Price Cascade")
    ax1.grid(True, alpha=0.3)
    ax1.legend()

    ax2.plot(months, inventory, "g-", lw=3)
    ax2.axvline(x=12, color="red", linestyle="--", alpha=0.7)
    ax2.annotate(
        "Trade-in Flood", xy=(13, inventory[13]), xytext=(15, 130),
        arrowprops=dict(facecolor="black", shrink=0.05),
    )
    ax2.set_xlabel("Months")
    ax2.set_ylabel("Used Inventory (Indexed)")
    ax2.set_title("Secondary Market Inventory Surge")
    ax2.grid(True, alpha=0.3)

    fig.tight_layout()
    return fig


# --------------------------------------------------------------------------- #
# 4. OEM cooling mechanisms
# --------------------------------------------------------------------------- #
def fig_cooling_mechanisms() -> plt.Figure:
    months = np.arange(0, 24)
    curves = models.cooling_curves(months)
    # (colour, linewidth, linestyle) per curve.
    styles = {
        "No Intervention (Android)": ("red", 2.5, "-"),
        "+ Price Protection": ("orange", 2.0, "--"),
        "+ SPIFFs": ("gold", 2.0, "-."),
        "+ MAP Policy": ("green", 2.0, ":"),
        "Combined Effect (Apple-like)": ("blue", 3.0, "-"),
    }

    fig, ax = plt.subplots(figsize=(12, 7))
    for name, y in curves.items():
        color, lw, ls = styles[name]
        ax.plot(months, y, color=color, lw=lw, linestyle=ls, label=name)

    ax.axhline(y=50, color="gray", linestyle="--", alpha=0.5, label="50% Threshold")
    ax.axvspan(12, 18, alpha=0.1, color="red", label="Relevance Window")
    ax.set_xlabel("Months Since Launch")
    ax.set_ylabel("Resale Value (% of Launch Price)")
    ax.set_title("OEM Cooling Mechanisms: Depreciation Curve Shaping")
    ax.legend(loc="upper right", fontsize=10)
    ax.grid(True, alpha=0.3)
    ax.annotate(
        "Apple-like curve: 65-75% retention at 12 months",
        xy=(12, curves["Combined Effect (Apple-like)"][12]), xytext=(14, 80),
        arrowprops=dict(facecolor="black", shrink=0.05),
    )
    fig.tight_layout()
    return fig


# --------------------------------------------------------------------------- #
# 5. Buyback contract
# --------------------------------------------------------------------------- #
def fig_buyback_contract() -> plt.Figure:
    r = models.simulate_buyback_contract()
    n = range(len(r.inventory))

    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))

    ax1.plot(r.inventory, "r-", lw=2.5, label="Inventory")
    ax1.plot(r.demand, "b-", lw=2.5, label="Demand")
    ax1.fill_between(n, r.demand, r.inventory, where=(r.inventory > r.demand), alpha=0.3, color="red")
    ax1.set_title("Inventory Management with Buyback")
    ax1.set_ylabel("Units")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    ax2.plot(r.price, "g-", lw=2.5, label="With Buyback (defended)")
    ax2.plot(r.price_no_buyback, color="gray", lw=2.0, linestyle="--", label="No Intervention")
    ax2.axhline(y=60, color="red", linestyle=":", alpha=0.7, label="Buyback Trigger Floor")
    ax2.set_title("Price Stability from Buyback Support")
    ax2.set_ylabel("Price (% of Launch)")
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    ax3.bar(list(n), r.buyback, color="purple", alpha=0.7)
    ax3.set_title("Buyback Activity (Units Repurchased)")
    ax3.set_xlabel("Month")
    ax3.set_ylabel("Units")
    ax3.grid(True, alpha=0.3)

    ax4.plot(r.recovery, "orange", lw=2.5)
    ax4.set_title("OEM Value Recovery from Buybacks")
    ax4.set_xlabel("Month")
    ax4.set_ylabel("Recovered Value ($)")
    ax4.grid(True, alpha=0.3)

    fig.tight_layout()
    return fig


# --------------------------------------------------------------------------- #
# 6. Strategic reserve
# --------------------------------------------------------------------------- #
def fig_strategic_reserve() -> plt.Figure:
    price, intervention = models.simulate_strategic_reserve()
    n = range(len(price))

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8))

    ax1.plot(price, "b-", lw=2.5, label="Resale Price")
    ax1.axhline(y=65, color="red", linestyle="--", alpha=0.7, label="Intervention Floor")
    ax1.axvline(x=12, color="gray", linestyle="--", alpha=0.5, label="Shock Event")
    ax1.fill_between(n, 65, price, where=(np.asarray(price) > 65), alpha=0.3, color="green", label="Defended Zone")
    ax1.set_ylabel("Price (% of Launch)")
    ax1.set_title("Strategic Reserve: Defending the Price Floor")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    ax2.bar(list(n), intervention, color="purple", alpha=0.7)
    ax2.set_xlabel("Months Since Launch")
    ax2.set_ylabel("Intervention Intensity")
    ax2.set_title("Intervention Activity (Buybacks)")
    ax2.grid(True, alpha=0.3)

    fig.tight_layout()
    return fig


# --------------------------------------------------------------------------- #
# Driver
# --------------------------------------------------------------------------- #
#: Static figures: name -> builder. Saved as PNG.
STATIC_FIGURES = {
    "02_cascade": fig_cascade,
    "03_price_cascade": fig_price_cascade,
    "04_cooling_mechanisms": fig_cooling_mechanisms,
    "05_buyback_contract": fig_buyback_contract,
    "06_strategic_reserve": fig_strategic_reserve,
}


def render_all(out_dir: Path | None = None, gif: bool = True) -> list[Path]:
    """Render every figure to ``out_dir`` (default ``figures/``). Returns paths."""
    out_dir = Path(out_dir) if out_dir else FIGURES_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    # Depreciation curves: a final-frame still (PNG) plus the animation (GIF).
    still = fig_depreciation_curves_static()
    png = out_dir / "01_depreciation_curves.png"
    still.savefig(png, dpi=110)
    plt.close(still)
    written.append(png)
    if gif:
        try:
            from matplotlib.animation import PillowWriter

            ani = fig_depreciation_curves()
            gif_path = out_dir / "01_depreciation_curves.gif"
            ani.save(gif_path, writer=PillowWriter(fps=20))
            plt.close(ani._fig)
            written.append(gif_path)
        except Exception as exc:  # pragma: no cover - environment dependent
            print(f"  (skipped GIF: {exc})")

    for name, builder in STATIC_FIGURES.items():
        fig = builder()
        path = out_dir / f"{name}.png"
        fig.savefig(path, dpi=110)
        plt.close(fig)
        written.append(path)

    return written


if __name__ == "__main__":
    for p in render_all():
        print(f"wrote {p}")

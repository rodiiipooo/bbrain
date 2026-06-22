"""Numerical models behind the Hot Potato depreciation theory.

Every function here is pure: it takes parameters and returns numpy arrays, with
no plotting and no global state. The plotting layer (``plots.py``) and the tests
(``tests/test_models.py``) both consume these, so the maths lives in exactly one
place.

The "Hot Potato" framing: a freshly launched device is a hot potato passed down
the channel. Oversupply makes it hot, a self-reinforcing rush to offload makes
it hotter, and OEM channel incentives are deployed to cool it back down. The
depreciation curve is the scoreboard.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# --------------------------------------------------------------------------- #
# Product catalogue
# --------------------------------------------------------------------------- #
# ``rate`` is the characteristic year-one depreciation rate; ``color`` is the
# plotting colour. Apple-managed categories sit low; open-channel Android and
# wearables sit high.
PRODUCTS: dict[str, dict] = {
    "iPhone Pro": {"rate": 0.30, "color": "#2C3E50"},
    "Android Flagship": {"rate": 0.55, "color": "#E74C3C"},
    "iPad": {"rate": 0.25, "color": "#3498DB"},
    "Samsung Tablet": {"rate": 0.55, "color": "#F39C12"},
    "Apple Watch": {"rate": 0.55, "color": "#2ECC71"},
    "Android Watch": {"rate": 0.70, "color": "#9B59B6"},
}


def depreciation_model(
    t: np.ndarray | float,
    rate: float,
    launch_price: float = 100.0,
    decay_factor: float = 1.2,
) -> np.ndarray:
    """Resale value over time under an accelerating exponential decay.

    ``t`` is in months; ``rate`` is the per-product year-one rate. The result is
    expressed as a percentage of the launch price.
    """
    t = np.asarray(t, dtype=float)
    return launch_price * np.exp(-decay_factor * rate * t / 12.0)


# --------------------------------------------------------------------------- #
# 2. The causal chain — how the potato gets hot
# --------------------------------------------------------------------------- #
@dataclass
class CascadeResult:
    demand: np.ndarray
    inventory: np.ndarray
    price: np.ndarray
    panic: np.ndarray


def simulate_cascade(
    initial_demand: float = 100.0,
    inventory: float = 20.0,
    demand_decay: float = 0.06,
    sellin_decay: float = 0.045,
    panic_multiplier: float = 0.012,
    price_erosion: float = 0.085,
    months: int = 24,
) -> CascadeResult:
    """The self-reinforcing panic that accelerates depreciation.

    True consumer demand (sell-through) decays as early adopters saturate. The
    OEM keeps shipping into the channel (sell-in) on an optimistic, slower-tapering
    forecast, so it *over-ships*: every month the channel absorbs more than it
    clears and an inventory overhang accumulates. That overhang is the heat — it
    drives panic discounting, which erodes price faster than demand alone would,
    a self-fulfilling slide through the relevance window.
    """
    demand = np.zeros(months)
    inventory_level = np.zeros(months)
    price = np.zeros(months)
    panic = np.zeros(months)

    demand[0] = initial_demand
    inventory_level[0] = inventory
    price[0] = 100.0

    for i in range(1, months):
        # True sell-through decays with saturation.
        demand[i] = initial_demand * np.exp(-demand_decay * i)
        # OEM over-ships: sell-in tapers more slowly than demand falls.
        sell_in = initial_demand * np.exp(-sellin_decay * i)
        # Overhang accumulates: what arrives minus what clears.
        inventory_level[i] = max(0.0, inventory_level[i - 1] + sell_in - demand[i])

        # Panic scales with the prior month's excess inventory.
        panic[i] = panic_multiplier * max(0.0, inventory_level[i - 1] - demand[i - 1])

        if inventory_level[i] > 0:
            excess_ratio = max(0.0, (inventory_level[i] - demand[i]) / inventory_level[i])
        else:
            excess_ratio = 0.0
        price[i] = max(10.0, price[i - 1] - price_erosion * 100 * excess_ratio - panic[i])

    return CascadeResult(demand, inventory_level, price, panic)


# --------------------------------------------------------------------------- #
# 3. The price cascade — new-to-used contagion
# --------------------------------------------------------------------------- #
def simulate_price_cascade(
    new_launch_month: int = 12,
    pre_launch_price: float = 70.0,
    new_price: float = 100.0,
    cascade_effect: float = 0.2,
    months: int = 24,
) -> tuple[np.ndarray, np.ndarray]:
    """A new launch instantly reprices the entire used market.

    Returns ``(used_price, used_inventory)``. The new model anchors buyer
    expectations downward and trade-ins flood the secondary market.
    """
    prices = np.zeros(months)
    used_inventory = np.zeros(months)

    prices[:new_launch_month] = pre_launch_price
    used_inventory[:new_launch_month] = 100.0

    for i in range(new_launch_month, months):
        cascade_drop = cascade_effect * (new_price - prices[i - 1]) / new_price
        prices[i] = max(20.0, prices[i - 1] * (1 - cascade_drop * 0.5))

        trade_in_flow = 20 if i == new_launch_month else 5
        used_inventory[i] = used_inventory[i - 1] - 10 + trade_in_flow

    return prices, used_inventory


# --------------------------------------------------------------------------- #
# 4. OEM cooling mechanisms — curve shaping
# --------------------------------------------------------------------------- #
def cooling_curves(months: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """Depreciation curves with and without OEM interventions.

    Each intervention shaves the effective decay factor; combining them produces
    the shallow, Apple-like curve.
    """
    if months is None:
        months = np.arange(0, 24)
    base_rate = 0.55
    factors = {
        "No Intervention (Android)": 0.5,
        "+ Price Protection": 0.4,
        "+ SPIFFs": 0.45,
        "+ MAP Policy": 0.42,
        "Combined Effect (Apple-like)": 0.25,
    }
    return {
        name: 100 * np.exp(-factor * base_rate * months / 12)
        for name, factor in factors.items()
    }


# --------------------------------------------------------------------------- #
# 5. The OEM as buyer of last resort — buyback contract
# --------------------------------------------------------------------------- #
@dataclass
class BuybackResult:
    inventory: np.ndarray
    demand: np.ndarray
    price: np.ndarray
    price_no_buyback: np.ndarray  # counterfactual: same channel, no intervention
    buyback: np.ndarray
    recovery: np.ndarray


def simulate_buyback_contract(
    months: int = 24,
    inventory: float = 20.0,
    demand_decay: float = 0.05,
    buyback_trigger: float = 0.6,
    buyback_price: float = 0.4,
) -> BuybackResult:
    """Inventory dynamics when the OEM buys back stale units.

    The channel is deliberately overstuffed: the OEM front-loads sell-in beyond
    consumer sell-through, so an inventory overhang builds and erodes price. The
    buyback is a *capped option* that triggers only when inventory overhangs
    demand **and** price has breached the trigger floor. It is priced off
    recovery value (``buyback_price``), so the OEM never overpays.

    ``price`` is the defended series; ``price_no_buyback`` is the counterfactual
    run of the identical channel with the intervention switched off, so the two
    can be plotted against each other.
    """
    inventory_level = np.zeros(months)
    demand = np.zeros(months)
    price = np.zeros(months)
    price_cf = np.zeros(months)  # counterfactual price (no buyback)
    inv_cf = np.zeros(months)
    buyback_usage = np.zeros(months)
    oem_recovery = np.zeros(months)

    inventory_level[0] = inv_cf[0] = inventory
    demand[0] = 25.0
    price[0] = price_cf[0] = 100.0

    def excess(inv: float, dem: float) -> float:
        return max(0.0, (inv - dem) / inv) if inv > 0 else 0.0

    for i in range(1, months):
        demand[i] = demand[i - 1] * (1 - demand_decay)
        # Front-loaded sell-in that outruns decaying demand: the OEM keeps
        # pushing units while the relevance window closes, so an overhang builds.
        sell_in = 40.0 * np.exp(-0.10 * i)

        # --- Counterfactual channel (no intervention) ---
        sell_through_cf = min(demand[i - 1], inv_cf[i - 1])
        inv_cf[i] = max(0.0, inv_cf[i - 1] - sell_through_cf + sell_in)
        price_cf[i] = max(20.0, price_cf[i - 1] - 6 * excess(inv_cf[i], demand[i]))

        # --- Defended channel (with buyback option) ---
        sell_through = min(demand[i - 1], inventory_level[i - 1])
        inventory_level[i] = max(0.0, inventory_level[i - 1] - sell_through + sell_in)
        price[i] = max(20.0, price[i - 1] - 6 * excess(inventory_level[i], demand[i]))

        # Capped option: fires only on overhang AND a breached price floor.
        if inventory_level[i] > demand[i] * 1.2 and price[i] < buyback_trigger * 100:
            buyback_qty = max(0.0, min(10.0, inventory_level[i] - demand[i] * 1.1))
            inventory_level[i] = max(0.0, inventory_level[i] - buyback_qty)
            buyback_usage[i] = buyback_qty
            oem_recovery[i] = buyback_qty * buyback_price * 100
            # Pulling stale units out lets price recover toward the floor.
            price[i] = min(buyback_trigger * 100 + 5, price[i] + 0.5 * buyback_qty)

    return BuybackResult(
        inventory_level, demand, price, price_cf, buyback_usage, oem_recovery
    )


# --------------------------------------------------------------------------- #
# 6. The strategic reserve — defending a price floor
# --------------------------------------------------------------------------- #
def simulate_strategic_reserve(
    months: int = 24,
    shock_month: int = 12,
    shock_drop: float = 30.0,
    intervention_threshold: float = 65.0,
) -> tuple[np.ndarray, np.ndarray]:
    """OEM defends a residual-value floor like a central bank defends a peg.

    Returns ``(price, intervention)``. The reserve buys opportunistically when
    residual value breaches the threshold — never on a published schedule, which
    would be front-runnable.
    """
    price = np.zeros(months)
    intervention = np.zeros(months)

    price[:shock_month] = 80 - np.arange(shock_month) * 0.5
    price[shock_month] = price[shock_month - 1] - shock_drop

    for i in range(shock_month + 1, months):
        natural_move = -0.5 if i < shock_month + 3 else 0.3
        if price[i - 1] < intervention_threshold:
            intervention[i] = 2.0
            price[i] = min(price[i - 1] + intervention[i] + natural_move, intervention_threshold + 5)
        else:
            price[i] = price[i - 1] + natural_move
        price[i] = max(10.0, price[i])

    return price, intervention

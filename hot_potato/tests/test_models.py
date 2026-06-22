"""Smoke + invariant tests for the Hot Potato models and rendering.

Kept under ``hot_potato/tests`` (not the repo's top-level ``tests/``) so the
default ``pytest`` run for the bbrain engine — which has no numpy/matplotlib
dependency — stays green. Run these explicitly:

    pip install -r hot_potato/requirements.txt
    pytest hot_potato/tests
"""

from __future__ import annotations

import numpy as np
import pytest

from hot_potato import models


def test_depreciation_monotonic_and_bounded():
    t = np.linspace(0, 24, 50)
    y = models.depreciation_model(t, rate=0.55)
    assert y[0] == pytest.approx(100.0)
    assert np.all(np.diff(y) <= 0)  # never appreciates
    assert np.all(y > 0)


def test_depreciation_rate_ordering():
    # A higher decay rate must always retain less value at 12 months.
    t = 12.0
    iphone = models.depreciation_model(t, models.PRODUCTS["iPhone Pro"]["rate"])
    android_watch = models.depreciation_model(t, models.PRODUCTS["Android Watch"]["rate"])
    assert iphone > android_watch


def test_cascade_builds_overhang_and_erodes_price():
    r = models.simulate_cascade()
    # Sell-in over-ships, so inventory eventually exceeds demand (the overhang).
    assert np.any(r.inventory > r.demand)
    # Panic is non-negative and price stays within sane bounds.
    assert np.all(r.panic >= 0)
    assert r.price[0] == pytest.approx(100.0)
    assert r.price.min() >= 10.0
    # Price crosses the 50% "hot" line by the end of the run.
    assert r.price[-1] < 50.0


def test_price_cascade_overnight_drop_at_launch():
    prices, inventory = models.simulate_price_cascade()
    # Flat before launch, then a drop once the new model lands.
    assert prices[11] == pytest.approx(prices[0])
    assert prices[12] < prices[11]
    # Trade-ins spike used inventory at launch.
    assert inventory[12] > inventory[11]


def test_cooling_curves_combined_retains_most_value():
    curves = models.cooling_curves()
    at12 = {name: y[12] for name, y in curves.items()}
    assert at12["Combined Effect (Apple-like)"] == max(at12.values())
    assert at12["No Intervention (Android)"] == min(at12.values())


def test_buyback_fires_and_defends_floor():
    r = models.simulate_buyback_contract()
    # The capped option is actually exercised.
    assert r.buyback.sum() > 0
    # Recovery accrues only where buybacks happen.
    assert np.all((r.recovery > 0) == (r.buyback > 0))
    # The defended price ends materially above the un-intervened counterfactual.
    assert r.price[-1] > r.price_no_buyback[-1]


def test_strategic_reserve_defends_threshold():
    price, intervention = models.simulate_strategic_reserve()
    # The shock pushes price below the floor...
    assert price[12] < 65
    # ...but intervention fires and recovers it to the defended threshold.
    assert intervention.sum() > 0
    assert price[-1] >= 65


def test_render_all_writes_figures(tmp_path):
    # Importing plots selects the Agg backend; rendering must be headless-safe.
    from hot_potato import plots

    written = plots.render_all(out_dir=tmp_path, gif=False)
    assert written, "expected at least one figure"
    for path in written:
        assert path.exists() and path.stat().st_size > 0

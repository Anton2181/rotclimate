"""Conserved standing forage and cut hay under a fixed collection rule."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .food_stocks import periodic_food_year


@dataclass
class WinterFeed:
    fresh: np.ndarray
    standing: np.ndarray
    hay: np.ndarray
    unmet: np.ndarray
    weathered: np.ndarray
    hay_lost: np.ndarray
    hay_overflow: np.ndarray
    standing_start: np.ndarray
    standing_end: np.ndarray


def standing_feed(surplus, need, access, retention):
    """Repeat an annual standing reserve with a monthly accessible fraction."""
    tolerance = 1e-10 * np.maximum(1., surplus.sum(axis=0))
    stock = np.zeros(need.shape[1:], dtype=float)
    for _ in range(128):
        start = stock.copy()
        for add, demand, open_fraction in zip(surplus, need, access):
            eaten = np.minimum(demand, open_fraction * stock)
            stock = retention * (stock + add - eaten)
        if np.all(np.abs(stock - start) <= tolerance):
            break
    else:
        raise ValueError("The repeating standing reserve did not converge")

    beginning = stock.copy()
    eaten = np.empty_like(need)
    weathered = np.zeros_like(stock)
    for i, (add, demand, open_fraction) in enumerate(zip(surplus, need, access)):
        eaten[i] = np.minimum(demand, open_fraction * stock)
        available = stock + add - eaten[i]
        stock = retention * available
        weathered += available - stock
    np.testing.assert_allclose(beginning + surplus.sum(0), stock + eaten.sum(0) + weathered,
                               rtol=2e-12, atol=1e-9)
    return eaten, weathered, beginning, stock


def winter_feed(growth, demand, access, *, cut_fraction, hay_capacity, standing_retention, annual_hay_loss):
    """Eat fresh growth, then available standing forage, then available hay.

    Fresh surplus is split once. Standing feed is bounded by the usable share
    of beginning stock. Any standing or hay stock remaining after feeding
    incurs its own loss. The two inventories each repeat across years.
    """
    growth, demand, access = np.broadcast_arrays(np.asarray(growth, float), np.asarray(demand, float), np.asarray(access, float))
    if (growth.ndim < 1 or growth.shape[0] != 12 or not all(np.isfinite(v).all() for v in (growth, demand, access))
            or np.any((growth < 0) | (demand < 0) | (access < 0) | (access > 1))):
        raise ValueError("Twelve nonnegative growth and demand bins and valid access fractions are required")
    if not (0 <= cut_fraction <= 1 and 0 < standing_retention < 1):
        raise ValueError("Cutting fractions must be in [0, 1] and standing retention in (0, 1)")
    fresh = np.minimum(growth, demand)
    surplus, remaining = growth - fresh, demand - fresh
    cut = surplus * cut_fraction
    grazed, weathered, start, end = standing_feed(surplus - cut, remaining, access, standing_retention)
    ledger = periodic_food_year(cut, remaining - grazed, hay_capacity, loss_fraction_year=annual_hay_loss,
                                step_days=365. / 12., record=True)
    hay = remaining - grazed - ledger.unmet_path
    return WinterFeed(fresh, grazed, hay, ledger.unmet_path, weathered, ledger.spoiled, ledger.overflow, start, end)

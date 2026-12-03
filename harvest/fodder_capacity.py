"""Maximum constant dry-matter intake with a finite, per-area feed store."""
from __future__ import annotations

import numpy as np


def maximum_monthly_feed(supply, capacity, *, annual_loss):
    """Solve the repeating 12-bin food ledger for the greatest constant intake.

    New growth can feed the current bin first. Unused forage can fill the store
    up to capacity, with spoilage charged before the next bin. Extra feed is
    lost from the account. The estimate assumes any usable surplus can be cut.
    """
    forage = np.asarray(supply, float)
    if forage.ndim < 1 or forage.shape[0] != 12 or not np.isfinite(forage).all() or np.any(forage < 0):
        raise ValueError("Twelve finite nonnegative forage bins are required")
    store = np.broadcast_to(np.asarray(capacity, float), forage.shape[1:])
    if not np.isfinite(store).all() or np.any(store < 0) or not np.isfinite(annual_loss) or not 0 <= annual_loss < 1:
        raise ValueError("Storage capacity and annual loss must be finite and in range")
    retention = np.exp(np.log1p(-annual_loss) / len(forage))
    carry = store * retention
    cumulative = np.zeros_like(forage)
    weight = 0.
    best = np.full(forage.shape[1:], np.inf)
    for offset in range(len(forage)):
        # In a window beginning with a full store, divide each later demand and
        # harvest by retention to bring it back to the start of the window.
        factor = retention ** -offset
        cumulative += factor * np.roll(forage, -offset, axis=0)
        weight += factor
        best = np.minimum(best, (cumulative.min(0) + carry) / weight)
    # A full store cannot recur if the discounted repeated year is itself
    # short. Bounds for longer windows follow from the one-year recurrence.
    return np.minimum(best, cumulative.min(0) / weight)

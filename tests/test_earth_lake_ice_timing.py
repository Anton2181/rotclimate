"""Verify climate seasons wrap across January and use distinct thermal thresholds."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from earth_lake_ice_timing import air_reference, daily_climate, degree_days, temp_sums


def test_winter_reaches_across_calendar_year_seam():
    monthly = np.array([-12, -9, -4, 3, 10, 14, 17, 15, 11, 6, 0, -7], dtype=float)[:, None]
    daily = daily_climate(monthly)
    m, d = air_reference(monthly, daily)
    np.testing.assert_array_equal(m[0], [92, 243])
    ice = degree_days(temp_sums(daily), [40., 80.])
    assert 92 < ice[0, 0] < 153
    assert 243 < ice[0, 1] < 304
    assert (ice[0] > d[0]).all()


def test_no_freeze_without_accumulated_cold():
    daily = daily_climate(np.full((12, 1), 4.))
    result = degree_days(temp_sums(daily), [1., 1.])
    assert np.isnan(result).all()

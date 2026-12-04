"""Check the different consequences of ice-free, partial and unobserved winters."""
from datetime import date
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from earth_satellite_lake_ice_windows import month_bounds, season_spans


def test_zero_ice_is_distinct_from_missing_endpoints():
    months = month_bounds(2003)
    empty = [np.nan] * 6
    np.testing.assert_array_equal(season_spans(0, empty, months), np.zeros((2, 12)))
    assert season_spans(1, empty, months) is None
    assert season_spans(2, empty, months) is None


def test_inclusive_spans_cross_new_year_and_include_leap_day():
    zero = date(2003, 1, 1)
    start, freeze, thaw, end = [(day - zero).days + 1 for day in
                                (date(2003, 12, 31), date(2004, 1, 1), date(2004, 2, 29), date(2004, 3, 1))]
    months = month_bounds(2003)
    complete = season_spans(2, [start, freeze, thaw, end, 62, 60], months)
    np.testing.assert_array_equal(complete[:, 4:8], [[1, 31, 29, 1], [0, 31, 29, 0]])
    np.testing.assert_array_equal(complete.sum(1), [62, 60])
    partial = season_spans(1, [start, np.nan, np.nan, end, 62, np.nan], months)
    np.testing.assert_array_equal(partial.sum(1), [62, 0])
    with pytest.raises(ValueError, match="duration disagree"):
        season_spans(2, [start, freeze, thaw, end, 62, 59], months)

from scripts.earth_roads_and_administrative_tiers import (
    ADMIN, POPULATION, ROAD, SETTLEMENT, contemporary_cohort, threshold_label, upward_windows,
)


def test_transition_requires_disjoint_consistent_intervals():
    assert upward_windows([(1, 10, 0), (3, 5, 0), (11, 12, 1)]) == [(10, 11)]
    assert upward_windows([(1, 8, 0), (8, 12, 1)]) == []
    assert upward_windows([(1, 10, 1)]) == []
    assert threshold_label((3, 5), 4) is None


def test_overlapping_parent_scope_cannot_rescue_disjoint_explicit_records():
    polity = ("id", 1)
    scopes = {polity: dict(start_year=1, end_year=100, seshat_region="region")}

    def row(lo, hi, start=None, end=None):
        return dict(value_from=lo, value_to=hi, year_from=start, year_to=end,
                    is_disputed=False, is_uncertain=False)

    entries = {polity: {ADMIN: [row(4, 5, 51, 100)], ROAD: [row("P", None, 1, 50)],
                        SETTLEMENT: [row(2, 4)], POPULATION: [row(100, 200)]}}
    args = (scopes, entries, {"region": "macro"}, {"P": 1}, 4)
    data, excluded = contemporary_cohort(*args)
    assert not data and excluded == {"no_eligible_overlapping_scope": 1}

    entries[polity][ROAD][0]["year_to"] = 51
    data, excluded = contemporary_cohort(*args)
    assert data == [("macro", 1, (100, 200), (2, 4), 1, 2)]
    assert not excluded

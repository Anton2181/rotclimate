"""Protect the ration calculation and keyed town joins."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from stage_center_support import combine


def test_town_contacts_join_to_the_matching_harvest_records():
    coords = dict(row="3", column="4")
    town = dict(id="a", name="A", residents_central="40", **coords)
    contact = dict(town_id="a", former_steppe_target="1", matched_comparison_id="b",
                   year_round_at_4_days_each_way="2", best_two_months_at_4_days_each_way="5", **coords)
    cereal = dict(town_id="a", former_steppe_target="1", annual_need_kcal="120", **coords,
                  **{f"bin_{i:02d}_unmet_kcal": "0" for i in range(1, 13)})
    records = [dict(cereal, scenario="harvest_365", bin_08_unmet_kcal="1"),
               dict(cereal, scenario="harvest_90", bin_01_unmet_kcal="9")]
    [actual] = combine(records, [contact], [town])
    assert actual["lowest_month_share_store_365"] == pytest.approx(.9)
    assert actual["lowest_month_share_store_90"] == pytest.approx(.1)
    assert actual["year_round_peers"] == 2
    assert actual["best_two_month_peers"] == 5
    with pytest.raises(ValueError, match="Town coordinates disagree"):
        combine(records, [dict(contact, column="6")], [town])
    with pytest.raises(ValueError, match="town IDs must agree"):
        combine(records[:1], [contact], [town])

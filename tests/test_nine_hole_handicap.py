from datetime import datetime, timedelta, timezone

import pytest

from analytics import handicap as hcap
from tests.analytics_builders import course, par_round, round_
from models.hole_layout import BACK_NINE, FRONT_NINE
from models.tee import TeeRating

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def nine(over=0, *, rating=36.0, slope=113, day=0):
    return par_round(holes=FRONT_NINE, over=over, course_obj=course(9, rating=rating, slope=slope),
                     tee_box="Blue", round_id=f"nine-{day}", date=START + timedelta(days=day))


def eighteen(over, day):
    return par_round(over=over, course_obj=course(18, rating=72.0, slope=113),
                     tee_box="Blue", round_id=f"full-{day}", date=START + timedelta(days=day))


def test_usga_example_uses_the_index_before_the_nine():
    played = nine(over=5, rating=33.8)
    row = hcap.handicap_trend([played], seed_handicap=14.0)[0]

    assert row["differential"] == 15.7
    assert row["handicap_index"] == 14.0


@pytest.mark.parametrize(("rating", "seed", "expected"), [(36.04, 10.1, 6.5), (39.05, 0.0, -1.5), (39.06, 0.0, -1.6)])
def test_nine_is_unrounded_until_combined_and_negative_ties_round_toward_zero(rating, seed, expected):
    assert hcap.handicap_trend([nine(rating=rating)], seed_handicap=seed)[0]["differential"] == expected


def test_bootstrap_nines_are_combined_before_rounding():
    trend = hcap.handicap_trend([nine(rating=35.96), nine(rating=35.96, day=1)])

    assert trend[-1]["differential"] == 0.1
    assert trend[-1]["handicap_index"] is None


def test_mixed_formats_reach_the_first_index_at_fifty_four_holes():
    rounds = [eighteen(10, 0), nine(over=4, day=1), nine(over=6, day=2), eighteen(12, 3)]

    assert hcap.handicap_index(rounds[:3]) is None
    assert hcap.handicap_index(rounds) == 8.0
    assert [r["handicap_index"] for r in hcap.handicap_trend(rounds)] == [None, None, None, 8.0]
    assert hcap.handicap_index(list(reversed(rounds))) == 8.0


def test_an_unpaired_nine_uses_the_new_index_without_leaking_into_earlier_trend_points():
    rounds = [nine(over=4), eighteen(10, 1), eighteen(12, 2), eighteen(14, 3)]
    trend = hcap.handicap_trend(rounds)

    assert [row["handicap_index"] for row in trend] == [None, None, None, 8.5]
    assert trend[0]["differential"] == 9.5
    assert hcap.handicap_index(rounds) == 8.5


def test_each_nine_uses_the_previous_index_and_bootstrap_pairs_stay_fixed():
    rounds = [nine(over=6, day=day) for day in range(6)] + [nine(day=6), nine(day=7)]
    trend = hcap.handicap_trend(rounds)

    assert [row["differential"] for row in trend[-2:]] == [6.5, 4.3]
    assert trend[-1]["handicap_index"] == 4.3
    assert [row["differential"] for row in trend[:6]] == [None, 12.0, None, 12.0, None, 12.0]


def test_a_back_nine_uses_its_own_rating_and_an_unlinked_nine_uses_played_par():
    layout = course(18, rating=72.0, slope=113)
    layout.tees[0].ratings = [TeeRating(hole_numbers=BACK_NINE, course_rating=37.0, slope_rating=113)]
    back = par_round(holes=BACK_NINE, over=5, course_obj=layout, tee_box="Blue", intended=BACK_NINE)
    unlinked = round_({n: {"strokes": 4, "par_played": 4} for n in BACK_NINE}, intended=BACK_NINE)

    assert hcap.handicap_trend([back], seed_handicap=14.0)[0]["differential"] == 12.5
    assert hcap.handicap_trend([unlinked], seed_handicap=14.0)[0]["differential"] == 8.5


def test_incomplete_and_unknown_par_nines_do_not_enter_the_index():
    incomplete = round_({n: {"strokes": 4, "par_played": 4} for n in FRONT_NINE[:-1]}, intended=FRONT_NINE)
    unknown = round_({n: {"strokes": 4} for n in FRONT_NINE}, intended=FRONT_NINE)

    assert [r["differential"] for r in hcap.handicap_trend([incomplete, unknown], seed_handicap=14.0)] == [None, None]

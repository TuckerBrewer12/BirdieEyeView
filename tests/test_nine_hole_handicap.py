from datetime import datetime, timedelta, timezone

import pytest

from analytics import handicap as hcap
from models import Course, Hole, Tee
from models.hole_layout import BACK_NINE, FRONT_NINE, FULL_ROUND
from models.tee import TeeRating
from tests.analytics_builders import PARS_18, course, par_round, round_

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def nine(over=0, *, rating=36.0, slope=113, day=0):
    return par_round(holes=FRONT_NINE, over=over, course_obj=course(9, rating=rating, slope=slope),
                     tee_box="Blue", round_id=f"nine-{day}", date=START + timedelta(days=day))


def eighteen(over, day, *, rating=72.0, slope=113):
    return par_round(over=over, course_obj=course(18, rating=rating, slope=slope),
                     tee_box="Blue", round_id=f"full-{day}", date=START + timedelta(days=day))


def eighteen_hole_tee_only(*, rating=72.0, slope=113, front=None, back=400):
    front = front if front is not None else {n: 400 for n in FRONT_NINE}
    yards = {**front, **({n: back for n in BACK_NINE} if back is not None else {})}
    return Course(id="split", name="Split Links", total_holes=18,
                  holes=[Hole(number=n, par=p, handicap=n) for n, p in PARS_18.items()],
                  tees=[Tee(color="Blue", course_rating=rating, slope_rating=slope, hole_yardages=yards)])


SHORT_FRONT = {n: 355 for n in range(1, 9)} | {9: 360}


def differentials(rounds, **seed):
    return [row["differential"] for row in hcap.handicap_trend(rounds, **seed)]


def indexes(rounds, **seed):
    return [row["handicap_index"] for row in hcap.handicap_trend(rounds, **seed)]


def test_rule_5_1b_usga_example_index_14_and_a_41_on_33_8_gives_15_7():
    played = nine(over=5, rating=33.8)
    row = hcap.handicap_trend([played], seed_handicap=14.0)[0]

    assert row["differential"] == 15.7
    assert row["handicap_index"] == 14.0


def test_rule_5_1b_scales_the_nine_by_its_slope_before_adding_the_expected_score():
    played = nine(over=5, rating=33.8, slope=125)
    window = hcap.index_window([played], seed_handicap=14.0)
    [details] = window["nine_details"].values()

    assert details["nine_differential"] == pytest.approx(113 / 125 * 7.2)
    assert differentials([played], seed_handicap=14.0) == [15.0]


@pytest.mark.parametrize(("seed", "expected", "differential"), [
    (14.0, 8.5, 8.5), (11.5, 7.25, 7.3), (0.0, 1.5, 1.5), (25.3, 14.15, 14.2), (-2.0, 0.5, 0.5),
])
def test_the_expected_nine_is_half_the_index_plus_1_5_at_any_index(seed, expected, differential):
    window = hcap.index_window([nine()], seed_handicap=seed)
    [details] = window["nine_details"].values()

    assert (details["estimate_index"], details["expected"]) == (seed, pytest.approx(expected))
    assert differentials([nine()], seed_handicap=seed) == [differential]


def test_a_plus_index_adds_its_small_expected_nine_to_a_nine_under_the_rating():
    assert differentials([nine(over=-1)], seed_handicap=-2.0) == [-0.5]


@pytest.mark.parametrize(("value", "rounded"), [
    (-1.54, -1.5), (-1.55, -1.5), (-1.56, -1.6), (-1.45, -1.4), (12.25, 12.3), (12.24, 12.2),
    (0.05, 0.1), (-0.05, -0.0), (12.2499999999, 12.3), (-1.5500000001, -1.5),
])
def test_rule_5_1c_rounds_negative_ties_toward_zero_and_positive_ties_up(value, rounded):
    assert hcap.round_differential(value) == rounded


@pytest.mark.parametrize(("rating", "seed", "expected"), [(36.04, 10.1, 6.5), (39.05, 0.0, -1.5), (39.06, 0.0, -1.6)])
def test_rule_5_1b_keeps_the_nine_unrounded_until_combined_then_rule_5_1c_rounds(rating, seed, expected):
    assert differentials([nine(rating=rating)], seed_handicap=seed) == [expected]


def test_rule_5_1c_rounds_an_eighteen_hole_negative_tie_toward_zero():
    assert differentials([eighteen(0, 0, rating=73.45)]) == [-1.4]
    assert differentials([eighteen(0, 0, rating=71.75)]) == [0.3]


def test_rule_5_1c_rounds_a_negative_index_tie_toward_zero_and_a_positive_tie_up():
    plus = [eighteen(0, 0), eighteen(0, 1, rating=71.9)] + [eighteen(20, day) for day in range(2, 6)]
    level = [eighteen(0, 0), eighteen(0, 1, rating=71.9)] + [eighteen(20, day) for day in range(2, 7)]

    assert hcap.handicap_index(plus) == -0.9
    assert hcap.handicap_index(level) == 0.1


def test_usga_early_nines_wait_until_54_holes_without_an_index_or_a_differential():
    five = [nine(over=6, day=day) for day in range(5)]

    assert hcap.handicap_index(five) is None
    assert differentials(five) == [None] * 5
    assert indexes(five) == [None] * 5


def test_usga_early_nines_each_get_their_own_differential_from_the_initial_index_at_54_holes():
    rounds = [nine(over=over, day=day) for day, over in enumerate([2, 4, 6, 6, 8, 10])]
    window = hcap.index_window(rounds)

    assert hcap.handicap_index(rounds) == 7.0
    assert differentials(rounds) == [7.0, 9.0, 11.0, 11.0, 13.0, 15.0]
    assert indexes(rounds) == [None] * 5 + [7.0]
    assert {d["estimate_index"] for d in window["nine_details"].values()} == {7.0}
    assert (window["rated"], window["count"], window["adjustment"]) == (6, 2, -1.0)


def test_usga_54_holes_mix_nines_and_eighteens_and_the_next_nine_uses_the_index_before_it():
    rounds = [eighteen(14, 0), nine(over=2, day=1), nine(over=6, day=2), eighteen(16, 3), nine(day=4)]

    assert hcap.handicap_index(rounds[:3]) is None
    assert hcap.handicap_index(rounds[:4]) == 5.0
    assert differentials(rounds) == [14.0, 6.0, 10.0, 16.0, 4.0]
    assert indexes(rounds) == [None, None, None, 5.0, 4.0]
    assert hcap.handicap_index(list(reversed(rounds))) == 4.0


def test_three_eighteens_set_the_index_and_a_held_nine_takes_the_same_initial_index():
    rounds = [nine(day=0), eighteen(10, 1), eighteen(12, 2), eighteen(14, 3)]

    assert hcap.handicap_index(rounds) == 1.0
    assert differentials(rounds) == [2.0, 10.0, 12.0, 14.0]
    assert indexes(rounds) == [None, None, None, 1.0]


def test_a_held_nine_keeps_its_date_so_it_is_the_first_score_out_of_the_twenty_window():
    rounds = [nine(day=0), eighteen(10, 1), eighteen(12, 2), eighteen(14, 3)]
    rounds += [eighteen(20, day) for day in range(4, 21)]
    window = hcap.index_window(rounds)
    trend = hcap.handicap_trend(rounds)

    assert hcap.handicap_index(rounds) == 17.0
    assert window["eligible"] == set(range(1, 21))
    assert (trend[0]["differential"], trend[0]["differential_status"]) == (2.0, "out")
    assert (trend[1]["used_in_hi"], trend[1]["differential_status"]) == (True, "counting")


def test_a_seeded_golfers_nines_use_the_seeded_index_and_the_transition_keeps_only_scores_below_it():
    rounds = [nine(over=2, day=0), eighteen(20, 1), eighteen(18, 2), nine(day=3)]

    assert differentials(rounds, seed_handicap=10.0) == [8.5, 20.0, 18.0, 5.8]
    assert indexes(rounds, seed_handicap=10.0) == [8.5, 8.5, 8.5, 5.8]


def test_nines_either_side_of_a_seed_reset_use_the_index_of_their_day():
    rounds = [eighteen(20, day) for day in range(3)] + [nine(over=2, day=3), nine(over=6, day=11)]
    rounds += [eighteen(14, 12), eighteen(16, 13)]
    reset = {"seed_handicap": 15.0, "seed_set_at": START + timedelta(days=10)}
    trend = hcap.handicap_trend(rounds, **reset)

    assert [row["differential"] for row in trend] == [20.0, 20.0, 20.0, 11.0, 13.0, 14.0, 16.0]
    assert [row["handicap_index"] for row in trend] == [15.0, 15.0, 15.0, 11.0, 11.0, 9.0, 10.0]
    assert [row["used_in_hi"] for row in trend[:3]] == [False] * 3


def test_a_back_nine_uses_its_own_rating_and_an_unlinked_nine_uses_played_par():
    layout = course(18, rating=72.0, slope=113)
    layout.tees[0].ratings = [TeeRating(hole_numbers=BACK_NINE, course_rating=37.0, slope_rating=113)]
    back = par_round(holes=BACK_NINE, over=5, course_obj=layout, tee_box="Blue", intended=BACK_NINE)
    unlinked = round_({n: {"strokes": 4, "par_played": 4} for n in BACK_NINE}, intended=BACK_NINE)

    assert differentials([back], seed_handicap=14.0) == [12.5]
    assert differentials([unlinked], seed_handicap=14.0) == [8.5]


def test_incomplete_and_unknown_par_nines_do_not_enter_the_index_or_the_54_holes():
    incomplete = round_({n: {"strokes": 4, "par_played": 4} for n in FRONT_NINE[:-1]}, intended=FRONT_NINE)
    unknown = round_({n: {"strokes": 4} for n in FRONT_NINE}, intended=FRONT_NINE)

    assert differentials([incomplete, unknown], seed_handicap=14.0) == [None, None]
    assert hcap.handicap_index([incomplete, unknown, eighteen(10, 1), eighteen(12, 2)]) is None


def test_a_nine_on_an_eighteen_hole_only_tee_derives_its_rating_from_the_nines_yardage():
    tee = eighteen_hole_tee_only(front=SHORT_FRONT).tees[0]
    front = hcap.tee_rating(tee, FULL_ROUND, FRONT_NINE)
    back = hcap.tee_rating(tee, FULL_ROUND, BACK_NINE)

    assert front == (pytest.approx(36.0 - 200 / 220), 113)
    assert back == (pytest.approx(36.0 + 200 / 220), 113)
    assert front[0] + back[0] == pytest.approx(72.0)


def test_a_derived_nine_rating_keeps_the_eighteen_hole_slope_and_halves_without_full_yardage():
    missing_back = eighteen_hole_tee_only(slope=130, front=SHORT_FRONT, back=None).tees[0]
    missing_hole = eighteen_hole_tee_only(slope=130, front={n: 355 for n in range(1, 9)}).tees[0]

    assert hcap.tee_rating(missing_back, FULL_ROUND, FRONT_NINE) == (36.0, 130)
    assert hcap.tee_rating(missing_hole, FULL_ROUND, FRONT_NINE) == (36.0, 130)
    assert hcap.tee_rating(missing_hole, FULL_ROUND, BACK_NINE) == (36.0, 130)


def test_a_published_nine_rating_wins_and_a_nine_only_rating_derives_nothing():
    published = eighteen_hole_tee_only(front=SHORT_FRONT).tees[0]
    published.ratings = [TeeRating(hole_numbers=FULL_ROUND, course_rating=72.0, slope_rating=113),
                         TeeRating(hole_numbers=FRONT_NINE, course_rating=35.2, slope_rating=118)]
    nine_only = Tee(color="Blue", ratings=[TeeRating(hole_numbers=FRONT_NINE, course_rating=35.2, slope_rating=118)])
    nine_hole_course_tee = course(9, rating=35.6, slope=125).tees[0]

    assert hcap.tee_rating(published, FULL_ROUND, FRONT_NINE) == (35.2, 118)
    assert hcap.tee_rating(published, FULL_ROUND, BACK_NINE) == (pytest.approx(36.0 + 200 / 220), 113)
    assert hcap.tee_rating(nine_only, FULL_ROUND, BACK_NINE) is None
    assert hcap.tee_rating(nine_hole_course_tee, FRONT_NINE, FRONT_NINE) == (35.6, 125)
    assert hcap.tee_rating(nine_hole_course_tee, FRONT_NINE, BACK_NINE) is None


def test_a_nine_on_an_eighteen_hole_only_tee_counts_with_its_derived_rating_and_slope():
    def played(slope, front=SHORT_FRONT):
        layout = eighteen_hole_tee_only(slope=slope, front=front)
        return par_round(holes=FRONT_NINE, over=4, course_obj=layout, tee_box="Blue", intended=FRONT_NINE)

    assert differentials([played(113)], seed_handicap=14.0) == [13.4]
    assert differentials([played(130)], seed_handicap=14.0) == [12.8]
    assert differentials([played(113, front={n: 400 for n in FRONT_NINE})], seed_handicap=14.0) == [12.5]


def test_a_nines_course_handicap_uses_the_derived_rating():
    tee = eighteen_hole_tee_only(front=SHORT_FRONT).tees[0]

    def strokes(coverage, par):
        return hcap.coverage_course_handicap(14.0, hcap.tee_rating(tee, FULL_ROUND, coverage), par, coverage)

    assert (strokes(FULL_ROUND, 72), strokes(FRONT_NINE, 36), strokes(BACK_NINE, 36)) == (14, 6, 8)

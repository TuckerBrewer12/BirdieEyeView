from datetime import datetime, timedelta, timezone

import pytest

from analytics import achievements
from models import Course, Hole, HoleScore, Round
from models.hole_layout import BACK_NINE, FRONT_NINE, FULL_ROUND
from tests.analytics_builders import PARS_18, course, par_round, round_

REFERENCE = datetime(2026, 6, 1, tzinfo=timezone.utc)
RECENT = datetime(2026, 5, 1, tzinfo=timezone.utc)
LONG_AGO = datetime(2024, 5, 1, tzinfo=timezone.utc)


def _spread(holes, delta: int, pars=PARS_18) -> dict:
    strokes = {n: pars[n] for n in holes}
    for i in range(abs(delta)):
        strokes[holes[i % len(holes)]] += 1 if delta > 0 else -1
    return strokes


def eighteen(front: int, back: int, *, pars=PARS_18, course_obj=None, skip=(), **kwargs):
    strokes = _spread(FRONT_NINE, front - sum(pars[n] for n in FRONT_NINE), pars) | _spread(
        BACK_NINE, back - sum(pars[n] for n in BACK_NINE), pars
    )
    scores = {n: {"strokes": s} for n, s in strokes.items() if n not in skip}
    return round_(scores, course_obj=course_obj or course(18), intended=FULL_ROUND, **kwargs)


def nine(strokes: int, *, putts=None, gir=0, **kwargs):
    by_hole = _spread(FRONT_NINE, strokes - 36)
    scores = {
        n: {"strokes": s, "green_in_regulation": i < gir}
        | ({"putts": putts // 9 + (1 if i < putts % 9 else 0)} if putts is not None else {})
        for i, (n, s) in enumerate(by_hole.items())
    }
    return round_(scores, course_obj=course(9), **kwargs)


def summary(*rounds):
    return achievements.notable_achievements(list(rounds), reference_date=REFERENCE)


def reached(rows) -> dict:
    return {row["threshold"]: row["achievement"] for row in rows}


def lopsided_course() -> Course:
    pars = PARS_18 | {1: 3, 12: 4}
    return Course(id="lopsided", name="Lopsided Links", total_holes=18,
                  holes=[Hole(number=n, par=p, handicap=n) for n, p in pars.items()])


def test_an_eighteen_gives_its_front_and_back_nine_with_each_nines_own_figures():
    card = eighteen(33, 41, round_id="r74")

    nines = achievements.nines_played([card])

    assert [(n.holes, n.strokes, n.par, n.round.id) for n in nines] == [
        (FRONT_NINE, 33, 36, "r74"), (BACK_NINE, 41, 36, "r74"),
    ]
    assert [n.birdies for n in nines] == [3, 0]


def test_a_nine_hole_round_is_one_nine():
    nines = achievements.nines_played([nine(40, putts=15, gir=4, round_id="n")])

    assert [(n.holes, n.strokes, n.par, n.putts, n.gir, n.round.id) for n in nines] == [
        (FRONT_NINE, 40, 36, 15, 4, "n"),
    ]


def test_a_back_nine_round_counts_with_the_back_nines_par():
    lopsided = lopsided_course()
    scores = {n: {"strokes": lopsided.get_hole(n).par} for n in BACK_NINE} | {10: {"strokes": 3}}
    back = round_(scores, course_obj=lopsided, intended=BACK_NINE, round_id="back")

    nines = achievements.nines_played([back])

    assert [(n.holes, n.strokes, n.par) for n in nines] == [(BACK_NINE, 36, 37)]
    event = summary(back)["nine_holes"]["milestones"]["lifetime"]["first_nine_under_par"]
    assert (event["score"], event["round_id"]) == (36, "back")


def test_under_par_is_judged_against_each_nines_own_par():
    lopsided = lopsided_course()
    front_par = sum(lopsided.get_hole(n).par for n in FRONT_NINE)
    back_par = sum(lopsided.get_hole(n).par for n in BACK_NINE)
    assert (front_par, back_par) == (35, 37)
    pars = {h.number: h.par for h in lopsided.holes}

    card = eighteen(35, 36, pars=pars, course_obj=lopsided, round_id="split")

    event = summary(card)["nine_holes"]["milestones"]["lifetime"]["first_nine_under_par"]
    assert (event["score"], event["round_id"]) == (36, "split")
    level = eighteen(35, 37, pars=pars, course_obj=lopsided, round_id="level")
    assert summary(level)["nine_holes"]["milestones"]["lifetime"]["first_nine_under_par"] is None


def test_an_eighteen_with_a_gap_still_gives_its_fully_scored_nine():
    card = eighteen(38, 40, skip=(14,), round_id="gap")
    assert not card.is_complete()

    nines = achievements.nines_played([card])

    assert [(n.holes, n.strokes) for n in nines] == [(FRONT_NINE, 38)]


def test_an_incomplete_nine_yields_nothing():
    short_nine = round_({n: {"strokes": 4} for n in FRONT_NINE if n != 5}, course_obj=course(9))
    gaps_in_both = eighteen(38, 40, skip=(5, 14))
    unknown_format = round_({n: {"strokes": 4} for n in FRONT_NINE})

    assert achievements.nines_played([short_nine, gaps_in_both, unknown_format]) == []


def test_the_74_example_gives_the_33_as_the_best_nine_and_an_under_par_nine_while_the_18_stays_one_74():
    card = eighteen(33, 41, round_id="r74", date=RECENT)

    result = summary(card)

    nines = result["nine_holes"]
    assert nines["records"]["lifetime"]["lowest_nine"] == 33
    assert nines["records_events"]["lifetime"]["lowest_nine"]["round_id"] == "r74"
    milestones = nines["milestones"]["lifetime"]
    assert (milestones["first_nine_under_par"]["score"], milestones["first_nine_under_par"]["round_id"]) == (33, "r74")
    assert milestones["under_par_position"] == 7
    assert reached(milestones["score_breaks"])[35]["round_id"] == "r74"
    assert result["scoring_records"]["lifetime"]["lowest_round"] == 74
    assert result["round_milestones"]["lifetime"]["first_round_under_par"] is None
    assert result["career_totals"]["lifetime"]["total_rounds_played"] == 1
    assert result["career_totals"]["lifetime"]["total_holes_played"] == 18


def _per_round_records(result) -> dict:
    keys = ("most_birdies_in_round", "most_gir_in_round", "most_eagles_in_round")
    gir, putting = result["gir_milestones"], result["putting_milestones"]
    return {
        **{f"{w}.{k}": v for w, found in result["scoring_records"].items() for k, v in found.items() if k in keys},
        "first_under_par": result["round_milestones"]["lifetime"]["first_round_under_par"],
        "life_gir_percentage": gir["lifetime"]["highest_gir_percentage_in_round"],
        "year_gir_percentage": gir["one_year"]["highest_gir_percentage"],
        "year_best_gir": gir["one_year"]["best_gir_in_round"],
        **{f"{w}.{k}": putting[w][k] for w in putting for k in ("most_1_putts_in_round", "most_3_putts_in_round")},
    }


def test_a_nine_never_sets_an_eighteen_hole_record_or_the_first_round_under_par():
    card = eighteen(40, 41, round_id="eighteen", date=RECENT)
    for n, score in enumerate(card.hole_scores):
        score.putts, score.green_in_regulation = 2, n < 8
    hot_nine = nine(30, putts=9, gir=9, round_id="nine", date=RECENT)

    alone, both = summary(hot_nine), summary(card, hot_nine)

    assert set(_per_round_records(alone).values()) == {None}
    assert _per_round_records(both) == _per_round_records(summary(card))
    assert both["scoring_records"]["lifetime"]["most_gir_in_round"] == 8
    assert "first_round_under_par" not in alone["round_milestones"]["one_year"]["new_personal_records_achieved"]
    assert both["nine_holes"]["milestones"]["lifetime"]["first_nine_under_par"]["round_id"] == "nine"


def test_the_thresholds_are_the_planned_ones():
    assert achievements.NINE_SCORE_BREAK_THRESHOLDS == [60, 55, 50, 45, 42, 40, 38, 35]
    assert achievements.NINE_PUTT_BREAK_THRESHOLDS == [22, 20, 18, 16, 14, 12]
    assert achievements.NINE_GIR_BREAK_THRESHOLDS == [3, 5, 7, 9]


@pytest.mark.parametrize("threshold", achievements.NINE_SCORE_BREAK_THRESHOLDS)
def test_a_score_break_needs_a_nine_under_the_threshold(threshold):
    at = reached(summary(nine(threshold))["nine_holes"]["milestones"]["lifetime"]["score_breaks"])
    under = reached(summary(nine(threshold - 1))["nine_holes"]["milestones"]["lifetime"]["score_breaks"])

    assert at[threshold] is None
    assert under[threshold] is not None


@pytest.mark.parametrize("threshold", achievements.NINE_PUTT_BREAK_THRESHOLDS)
def test_a_putt_break_needs_fewer_putts_than_the_threshold(threshold):
    at = reached(summary(nine(40, putts=threshold))["nine_holes"]["milestones"]["lifetime"]["putt_breaks"])
    under = reached(summary(nine(40, putts=threshold - 1))["nine_holes"]["milestones"]["lifetime"]["putt_breaks"])

    assert at[threshold] is None
    assert under[threshold] is not None


@pytest.mark.parametrize("threshold", achievements.NINE_GIR_BREAK_THRESHOLDS)
def test_a_gir_break_needs_at_least_the_threshold(threshold):
    short = reached(summary(nine(40, gir=threshold - 1))["nine_holes"]["milestones"]["lifetime"]["gir_breaks"])
    at = reached(summary(nine(40, gir=threshold))["nine_holes"]["milestones"]["lifetime"]["gir_breaks"])

    assert short[threshold] is None
    assert at[threshold] is not None


def test_a_nine_without_every_putt_or_green_sets_no_putt_or_green_record():
    card = eighteen(36, 36)

    result = summary(card)["nine_holes"]

    assert result["records"]["lifetime"]["lowest_nine"] == 36
    assert (result["records"]["lifetime"]["fewest_putts_in_nine"], result["records"]["lifetime"]["most_gir_in_nine"]) == (None, None)
    assert all(row["achievement"] is None for row in result["milestones"]["lifetime"]["putt_breaks"])


def test_records_and_milestones_keep_lifetime_and_the_last_year_apart():
    old = nine(39, putts=13, gir=6, round_id="old", date=LONG_AGO)
    recent = eighteen(34, 41, round_id="recent", date=RECENT)

    result = summary(old, recent)["nine_holes"]

    life, year = result["records"]["lifetime"], result["records"]["one_year"]
    assert (life["lowest_nine"], year["lowest_nine"]) == (34, 34)
    assert (life["fewest_putts_in_nine"], year["fewest_putts_in_nine"]) == (13, None)
    assert (life["most_gir_in_nine"], year["most_gir_in_nine"]) == (6, None)
    assert (life["most_birdies_in_nine"], year["most_birdies_in_nine"]) == (2, 2)
    events = result["records_events"]
    assert events["lifetime"]["fewest_putts_in_nine"]["round_id"] == "old"
    assert events["one_year"]["fewest_putts_in_nine"] is None
    assert events["one_year"]["lowest_nine"]["round_id"] == "recent"

    milestones = result["milestones"]
    breaks = reached(milestones["lifetime"]["score_breaks"])
    assert (breaks[40]["round_id"], breaks[40]["in_window"]) == ("old", False)
    assert (breaks[35]["round_id"], breaks[35]["in_window"]) == ("recent", True)
    assert milestones["lifetime"]["first_nine_under_par"]["in_window"] is True
    assert milestones["one_year"]["new_personal_records_achieved"] == ["break_38", "break_35", "first_nine_under_par"]
    assert milestones["one_year"]["new_personal_records_achieved_count"] == 3


def test_the_last_years_records_count_only_its_nines():
    old = nine(34, round_id="old", date=LONG_AGO)
    recent = nine(41, round_id="recent", date=RECENT)

    records = summary(old, recent)["nine_holes"]["records"]

    assert (records["lifetime"]["lowest_nine"], records["one_year"]["lowest_nine"]) == (34, 41)


def test_under_par_sits_before_breaking_35_on_a_par_36_nine_and_moves_with_the_usual_par():
    assert summary(nine(40))["nine_holes"]["milestones"]["lifetime"]["under_par_position"] == 7
    par_34 = Course(id="short", name="Short Nine", total_holes=9,
                    holes=[Hole(number=n, par=3 if n <= 2 else 4, handicap=n) for n in FRONT_NINE])
    short = par_round(FRONT_NINE, course_obj=par_34, over=4)

    assert summary(short)["nine_holes"]["milestones"]["lifetime"]["under_par_position"] == 8


def test_the_old_lowest_9_holes_takes_the_best_half_of_complete_rounds_only_and_the_earliest_on_a_tie():
    complete = eighteen(38, 37, round_id="complete", date=LONG_AGO)
    gappy = eighteen(33, 40, skip=(14,), round_id="gappy", date=RECENT)
    tie = nine(37, round_id="tie", date=RECENT)

    result = summary(complete, gappy, tie)

    assert result["scoring_records"]["lifetime"]["lowest_9_holes"] == 37
    assert result["scoring_records_events"]["lifetime"]["lowest_9_holes"]["round_id"] == "complete"
    assert "lowest_9_holes" not in result["scoring_records"]["one_year"]
    assert "lowest_9_holes" not in result["scoring_records_events"]["one_year"]


def test_the_old_lowest_9_holes_counts_a_complete_back_nine_round():
    back = round_({n: {"strokes": PARS_18[n] - (1 if n == 10 else 0)} for n in BACK_NINE},
                  course_obj=course(18), intended=BACK_NINE, round_id="back")

    result = summary(eighteen(40, 40, round_id="eighteen"), back)

    assert result["scoring_records"]["lifetime"]["lowest_9_holes"] == 35
    assert result["scoring_records_events"]["lifetime"]["lowest_9_holes"]["round_id"] == "back"


def test_the_old_lowest_round_nine_takes_whole_nine_hole_rounds_in_each_window():
    old = nine(34, round_id="old", date=LONG_AGO)
    recent = nine(41, round_id="recent", date=RECENT)
    half = eighteen(33, 40, round_id="half", date=RECENT)

    result = summary(old, recent, half)

    records, events = result["scoring_records"], result["scoring_records_events"]
    assert (records["lifetime"]["lowest_round_nine"], records["one_year"]["lowest_round_nine"]) == (34, 41)
    assert (events["lifetime"]["lowest_round_nine"]["round_id"], events["one_year"]["lowest_round_nine"]["round_id"]) == (
        "old", "recent",
    )
    assert summary(half)["scoring_records"]["lifetime"]["lowest_round_nine"] is None


def test_a_nine_held_today_is_in_the_last_year():
    today = nine(35, round_id="today", date=REFERENCE - timedelta(hours=1))

    year = summary(today)["nine_holes"]["records"]["one_year"]

    assert year["lowest_nine"] == 35


def with_totals(holes, *, course_obj, putts: int, gir: int, round_id: str, date) -> Round:
    return Round(
        id=round_id, course=course_obj, date=date, intended_holes=holes, total_putts=putts, total_gir=gir,
        hole_scores=[HoleScore(hole_number=n, strokes=PARS_18[n] + 1) for n in holes],
    )


def test_a_standalone_nine_with_only_round_totals_counts_its_putts_and_greens():
    front = with_totals(FRONT_NINE, course_obj=course(9), putts=15, gir=7, round_id="front", date=LONG_AGO)
    back = with_totals(BACK_NINE, course_obj=course(18), putts=13, gir=5, round_id="back", date=RECENT)

    assert [(n.holes, n.putts, n.gir) for n in achievements.nines_played([front, back])] == [
        (FRONT_NINE, 15, 7), (BACK_NINE, 13, 5),
    ]
    result = summary(front, back)["nine_holes"]
    life, year = result["records"]["lifetime"], result["records"]["one_year"]
    assert (life["fewest_putts_in_nine"], year["fewest_putts_in_nine"]) == (13, 13)
    assert (life["most_gir_in_nine"], year["most_gir_in_nine"]) == (7, 5)
    assert result["records_events"]["lifetime"]["most_gir_in_nine"]["round_id"] == "front"
    assert result["records_events"]["one_year"]["most_gir_in_nine"]["round_id"] == "back"
    milestones = result["milestones"]["lifetime"]
    putts = reached(milestones["putt_breaks"])
    assert (putts[16]["round_id"], putts[16]["in_window"]) == ("front", False)
    assert (putts[14]["round_id"], putts[14]["in_window"]) == ("back", True)
    assert putts[12] is None
    greens = reached(milestones["gir_breaks"])
    assert (greens[7]["round_id"], greens[7]["in_window"]) == ("front", False)
    assert greens[9] is None


def test_an_eighteens_halves_still_need_every_holes_putts_and_greens():
    card = Round(
        id="totals-18", course=course(18), date=RECENT, intended_holes=FULL_ROUND, total_putts=30, total_gir=9,
        hole_scores=[HoleScore(hole_number=n, strokes=PARS_18[n]) for n in FULL_ROUND],
    )

    assert [(n.putts, n.gir) for n in achievements.nines_played([card])] == [(None, None), (None, None)]

from copy import deepcopy
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.encoders import jsonable_encoder

from analytics.settled_round import settle
from api.analytics_responses import analytics_response
from api.round_responses import round_detail
from models import HoleScore, Round
from tests.analytics_builders import course, history_of, par_round, round_

TODAY = date(2026, 3, 1)
FACTS = (
    "scores_by_number", "pars_by_number", "handicaps_by_number", "to_par_by_number", "get_intended_holes",
    "scored_with_par", "scored_holes", "is_complete", "calculate_total_score", "total_to_par", "get_par",
    "get_total_putts", "get_total_gir", "get_score_counts", "get_tee", "running_to_par", "worst_stretch", "played_par",
)


def _scored(numbers, **fields):
    return [HoleScore(hole_number=n, strokes=5, putts=2, green_in_regulation=True, **fields) for n in numbers]


def _figures(subject: Round) -> dict:
    return jsonable_encoder({
        **{fact: getattr(subject, fact)() for fact in FACTS},
        "some holes": subject.scored_holes((1, 2)),
    })


AWKWARD_ROUNDS = {
    "full": par_round(over=5, course_obj=course(18, rating=71.5, slope=125), tee_box="blue"),
    "nine holes": par_round(range(1, 10), over=2),
    "partial": round_({n: {"strokes": 5} for n in range(1, 8)}, course_obj=course()),
    "no pars": round_({n: {"strokes": 5} for n in range(1, 19)}),
    "par differs from the course": Round(course=course(), hole_scores=_scored(range(1, 19), par_played=5, handicap_played=7)),
    "duplicate hole": Round(course=course(), hole_scores=_scored([1, 2, 2, 3])),
    "unnumbered hole": Round(course=course(), hole_scores=[*_scored(range(1, 19)), HoleScore(strokes=5)]),
    "unplayed holes": Round(course=course(), hole_scores=[*_scored(range(1, 17)), HoleScore(hole_number=17, played=False),
                                                         HoleScore(hole_number=18)]),
    "out of order": Round(course=course(), hole_scores=_scored(range(18, 0, -1))),
    "typed totals": Round(course=course(), total_putts=31, total_gir=6,
                          hole_scores=[HoleScore(hole_number=n, strokes=4) for n in range(1, 19)]),
    "no holes": Round(),
}


@pytest.mark.parametrize("plain", AWKWARD_ROUNDS.values(), ids=AWKWARD_ROUNDS)
def test_a_settled_round_gives_the_figures_of_the_round_it_was(plain):
    settled = settle(deepcopy(plain))

    for _ in range(2):
        assert _figures(settled) == _figures(plain)
    assert round_detail(settled.model_copy(update={"id": "r"})) == round_detail(plain.model_copy(update={"id": "r"}))
    assert settled.model_dump() == plain.model_dump()


def test_a_round_in_a_history_refuses_edits_after_its_figures_were_read():
    given = par_round(over=4)
    history = history_of([given])
    kept = history.rounds[0]
    before = analytics_response(history, history.window(), TODAY)

    for edit in (
        lambda: setattr(kept, "notes", "changed"),
        lambda: kept.update_fields(hole_scores=[]),
        lambda: kept.update_hole_score(1, strokes=9),
        lambda: setattr(kept.hole_scores[0], "strokes", 9),
        lambda: given.hole_scores[0].update_fields(strokes=9),
        lambda: kept.hole_scores.append(HoleScore(hole_number=1, strokes=9)),
        lambda: kept.hole_scores.pop(),
        lambda: kept.hole_scores.__setitem__(0, HoleScore(hole_number=1, strokes=9)),
    ):
        with pytest.raises(TypeError, match="read-only"):
            edit()

    assert kept.calculate_total_score() == 76
    assert analytics_response(history, history.window(), TODAY) == before


def test_a_round_outside_a_history_shows_every_edit_after_its_figures_were_read():
    plain = par_round(over=4)
    assert (plain.calculate_total_score(), plain.total_to_par(), plain.get_score_kind(1)) == (76, 4, "bogey")

    plain.hole_scores[0].strokes = 3
    assert (plain.calculate_total_score(), plain.total_to_par(), plain.get_score_kind(1)) == (74, 2, "birdie")

    plain.hole_scores[0].par_played = 3
    assert (plain.get_hole_par(1), plain.total_to_par(), plain.get_par()) == (3, 3, 71)

    plain.hole_scores.append(HoleScore(hole_number=1, strokes=4))
    assert (plain.scored_holes(), plain.get_hole_par(1), plain.is_complete()) == (None, None, False)

    plain.hole_scores = []
    assert (plain.calculate_total_score(), plain.get_score_counts()) == (None, {})


def _season(rounds: int):
    start = datetime(2025, 6, 1, tzinfo=timezone.utc)
    return [
        par_round(over=i * 7 % 23, course_obj=course(18, rating=71.0, slope=120), tee_box="Blue",
                  round_id=f"r{i}", date=start + timedelta(days=i))
        for i in range(rounds)
    ]


class CountedScores(list):
    walks = 0

    def __iter__(self):
        self.walks += 1
        return super().__iter__()


def test_every_page_limit_together_walks_the_holes_of_a_round_a_few_times():
    history = history_of(_season(40))
    for kept in history.rounds:
        vars(kept)["hole_scores"] = CountedScores(kept.hole_scores)

    for limit in (50, 20, 500):
        analytics_response(history, history.window(limit=limit), TODAY)

    assert max(kept.hole_scores.walks for kept in history.rounds) <= 12

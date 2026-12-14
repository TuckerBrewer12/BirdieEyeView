import json
from datetime import date

import pytest

from database.converters import round_from_summary_row
from api.round_responses import round_detail
from models import Course, Hole, HoleScore, Round, Tee, UserTee
from models.hole_score import score_kind


def _holes(strokes, par_played=4):
    return [HoleScore(hole_number=i + 1, strokes=s, par_played=par_played) for i, s in enumerate(strokes)]


def test_score_kind_buckets_the_extremes():
    assert [score_kind(d) for d in (-3, -2, -1, 0, 1, 2, 3, 4, 6)] == [
        "eagle", "eagle", "birdie", "par", "bogey", "double", "triple", "quad", "quad",
    ]
    assert score_kind(None) is None


def test_hole_par_prefers_historical_par_then_course():
    course = Course(holes=[Hole(number=1, par=3)])
    round_ = Round(course=course, hole_scores=_holes([4, 5], par_played=5))
    assert round_.get_hole_par(1) == 5
    assert round_.get_hole_par(2) == 5


def test_a_nine_totals_only_once_all_nine_are_scored():
    front_only = Round(hole_scores=_holes([4] * 9))
    assert front_only.calculate_front_nine() == 36
    assert front_only.calculate_back_nine() is None

    part_played = Round(hole_scores=_holes([4] * 5))
    assert part_played.calculate_front_nine() is None


def test_hole_handicap_preserves_the_played_rank():
    course = Course(holes=[Hole(number=1, par=4, handicap=7)])
    round_ = Round(course=course, hole_scores=[
        HoleScore(hole_number=1, strokes=4, handicap_played=3),
        HoleScore(hole_number=2, strokes=4, handicap_played=11),
    ])
    assert round_.get_hole_handicap(1) == 3
    assert round_.get_hole_handicap(2) == 11


def test_yardage_comes_from_the_tee_played_then_the_user_tee():
    tee = Tee(color="Blue", total_yardage=6500, hole_yardages={1: 400, 2: 150})
    course = Course(holes=[Hole(number=1, par=4)], tees=[tee])
    played_blue = Round(course=course, tee_box="blue", hole_scores=_holes([4, 3]))
    assert played_blue.get_hole_yardage(1) == 400
    assert played_blue.get_total_yardage() is None

    user_tee = UserTee(user_id="u1", name="Mine", hole_yardages={1: 380, 2: 140})
    own_tee = Round(user_tee=user_tee, hole_scores=_holes([4, 3]))
    assert own_tee.get_hole_yardage(2) == 140
    assert own_tee.get_total_yardage() is None

    assert Round(hole_scores=_holes([4])).get_hole_yardage(1) is None


def test_a_nine_adds_up_par_putts_greens_and_yards():
    holes = [
        HoleScore(hole_number=n, strokes=5, putts=2, par_played=4, green_in_regulation=n % 2 == 0)
        for n in range(1, 10)
    ]
    tee = Tee(color="White", hole_yardages={n: 300 + n for n in range(1, 10)})
    round_ = Round(course=Course(tees=[tee]), tee_box="White", hole_scores=holes)
    assert round_.nine_par(1, 9) == 36
    assert round_.nine_to_par(1, 9) == 9
    assert round_.nine_putts(1, 9) == 18
    assert round_.nine_gir(1, 9) == 4
    assert round_.nine_yardage(1, 9) == 2745

    assert round_.nine_par(10, 18) is None
    assert round_.nine_to_par(10, 18) is None
    assert round_.nine_putts(10, 18) is None
    assert round_.nine_gir(10, 18) is None
    assert round_.nine_yardage(10, 18) is None


def test_a_nine_leaves_out_figures_it_cannot_finish():
    holes = _holes([4] * 8 + [None])
    holes[0].putts = 2
    round_ = Round(hole_scores=holes)
    assert round_.nine_par(1, 9) == 36
    assert round_.nine_to_par(1, 9) is None
    assert round_.nine_putts(1, 9) is None


def test_round_detail_sends_the_scorecard_figures():
    tee = Tee(color="Blue", hole_yardages={1: 410})
    course = Course(holes=[Hole(number=1, par=4, handicap=5)], tees=[tee])
    round_ = Round(id="r1", course=course, tee_box="Blue", hole_scores=[
        HoleScore(hole_number=1, strokes=5, putts=2, green_in_regulation=False),
    ])
    response = round_detail(round_)
    assert (response.hole_scores[0].handicap, response.hole_scores[0].yardage) == (5, 410)
    assert response.nines.front.putts is None
    assert response.nines.front.gir is None
    assert response.nines.front.par is None
    assert response.yards is None


def test_running_to_par_skips_holes_it_cannot_read():
    round_ = Round(hole_scores=[
        *_holes([5, 4, None, 6, 3]),
        HoleScore(hole_number=6, strokes=5),
    ])
    assert round_.running_to_par() == {1: 1, 2: 1, 4: 3, 5: 2}


def test_worst_stretch_is_the_costliest_four_holes_in_a_row():
    round_ = Round(hole_scores=_holes([5, 4, 5, 5, 5, 4, 3, 6, 5, 4]))
    assert round_.worst_stretch() == {"first_hole": 1, "last_hole": 4, "to_par": 3}
    assert Round(hole_scores=_holes([5, 4, 4, 4, 5, 3, 4, 4])).worst_stretch() is None
    gapped = Round(hole_scores=_holes([4, 4, 6, None, 6, 4, 4, 3]))
    assert gapped.worst_stretch() is None


def test_round_detail_sends_the_running_to_par_and_the_worst_stretch():
    response = round_detail(Round(id="r1", hole_scores=_holes([5, 5, 4, 5, 4, 3])))
    assert [h.running_to_par for h in response.hole_scores] == [1, 2, 2, 3, 3, 2]
    assert response.worst_stretch is not None
    assert (response.worst_stretch.first_hole, response.worst_stretch.last_hole, response.worst_stretch.to_par) == (1, 4, 3)


def test_score_counts_leave_out_holes_without_par():
    round_ = Round(hole_scores=[*_holes([3, 4, 6]), HoleScore(hole_number=4, strokes=5)])
    assert round_.get_score_counts() == {"birdie": 1, "par": 1, "double": 1}


def test_list_row_preserves_historical_par_without_inventing_coverage():
    row = {
        "id": "r1",
        "course_id": "c1",
        "course_name": "Blue Rock",
        "course_par": 72,
        "tee_box_played": "Blue",
        "round_date": date(2026, 4, 18),
        "course_name_played": None,
        "hole_scores": json.dumps([
            {"hole_number": 1, "strokes": 4, "putts": 2,
             "green_in_regulation": True, "par_played": 5, "course_par": 4},
            {"hole_number": 2, "strokes": 4, "putts": 1,
             "green_in_regulation": False, "par_played": 3, "course_par": None},
        ]),
    }
    round_ = round_from_summary_row(row)
    assert round_.course.name == "Blue Rock"
    assert round_.get_hole_par(1) == 5
    assert round_.get_hole_par(2) == 3
    assert round_.get_par() is None
    assert round_.get_total_putts() == 3
    assert round_.get_total_gir() == 1


def test_list_row_without_a_course_or_holes():
    row = {
        "id": "r2", "course_id": None, "course_name": None, "course_par": None,
        "tee_box_played": None, "round_date": None,
        "course_name_played": "Scanned", "hole_scores": None,
    }
    round_ = round_from_summary_row(row)
    assert round_.course is None
    assert round_.hole_scores == []
    assert round_.calculate_total_score() is None


def test_a_round_with_no_putts_anywhere_reads_its_total_without_fingerprinting_the_holes(monkeypatch):
    round_ = Round(hole_scores=[HoleScore(hole_number=n, strokes=4) for n in range(1, 19)])
    monkeypatch.setattr(Round, "_stat_fingerprint", lambda self, field: pytest.fail("fingerprint built"))

    assert round_.get_total_putts() is None
    assert round_.get_total_gir() is None


def test_a_stored_putt_total_still_counts_until_a_hole_changes():
    round_ = Round(hole_scores=[HoleScore(hole_number=n, strokes=4) for n in range(1, 19)], total_putts=32)
    assert round_.get_total_putts() == 32

    assert round_.update_hole_score(7, strokes=5) is None
    assert round_.get_total_putts() is None


def test_a_round_works_out_its_scored_holes_once_for_every_figure(monkeypatch):
    round_ = Round(hole_scores=_holes([4] * 18))
    calls = []
    find = Round._find_scored_holes
    monkeypatch.setattr(Round, "_find_scored_holes", lambda self, numbers: calls.append(numbers) or find(self, numbers))
    for _ in range(3):
        assert round_.calculate_total_score() == 72
        assert round_.is_complete()
        assert round_.total_to_par() == 0
        assert round_.get_total_putts() is None
    assert calls == [None]


def _numbers(round_):
    scored = round_.scored_holes()
    return None if scored is None else [s.hole_number for s in scored]


def _repeat_first():
    return HoleScore(hole_number=1, strokes=4)


EDITS = {
    "hole assigned": lambda r: setattr(r.hole_scores[0], "strokes", None),
    "hole updated": lambda r: r.hole_scores[0].update_fields(strokes=None),
    "round hole updated": lambda r: r.update_hole_score(1, strokes=None),
    "holes reassigned": lambda r: setattr(r, "hole_scores", r.hole_scores[1:]),
    "layout narrowed": lambda r: setattr(r, "intended_holes", (1, 2, 3, 4, 5, 6, 7, 8, 9)),
    "item replaced": lambda r: r.hole_scores.__setitem__(0, HoleScore(hole_number=1)),
    "appended": lambda r: r.hole_scores.append(_repeat_first()),
    "inserted": lambda r: r.hole_scores.insert(0, _repeat_first()),
    "extended": lambda r: r.hole_scores.extend([_repeat_first()]),
    "added to": lambda r: r.hole_scores.__iadd__([_repeat_first()]),
    "repeated": lambda r: r.hole_scores.__imul__(2),
    "item deleted": lambda r: r.hole_scores.__delitem__(0),
    "removed": lambda r: r.hole_scores.remove(r.hole_scores[0]),
    "popped": lambda r: r.hole_scores.pop(),
    "cleared": lambda r: r.hole_scores.clear(),
    "reversed": lambda r: r.hole_scores.reverse(),
    "sorted": lambda r: r.hole_scores.sort(key=lambda s: -s.hole_number),
}


@pytest.mark.parametrize("edit", EDITS.values(), ids=EDITS.keys())
def test_scored_holes_follow_every_edit_made_after_they_were_read(edit):
    round_ = Round(hole_scores=_holes([4] * 18))
    before = _numbers(round_)
    edit(round_)
    after = _numbers(round_)
    assert after != before
    assert after == _numbers(Round(hole_scores=list(round_.hole_scores), intended_holes=round_.intended_holes))


def test_a_copied_round_works_out_its_own_scored_holes():
    round_ = Round(hole_scores=_holes([4] * 18))
    assert round_.calculate_total_score() == 72
    copied = round_.model_copy(update={"hole_scores": _holes([5] * 18)})
    assert copied.calculate_total_score() == 90
    assert round_.calculate_total_score() == 72
    assert copied.model_copy(deep=True) == copied


def _lookups(round_):
    return [(round_.get_hole_par(n), round_.get_hole_score(n)) for n in range(1, 20)]


@pytest.mark.parametrize("edit", EDITS.values(), ids=EDITS.keys())
def test_hole_lookups_follow_every_edit_made_after_they_were_read(edit):
    round_ = Round(hole_scores=_holes([4] * 18))
    _lookups(round_)
    edit(round_)
    fresh = Round(hole_scores=list(round_.hole_scores), intended_holes=round_.intended_holes)
    assert [(par, id(score)) for par, score in _lookups(round_)] == [(par, id(score)) for par, score in _lookups(fresh)]


def test_a_renumbered_hole_is_found_under_its_new_number():
    round_ = Round(hole_scores=_holes([4] * 9, par_played=3))
    assert round_.get_hole_par(1) == 3
    assert round_.get_hole_par(10) is None
    round_.hole_scores[0].hole_number = 10
    assert round_.get_hole_score(1) is None
    assert round_.get_hole_par(10) == 3


def test_a_round_indexes_its_holes_once_for_every_lookup(monkeypatch):
    round_ = Round(hole_scores=_holes([4] * 18))
    calls = []
    index = Round._index_holes
    monkeypatch.setattr(Round, "_index_holes", lambda self: calls.append(1) or index(self))
    for _ in range(3):
        assert round_.total_to_par() == 0
        assert round_.get_par() == 72
        assert round_.get_hole_score(7).strokes == 4
    assert calls == [1]

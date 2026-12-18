import pytest

from analytics import holes
from models import Course, Hole, HoleScore, Round


def _round(round_id, pars, scores):
    course = Course(id=f"c-{round_id}", name=round_id, holes=[Hole(number=n, par=p) for n, p in pars.items()])
    return Round(id=round_id, course=course, hole_scores=[HoleScore(hole_number=n, **s) for n, s in scores.items()])


@pytest.fixture
def rounds():
    return [
        _round("a", {1: 3, 2: 4}, {
            1: {"strokes": 4, "putts": 2, "green_in_regulation": False},
            2: {"strokes": 4},
            3: {"strokes": 6, "putts": 3, "green_in_regulation": True},
        }),
        _round("b", {1: 5, 2: 4}, {
            1: {"strokes": 5, "putts": 1, "green_in_regulation": True},
            2: {"strokes": 6, "putts": 2},
        }),
        _round("c", {1: 4, 2: 4}, {
            1: {"strokes": 7},
            2: {"strokes": 3, "green_in_regulation": True},
        }),
    ]


def test_a_hole_keeps_its_first_par_and_scores_each_visit_against_its_own(rounds):
    rows = holes.average_score_relative_to_par_by_hole(rounds)

    assert rows == [
        {"hole_number": 1, "par": 3, "average_score": pytest.approx(16 / 3), "average_to_par": pytest.approx(4 / 3),
         "sample_size": 3},
        {"hole_number": 2, "par": 4, "average_score": pytest.approx(13 / 3), "average_to_par": pytest.approx(1 / 3),
         "sample_size": 3},
    ]
    assert [(row["hole_number"], row["difficulty_rank"]) for row in holes.course_difficulty_profile_by_hole(rounds)] == [
        (1, 1), (2, 2)
    ]


def test_greens_and_putts_count_only_recorded_visits_including_holes_without_a_par(rounds):
    assert holes.gir_percentage_by_hole(rounds) == [
        {"hole_number": 1, "par": 3, "gir_hits": 1, "sample_size": 2, "gir_percentage": pytest.approx(50.0)},
        {"hole_number": 2, "par": 4, "gir_hits": 1, "sample_size": 1, "gir_percentage": pytest.approx(100.0)},
        {"hole_number": 3, "par": None, "gir_hits": 1, "sample_size": 1, "gir_percentage": pytest.approx(100.0)},
    ]
    assert holes.average_putts_by_hole(rounds) == [
        {"hole_number": 1, "par": 3, "average_putts": 1.5, "sample_size": 2},
        {"hole_number": 2, "par": 4, "average_putts": 2.0, "sample_size": 1},
        {"hole_number": 3, "par": None, "average_putts": 3.0, "sample_size": 1},
    ]


def test_score_mix_and_spread_per_hole(rounds):
    mix = {row["hole_number"]: row for row in holes.score_type_distribution_by_hole(rounds)}
    spread = {row["hole_number"]: row for row in holes.score_variance_by_hole(rounds)}

    assert mix[1]["sample_size"] == 3 and mix[1]["bogey"] == pytest.approx(100 / 3)
    assert mix[1]["triple_bogey"] == pytest.approx(100 / 3) and mix[1]["par"] == pytest.approx(100 / 3)
    assert mix[2]["birdie"] == pytest.approx(100 / 3) and mix[2]["double_bogey"] == pytest.approx(100 / 3)
    assert [(n, row["variance_rank"]) for n, row in spread.items()] == [(1, 1), (2, 2)]
    assert spread[1]["score_variance"] == spread[2]["score_variance"] == pytest.approx(14 / 9)
    assert 3 not in mix and 3 not in spread


def test_course_hole_stats_joins_every_figure_per_hole(rounds):
    stats = holes.course_hole_stats(rounds)

    assert [(row["hole_number"], row["par"], row["difficulty_rank"], row["gir_percentage"], row["average_putts"])
            for row in stats] == [(1, 3, 1, pytest.approx(50.0), 1.5), (2, 4, 2, pytest.approx(100.0), 2.0)]
    assert stats[0]["score_mix"]["par"] == pytest.approx(100 / 3)
    assert stats[1]["score_std_dev"] == pytest.approx((14 / 9) ** 0.5)

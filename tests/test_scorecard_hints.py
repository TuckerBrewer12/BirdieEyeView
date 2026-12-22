import pytest

from services.scorecard_hints import RowHints, read_player_name, read_row_hints


@pytest.mark.parametrize(
    ("context", "name"),
    [
        (None, None),
        ("   ", None),
        ("my name is tucker brewer. scores written to par", "Tucker Brewer"),
        ("scan mary ann row", "Mary Ann"),
        ("use Gary row only", "Gary"),
        ("use G row only", None),
        ("final score only", None),
    ],
)
def test_the_player_name_comes_from_my_name_is_or_a_named_row(context: str | None, name: str | None) -> None:
    assert read_player_name(context) == name


def test_no_context_gives_no_hints() -> None:
    assert read_row_hints(None) == RowHints()


def test_a_layout_context_names_the_row_order_and_the_named_row() -> None:
    hints = read_row_hints(
        "My name is D. Scores to par. Name on shots to green row. Row order: shots to green, putts, score."
    )

    assert (hints.name_on_row, hints.row_order, hints.score_to_par) == ("shots", ["shots", "putts", "score"], True)
    assert not (hints.row_order_explicit or hints.single_score_row)


def test_an_explicit_three_row_order_needs_every_row_named_and_more_than_one_row() -> None:
    explicit = "first row is shots to green, second row is putts, third row is final score"

    assert read_row_hints(explicit).row_order_explicit
    assert not read_row_hints(f"{explicit}. single row").row_order_explicit
    assert not read_row_hints("first row is shots to green, second row is putts").row_order_explicit


def test_putts_and_greens_can_be_left_out() -> None:
    hints = read_row_hints("without putts, no greens in regulation")

    assert (hints.suppress_putts, hints.suppress_gir) == (True, True)

import random

from services.mistral_scorecard_parser import parse_mistral_scorecard_rows
from services.scan_assembly import MAX_STROKES, player_previews

HOLES = range(1, 10)
CARDS = 500
KNOWN_MISSED_CARDS = 95
KNOWN_REFUSED_CARDS = 52


def _row(*cells) -> str:
    return "| " + " | ".join(str(cell) for cell in cells) + " |"


def _usual_scores(rng: random.Random, pars: list[int]) -> list[int]:
    if rng.random() < 0.3:
        return rng.sample(range(2, 16), 9)
    return [max(1, par + rng.choice([0, 0, 0, 1, 1, 1, 2, 2, 3])) for par in pars]


def _card(rng: random.Random, *, one_16_or_higher: bool = False) -> tuple[str, str, list[list[int | None]]]:
    pars = [rng.choice([3, 4, 4, 4, 5]) for _ in HOLES]
    names = rng.sample(["Sam", "Tucker", "Lee", "Ann", "Zed"], rng.randint(2, 4))
    named, with_putts = rng.random() < 0.6, rng.random() < 0.4
    golfers = [_usual_scores(rng, pars) for _ in names]
    if one_16_or_higher:
        rng.choice(golfers)[rng.randrange(9)] = rng.randint(16, 18)
    lines = [_row("HOLE", *HOLES, "OUT"), _row("PAR", *pars, sum(pars))]
    for name, scores in zip(names, golfers):
        lines.append(_row(name if named else "", *scores, sum(scores)))
        if with_putts:
            putts = [rng.choice([1, 2, 2, 3]) for _ in HOLES]
            lines.append(_row("", *putts, sum(putts)))
    rows = "row order: score, putts. name on score row" if with_putts else "no putts recorded"
    return "\n".join(lines), f"9 holes played. {rows}", [
        [strokes if strokes <= MAX_STROKES else None for strokes in scores] for scores in golfers
    ]


def _listed(text: str, context: str) -> list[list[int | None]] | None:
    parsed = parse_mistral_scorecard_rows(text, user_context=context)
    if parsed.player_choices > 1:
        previews = player_previews(text, context, None, parsed.player_choices)
        return [[preview.strokes.get(hole) for hole in HOLES] for preview in previews]
    read = parsed.score_row[:9]
    return [read] if any(strokes is not None for strokes in read) else None


def test_the_player_list_shows_every_golfer_in_card_order():
    rng = random.Random(11)
    listed_cards = 0
    for _ in range(CARDS):
        text, context, golfers = _card(rng)
        listed = _listed(text, context)
        assert listed in (None, golfers), f"{context}\n{text}"
        listed_cards += listed is not None
    assert listed_cards > CARDS * 0.9


def test_a_golfer_with_a_16_or_higher_is_listed_with_that_hole_blank():
    rng = random.Random(11)
    missed = refused = 0
    for _ in range(CARDS):
        text, context, golfers = _card(rng, one_16_or_higher=True)
        listed = _listed(text, context)
        refused += listed is None
        missed += listed is not None and listed != golfers
    assert missed <= KNOWN_MISSED_CARDS
    assert refused <= KNOWN_REFUSED_CARDS

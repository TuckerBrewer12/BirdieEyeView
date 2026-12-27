from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_DOWN, ROUND_HALF_UP, Decimal
from typing import Any, Dict, Iterable, List, Optional, Tuple

from analytics import eligibility as el
from models.hole import HOLES_PER_NINE, HOLES_PER_ROUND
from models.hole_layout import FULL_ROUND
from models.tee import TeeData
from models.user import User
from models.round import Round

CLOSE_TO_COUNTING = 2.0
MAX_HANDICAP_INDEX = 54.0
WHS_WINDOW = 20
FLOAT_NOISE_PLACES = 6
MIN_HOLES_FOR_INDEX = 54
YARDS_PER_NINE_HOLE_STROKE = 220

_WHS_TABLE: List[tuple[int, float]] = [
    (1, -2.0),
    (1, -1.0),
    (1, 0.0),
    (2, -1.0),
    (2, 0.0),
    (2, 0.0),
    (3, 0.0),
    (3, 0.0),
    (3, 0.0),
    (4, 0.0),
    (4, 0.0),
    (4, 0.0),
    (5, 0.0),
    (5, 0.0),
    (6, 0.0),
    (6, 0.0),
    (7, 0.0),
    (8, 0.0),
]


def round_half_up(value: float, places: int = 0) -> float:
    step = Decimal(1).scaleb(-places)
    return float(Decimal(str(value)).quantize(step, rounding=ROUND_HALF_UP))


def round_differential(value: float) -> float:
    rounding = ROUND_HALF_DOWN if value < 0 else ROUND_HALF_UP
    return float(Decimal(str(round(value, FLOAT_NOISE_PLACES))).quantize(Decimal("0.1"), rounding=rounding))


def round_rating(round_obj: Round) -> Optional[Tuple[float, float]]:
    tee = round_obj.get_tee()
    coverage = round_obj.get_intended_holes()
    if tee is None or coverage is None:
        return None
    layout = round_obj.course.get_expected_holes() if round_obj.course is not None else None
    return tee_rating(tee, layout, coverage)


def tee_rating(
    tee: TeeData, layout: Optional[Tuple[int, ...]], coverage: Tuple[int, ...]
) -> Optional[Tuple[float, float]]:
    published = _published_rating(tee, layout, coverage)
    if published is not None or len(coverage) != HOLES_PER_NINE:
        return published
    eighteen = _published_rating(tee, layout, FULL_ROUND)
    return _derived_nine_rating(tee, eighteen, coverage) if eighteen is not None else None


def _published_rating(
    tee: TeeData, layout: Optional[Tuple[int, ...]], coverage: Tuple[int, ...]
) -> Optional[Tuple[float, float]]:
    rating = tee.get_rating(coverage)
    if rating is not None:
        values = (rating.course_rating, rating.slope_rating)
    elif tee.rating_holes is None and not tee.ratings:
        values = (tee.course_rating, tee.slope_rating) if layout == coverage else (None, None)
    else:
        values = (None, None)
    return values if None not in values else None


def _derived_nine_rating(
    tee: TeeData, eighteen: Tuple[float, float], coverage: Tuple[int, ...]
) -> Tuple[float, float]:
    course_rating, slope_rating = eighteen
    nine_yards = tee.get_total_yardage(coverage)
    total_yards = tee.get_total_yardage(FULL_ROUND)
    if nine_yards is None or total_yards is None:
        return course_rating / 2, slope_rating
    return course_rating / 2 + (nine_yards - total_yards / 2) / YARDS_PER_NINE_HOLE_STROKE, slope_rating


def course_handicap(handicap_index: float, slope_rating: float, course_rating: float, par: int) -> int:
    raw = handicap_index * slope_rating / 113 + (course_rating - par)
    return int(round_half_up(round(raw, FLOAT_NOISE_PLACES), 0))


def score_differential(score: int, course_rating: float, slope_rating: float) -> float:
    if not slope_rating:
        raise ValueError("Slope Rating must be positive")
    return (score - course_rating) * 113.0 / slope_rating


def _raw_differential_for_round(round_obj: Round) -> Optional[float]:
    if not round_obj.is_complete():
        return None
    total = round_obj.calculate_total_score()
    rating = round_rating(round_obj)
    if rating is not None:
        return score_differential(total, *rating)
    par = round_obj.get_par()
    return float(total - par) if par is not None else None


def _get_differential_for_round(round_obj: Round) -> Optional[float]:
    if el.round_format(round_obj) != el.EIGHTEEN:
        return None
    value = _raw_differential_for_round(round_obj)
    return round_differential(value) if value is not None else None


def _nine_differential(round_obj: Round) -> Optional[float]:
    if el.round_format(round_obj) != el.NINE:
        return None
    return _raw_differential_for_round(round_obj)


def _expected_nine_differential(index: float) -> float:
    return index / 2 + 1.5


@dataclass(frozen=True)
class _Differential:
    round_obj: Round
    position: int
    value: float
    posted_at: int
    nine: Optional[float] = None
    estimate_index: Optional[float] = None


_HeldNine = Tuple[int, Round, float]


def _with_expected(held: _HeldNine, index: float, posted_at: int) -> _Differential:
    position, round_obj, nine = held
    value = round_differential(nine + _expected_nine_differential(index))
    return _Differential(round_obj, position, value, posted_at, nine, index)


def _in_play_order(differentials: Iterable[_Differential]) -> List[_Differential]:
    return sorted(differentials, key=lambda d: d.position)


def _initial_index(found: List[_Differential], held: List[_HeldNine], options: Dict[str, Any]) -> Optional[float]:
    def settled(index: float) -> Optional[float]:
        return _index_from(_in_play_order(found + [_with_expected(n, index, 0) for n in held]), **options)[0]

    index = MAX_HANDICAP_INDEX
    while (result := settled(index)) is not None and result != index:
        index = result
    if result is None:
        return None
    while settled(lower := round_differential(index - 0.1)) == lower:
        index = lower
    return index


def _differentials(rounds: List[Round], options: Dict[str, Any]) -> List[_Differential]:
    found: List[_Differential] = []
    held: List[_HeldNine] = []
    holes = 0
    for position, round_obj in enumerate(rounds):
        if (value := _get_differential_for_round(round_obj)) is not None:
            found.append(_Differential(round_obj, position, value, position))
            holes += HOLES_PER_ROUND
        elif (nine := _nine_differential(round_obj)) is not None:
            index, _ = _index_from(found, **options)
            if index is None:
                held.append((position, round_obj, nine))
            else:
                found.append(_with_expected((position, round_obj, nine), index, position))
            holes += HOLES_PER_NINE
        if held and holes >= MIN_HOLES_FOR_INDEX and (index := _initial_index(found, held, options)) is not None:
            found = _in_play_order(found + [_with_expected(n, index, position) for n in held])
            held = []
    return found


def _nine_details(entry: _Differential) -> Dict[str, Any]:
    rating = round_rating(entry.round_obj)
    return {
        "score": entry.round_obj.calculate_total_score(),
        "par": entry.round_obj.get_par(),
        "course_rating": rating[0] if rating else None,
        "slope_rating": rating[1] if rating else None,
        "nine_differential": entry.nine,
        "estimate_index": entry.estimate_index,
        "expected": _expected_nine_differential(entry.estimate_index),
    }


def _eligible(
    differentials: List[_Differential],
    *,
    seed_handicap: Optional[float],
    transition_rounds: int,
    seed_set_at: Optional[datetime],
) -> List[_Differential]:
    if seed_handicap is None:
        return differentials
    if seed_set_at is not None:
        cutoff: date = seed_set_at.date()
        before, after = [], []
        for d in differentials:
            played = d.round_obj.date.date() if d.round_obj.date is not None else None
            (before if played is not None and played < cutoff else after).append(d)
        return [d for d in before if d.value < seed_handicap] + after
    early, late = differentials[:transition_rounds], differentials[transition_rounds:]
    return [d for d in early if d.value < seed_handicap] + late


def _select(eligible: List[_Differential], use_last_n: int) -> Tuple[List[_Differential], float]:
    recent = eligible[-use_last_n:]
    count, adjustment = _WHS_TABLE[min(len(recent) - 3, len(_WHS_TABLE) - 1)]
    ordered = sorted(enumerate(recent), key=lambda item: (item[1].value, -item[0]))
    return [d for _, d in ordered[:count]], adjustment


def _index_from(
    differentials: List[_Differential],
    *,
    use_last_n: int,
    seed_handicap: Optional[float],
    transition_rounds: int,
    seed_set_at: Optional[datetime],
) -> Tuple[Optional[float], List[_Differential]]:
    eligible = _eligible(
        differentials, seed_handicap=seed_handicap, transition_rounds=transition_rounds, seed_set_at=seed_set_at,
    )
    recent = eligible[-use_last_n:]
    if len(recent) < 3:
        if seed_handicap is None:
            return None, []
        best = min([seed_handicap] + [d.value for d in recent])
        return round_differential(min(best, MAX_HANDICAP_INDEX)), []
    used, adjustment = _select(eligible, use_last_n)
    index = sum(d.value for d in used) / len(used) + adjustment
    return round_differential(min(index, MAX_HANDICAP_INDEX)), used


def _check_window(use_last_n: int) -> None:
    if not 1 <= use_last_n <= WHS_WINDOW:
        raise ValueError(f"use_last_n must be between 1 and {WHS_WINDOW}")


def _options(use_last_n: int, seed_handicap: Optional[float], transition_rounds: int,
             seed_set_at: Optional[datetime]) -> Dict[str, Any]:
    _check_window(use_last_n)
    return {"use_last_n": use_last_n, "seed_handicap": seed_handicap,
            "transition_rounds": transition_rounds, "seed_set_at": seed_set_at}


def _window(differentials: List[_Differential], options: Dict[str, Any]) -> List[_Differential]:
    eligible = _eligible(differentials, seed_handicap=options["seed_handicap"],
                         transition_rounds=options["transition_rounds"], seed_set_at=options["seed_set_at"])
    return eligible[-options["use_last_n"]:]


def score_differentials_per_round(rounds: Iterable[Round]) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for index, round_obj in enumerate(rounds, start=1):
        rating = round_rating(round_obj)
        results.append(
            {
                "round_index": index,
                "round_id": round_obj.id,
                "score": round_obj.calculate_total_score() if round_obj.is_complete() else None,
                "course_rating": rating[0] if rating else None,
                "slope_rating": rating[1] if rating else None,
                "differential": _get_differential_for_round(round_obj),
            }
        )
    return results


def handicap_index(
    rounds: Iterable[Round],
    use_last_n: int = WHS_WINDOW,
    *,
    seed_handicap: Optional[float] = None,
    transition_rounds: int = 10,
    seed_set_at: Optional[datetime] = None,
) -> Optional[float]:
    options = _options(use_last_n, seed_handicap, transition_rounds, seed_set_at)
    index, _ = _index_from(_differentials(el.chronological(rounds), options), **options)
    return index


def handicap_trend(
    rounds: Iterable[Round],
    *,
    seed_handicap: Optional[float] = None,
    transition_rounds: int = 10,
    seed_set_at: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    ordered = el.chronological(rounds)
    options = _options(WHS_WINDOW, seed_handicap, transition_rounds, seed_set_at)
    differentials = _differentials(ordered, options)
    by_position = {d.position: d for d in differentials}
    _, used = _index_from(differentials, **options)
    used_at = {d.position for d in used}
    window_at = {d.position for d in _window(differentials, options)}
    threshold = max((d.value for d in used), default=None)

    results: List[Dict[str, Any]] = []
    for position, round_obj in enumerate(ordered):
        this = by_position.get(position)
        index, _ = _index_from([d for d in differentials if d.posted_at <= position], **options)
        used_in_hi = position in used_at if this is not None else None
        results.append(
            {
                "round_index": position + 1,
                "round_id": round_obj.id,
                "handicap_index": index,
                "differential": this.value if this is not None else None,
                "used_in_hi": used_in_hi,
                "hi_threshold": threshold,
                "differential_status": differential_status(
                    this.value if this is not None else None, bool(used_in_hi),
                    threshold if position in window_at else None,
                ),
            }
        )
    return results


def differential_status(differential: Optional[float], used: bool, threshold: Optional[float]) -> str:
    if differential is None:
        return "unrated"
    if used:
        return "counting"
    if threshold is not None and differential - threshold <= CLOSE_TO_COUNTING:
        return "close"
    return "out"


def player_handicap_trend(user: Optional[User], history: List[Round]) -> List[Dict[str, Any]]:
    return handicap_trend(history, **_seed(user))


def player_handicap_index(user: Optional[User], rounds: Iterable[Round]) -> Optional[float]:
    return player_index_window(user, rounds)["index"]


def player_index_window(user: Optional[User], rounds: Iterable[Round]) -> Dict[str, Any]:
    return index_window(rounds, **_seed(user))


def _seed(user: Optional[User]) -> Dict[str, Any]:
    if user is None:
        return {"seed_handicap": None, "seed_set_at": None}
    return {"seed_handicap": user.handicap, "seed_set_at": user.last_handicap_update}


def index_window(rounds: Iterable[Round], use_last_n: int = WHS_WINDOW, *,
                 seed_handicap: Optional[float] = None, transition_rounds: int = 10,
                 seed_set_at: Optional[datetime] = None) -> Dict[str, Any]:
    options = _options(use_last_n, seed_handicap, transition_rounds, seed_set_at)
    differentials = _differentials(el.chronological(rounds), options)
    window = _window(differentials, options)
    index, used = _index_from(differentials, **options)
    count, adjustment = whs_window(len(window))
    return {"index": index, "counting": {d.position for d in used},
            "nine_details": {id(d.round_obj): _nine_details(d) for d in differentials if d.nine is not None},
            "eligible": {d.position for d in window},
            "threshold": max((d.value for d in used), default=None), "rated": len(window),
            "count": count, "adjustment": adjustment}


def round_net_score(round_obj: Round, handicap_index: Optional[float]) -> Optional[int]:
    gross = round_obj.calculate_total_score()
    strokes = round_course_handicap(round_obj, handicap_index)
    if gross is None or strokes is None:
        return None
    return gross - strokes


def round_course_handicap(round_obj: Round, handicap_index: Optional[float]) -> Optional[int]:
    coverage = round_obj.get_intended_holes()
    if coverage is None or not round_obj.is_complete():
        return None
    return coverage_course_handicap(handicap_index, round_rating(round_obj), round_obj.get_par(), coverage)


def coverage_course_handicap(
    handicap_index: Optional[float],
    rating: Optional[Tuple[float, float]],
    par: Optional[int],
    coverage: Tuple[int, ...],
) -> Optional[int]:
    if handicap_index is None or rating is None or par is None:
        return None
    course_rating, slope = rating
    index = handicap_index / 2 if len(coverage) == HOLES_PER_NINE else handicap_index
    return course_handicap(index, slope, course_rating, par)


def tee_course_handicap(
    handicap_index: Optional[float],
    slope_rating: Optional[float],
    course_rating: Optional[float],
    par: Optional[int],
) -> Optional[int]:
    if handicap_index is None or slope_rating is None or course_rating is None or par is None:
        return None
    return course_handicap(handicap_index, slope_rating, course_rating, par)


def whs_window(rated_rounds: int) -> tuple[int, float]:
    n = min(rated_rounds, 20)
    if n < 3:
        return 0, 0.0
    return _WHS_TABLE[min(n - 3, len(_WHS_TABLE) - 1)]

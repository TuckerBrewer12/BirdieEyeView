from functools import wraps
from typing import Any, Callable, TypeVar

from models import HoleScore, Round

T = TypeVar("T")


def _refuse(*_args: Any, **_kwargs: Any) -> Any:
    raise TypeError("A round in a player's history is read-only; edit a freshly loaded one")


class SettledHoleScore(HoleScore):
    _apply_updates = _refuse


class SettledHoleScores(list):
    append = extend = insert = remove = pop = clear = sort = reverse = _refuse
    __setitem__ = __delitem__ = __iadd__ = __imul__ = _refuse

    def __reduce__(self) -> tuple:
        return type(self), (list(self),)


def round_fact(work_out: Callable[[Any], T]) -> Callable[[Any], T]:
    fact = f"{work_out.__module__}.{work_out.__qualname__}"

    @wraps(work_out)
    def remembered(round_: Any) -> T:
        if not isinstance(round_, SettledRound):
            return work_out(round_)
        known = vars(round_)
        if fact not in known:
            known[fact] = work_out(round_)
        return known[fact]

    return remembered


class SettledRound(Round):
    _apply_updates = _refuse

    scores_by_number = round_fact(Round.scores_by_number)
    pars_by_number = round_fact(Round.pars_by_number)
    handicaps_by_number = round_fact(Round.handicaps_by_number)
    to_par_by_number = round_fact(Round.to_par_by_number)
    get_intended_holes = round_fact(Round.get_intended_holes)
    scored_with_par = round_fact(Round.scored_with_par)
    is_complete = round_fact(Round.is_complete)
    calculate_total_score = round_fact(Round.calculate_total_score)
    total_to_par = round_fact(Round.total_to_par)
    get_par = round_fact(Round.get_par)
    get_total_putts = round_fact(Round.get_total_putts)
    get_total_gir = round_fact(Round.get_total_gir)
    get_score_counts = round_fact(Round.get_score_counts)
    get_tee = round_fact(Round.get_tee)
    _all_scored_holes = round_fact(Round.scored_holes)

    def scored_holes(self, numbers=None):
        return self._all_scored_holes() if numbers is None else super().scored_holes(numbers)


def settle(round_: Round) -> Round:
    if not isinstance(round_, SettledRound):
        for score in round_.hole_scores:
            object.__setattr__(score, "__class__", SettledHoleScore)
        vars(round_)["hole_scores"] = SettledHoleScores(round_.hole_scores)
        object.__setattr__(round_, "__class__", SettledRound)
    return round_

from datetime import datetime
from operator import attrgetter
from pydantic import Field, PrivateAttr, model_serializer, model_validator
from typing import Annotated, Any, Dict, List, Optional, Union, cast

from .base import BaseGolfModel, checked_list
from .course import Course
from .hole import HOLES_PER_NINE, HOLES_PER_ROUND, Hole
from .hole_score import HoleScore, ScoreKind, score_kind
from .hole_layout import FRONT_NINE, FULL_ROUND, HoleCoverage
from .tee import Tee
from .user_tee import UserTee


STRETCH_HOLES = 4
STRETCH_LEAST = 2

class Round(BaseGolfModel):
    id: Optional[str] = None
    course: Optional[Course] = None
    tee_box: Optional[str] = None
    date: Optional[datetime] = None
    hole_scores: Annotated[List[HoleScore], checked_list(HoleScore)] = Field(default_factory=list, validate_default=True)
    intended_holes: Optional[HoleCoverage] = None
    notes: Optional[str] = None
    course_name_played: Optional[str] = None
    user_tee: Optional[UserTee] = None

    total_putts: Optional[int] = Field(None, strict=True, ge=0, le=180)
    total_gir: Optional[int] = Field(None, strict=True, ge=0, le=18)
    _summary_sources: dict[str, Optional[tuple]] = PrivateAttr(default_factory=dict)

    @model_validator(mode='after')
    def check_intended_layout(self):
        layout = self.course.get_expected_holes() if self.course is not None else None
        if self.intended_holes is not None and layout is not None:
            if not set(self.intended_holes) <= set(layout):
                raise ValueError('Intended holes are outside the linked course layout')
        return self

    @model_validator(mode='after')
    def check_summary_bounds(self):
        coverage = self.get_intended_holes()
        count = len(coverage) if coverage is not None else 18
        if self.total_putts is not None and self.total_putts > count * 10:
            raise ValueError('Total putts exceeds intended hole coverage')
        if self.total_gir is not None and self.total_gir > count:
            raise ValueError('Total GIR exceeds intended hole coverage')
        return self

    def get_intended_holes(self) -> Optional[tuple[int, ...]]:
        if self.intended_holes is not None:
            return self.intended_holes
        if self.course is not None and self.course.total_holes == HOLES_PER_NINE:
            return FRONT_NINE
        if self.course is not None and self.course.get_expected_holes() == FULL_ROUND:
            return FULL_ROUND
        numbers = [score.hole_number for score in self.hole_scores if score.hole_number is not None]
        if len(numbers) == HOLES_PER_ROUND and set(numbers) == set(FULL_ROUND):
            return FULL_ROUND
        return None

    def _stat_fingerprint(self, field: str) -> tuple:
        relevant = ('hole_number', 'strokes', 'played', field)
        return self.get_intended_holes(), tuple(
            tuple((getattr(score, name), score.field_revision(name)) for name in relevant)
            for score in self.hole_scores
        )

    def model_post_init(self, _context: Any) -> None:
        for field, supplied in (('putts', self.total_putts), ('green_in_regulation', self.total_gir)):
            if supplied is not None:
                self._summary_sources[field] = self._stat_fingerprint(field)

    @model_serializer(mode='wrap')
    def serialize_current_totals(self, handler):
        data = handler(self)
        for field, value in (('total_putts', self.get_total_putts()), ('total_gir', self.get_total_gir())):
            if field in data:
                data[field] = value
        return data

    def _fields_updated(self, fields: set[str]) -> None:
        for summary, field in (('total_putts', 'putts'), ('total_gir', 'green_in_regulation')):
            if summary in fields:
                self._summary_sources[field] = self._stat_fingerprint(field)
            elif (source := self._summary_sources.get(field)) is not None and source != self._stat_fingerprint(field):
                self._summary_sources[field] = None

    def scored_holes(self, numbers=None) -> Optional[list[HoleScore]]:
        selected = [score for number, score in self.scores_by_number().items()
                    if number is not None and (numbers is None or number in numbers)]
        if any(score is None for score in selected):
            return None
        scored = [s for s in selected if s.strokes is not None and s.played is not False]
        intended = self.get_intended_holes()
        if intended is not None and not {s.hole_number for s in scored} <= set(intended):
            return None
        return sorted(scored, key=attrgetter('hole_number'))

    def scored_with_par(self) -> list[tuple[HoleScore, Optional[int]]]:
        pars = self.pars_by_number()
        return [(s, pars.get(s.hole_number)) for s in self.scored_holes() or []]

    def update_hole_score(self, hole_number: int, **values: Any) -> Optional[str]:
        score = self.get_hole_score(hole_number)
        if score is None:
            return 'Hole score is missing or ambiguous'
        candidate = score.model_copy(deep=True)
        error = candidate.update_fields(**values)
        if error is not None:
            return error
        scores = [candidate if item is score else item for item in self.hole_scores]
        return self.update_field('hole_scores', scores)

    def get_tee(self) -> Optional[Union[Tee, UserTee]]:
        if self.course and self.tee_box:
            matches = self.course.get_tee_matches(self.tee_box)
            if len(matches) > 1:
                return None
            if matches:
                return matches[0]
        if self.user_tee is not None:
            return self.user_tee
        return None

    def get_total_putts(self) -> Optional[int]:
        return self._stat_total('putts', self.total_putts)

    def get_total_gir(self) -> Optional[int]:
        return self._stat_total('green_in_regulation', self.total_gir)

    def _stat_total(self, field: str, supplied: Optional[int]) -> Optional[int]:
        scored = self.scored_holes()
        if scored is None:
            return None
        observations = [getattr(s, field) for s in scored]
        known = [value for value in observations if value is not None]
        if known:
            return sum(known) if len(known) == len(observations) else None
        if supplied is None:
            return None
        if self._summary_sources.get(field) == self._stat_fingerprint(field):
            return supplied
        return None

    def _stroke_total(self, numbers=None) -> Optional[int]:
        scored = self.scored_holes(numbers)
        return sum([s.strokes for s in scored]) if scored else None

    def calculate_total_score(self) -> Optional[int]:
        return self._stroke_total()

    def calculate_front_nine(self) -> Optional[int]:
        return self._nine_total(1, HOLES_PER_NINE)

    def calculate_back_nine(self) -> Optional[int]:
        return self._nine_total(HOLES_PER_NINE + 1, HOLES_PER_ROUND)

    def is_complete(self) -> bool:
        intended = self.get_intended_holes()
        scored = self.scored_holes()
        if intended is None or scored is None:
            return False
        if None in self.scores_by_number() and any(
            s.hole_number is None and s.strokes is not None for s in self.hole_scores
        ):
            return False
        return len(scored) == len(intended)

    def scores_by_number(self) -> dict[Optional[int], Optional[HoleScore]]:
        found: dict[Optional[int], Optional[HoleScore]] = {}
        for score in self.hole_scores:
            found[score.hole_number] = None if score.hole_number in found else score
        return found

    def pars_by_number(self) -> dict[Optional[int], Optional[int]]:
        pars = {number: hole.par if hole else None for number, hole in self._course_holes().items()}
        for number, score in self.scores_by_number().items():
            if score is None:
                pars[number] = None
            elif score.par_played is not None:
                pars[number] = score.par_played
        return pars

    def handicaps_by_number(self) -> dict[Optional[int], Optional[int]]:
        handicaps = {number: hole.handicap if hole else None for number, hole in self._course_holes().items()}
        for number, score in self.scores_by_number().items():
            if score is not None and score.handicap_played is not None:
                handicaps[number] = score.handicap_played
        return handicaps

    def to_par_by_number(self) -> dict[int, int]:
        pars = self.pars_by_number()
        return {
            number: score.strokes - par
            for number, score in self.scores_by_number().items()
            if number is not None and score is not None and score.strokes is not None
            and (par := pars.get(number)) is not None
        }

    def _course_holes(self) -> dict[Optional[int], Optional[Hole]]:
        return self.course.holes_by_number() if self.course else {}

    def get_hole_score(self, hole_number: int) -> Optional[HoleScore]:
        return self.scores_by_number().get(hole_number)

    def get_hole_par(self, hole_number: int) -> Optional[int]:
        return self.pars_by_number().get(hole_number)

    def get_par(self) -> Optional[int]:
        intended = self.get_intended_holes()
        if intended is None:
            return None
        if self.scored_holes() is None:
            return None
        by_number = self.pars_by_number()
        pars = [by_number.get(n) for n in intended]
        if None not in pars:
            return sum(pars)
        if self.course is not None and intended == self.course.get_expected_holes():
            if not any(s.par_played is not None for s in self.hole_scores):
                return self.course.get_par()
        return None

    def score_to_par(self, hole_number: int) -> Optional[int]:
        return self.to_par_by_number().get(hole_number)

    def get_score_type(self, hole_number: int) -> Optional[str]:
        score = self.get_hole_score(hole_number)
        par = self.get_hole_par(hole_number)
        if score and par:
            return score.get_score_type(par)
        return None

    def total_to_par(self) -> Optional[int]:
        pars = [par for _, par in self.scored_with_par()]
        total = self.calculate_total_score()
        return total - sum(pars) if total is not None and None not in pars else None

    def calculate_net_score(self, course_handicap: Optional[int] = None) -> Optional[int]:
        if course_handicap is not None and type(course_handicap) is not int:
            raise ValueError('Course Handicap must be an integer')
        if course_handicap is None or not self.is_complete():
            return None
        return self.calculate_total_score() - course_handicap

    def worst_stretch(self) -> Optional[Dict[str, int]]:
        to_par = self.to_par_by_number()
        worst: Optional[Dict[str, int]] = None
        for first in sorted(to_par):
            holes = range(first, first + STRETCH_HOLES)
            if any(h not in to_par for h in holes):
                continue
            over = sum(to_par[h] for h in holes)
            if over >= STRETCH_LEAST and (worst is None or over > worst["to_par"]):
                worst = {"first_hole": first, "last_hole": first + STRETCH_HOLES - 1, "to_par": over}
        return worst

    def running_to_par(self) -> Dict[int, int]:
        running: Dict[int, int] = {}
        total = 0
        for number, to_par in sorted(self.to_par_by_number().items()):
            total += to_par
            running[number] = total
        return running

    def played_par(self) -> Optional[int]:
        by_number = self.pars_by_number()
        pars = [by_number.get(s.hole_number) for s in self.hole_scores
                if s.strokes is not None and s.hole_number is not None]
        if not pars or None in pars:
            return None
        return sum(cast(List[int], pars))

    def get_score_counts(self) -> Dict[ScoreKind, int]:
        counts: Dict[ScoreKind, int] = {}
        for to_par in self.to_par_by_number().values():
            kind = score_kind(to_par)
            if kind is not None:
                counts[kind] = counts.get(kind, 0) + 1
        return counts

    def get_score_kind(self, hole_number: int) -> Optional[ScoreKind]:
        return score_kind(self.score_to_par(hole_number))

    def get_total_yardage(self) -> Optional[int]:
        tee = self.get_tee()
        coverage = self.get_intended_holes()
        return tee.get_total_yardage(coverage) if tee and coverage else None

    def get_hole_yardage(self, hole_number: int) -> Optional[int]:
        tee = self.get_tee()
        return tee.hole_yardages.get(hole_number) if tee else None

    def get_hole_handicap(self, hole_number: int) -> Optional[int]:
        return self.handicaps_by_number().get(hole_number)

    def get_fairways_hit(self) -> Optional[int]:
        fairways = [s.fairway_hit for s in self.hole_scores if s.fairway_hit is not None]
        return sum(fairways) if fairways else None

    def holes_played(self) -> int:
        return sum(1 for s in self.hole_scores if s.strokes is not None)

    def nine_yardage(self, first: int, last: int) -> Optional[int]:
        yards = [self.get_hole_yardage(n) for n in range(first, last + 1)]
        return None if any(y is None for y in yards) else sum(cast(List[int], yards))

    def nine_gir(self, first: int, last: int) -> Optional[int]:
        numbers = tuple(range(first, last + 1))
        scored = self.scored_holes(numbers)
        if scored is None or {s.hole_number for s in scored} != set(numbers):
            return None
        values = [s.green_in_regulation for s in scored]
        return None if any(value is None for value in values) else sum(values)

    def nine_putts(self, first: int, last: int) -> Optional[int]:
        numbers = tuple(range(first, last + 1))
        scored = self.scored_holes(numbers)
        if scored is None or {s.hole_number for s in scored} != set(numbers):
            return None
        values = [s.putts for s in scored]
        return None if any(value is None for value in values) else sum(values)

    def nine_to_par(self, first: int, last: int) -> Optional[int]:
        strokes = self._nine_total(first, last)
        par = self.nine_par(first, last)
        return strokes - par if strokes is not None and par is not None else None

    def nine_par(self, first: int, last: int) -> Optional[int]:
        by_number = self.pars_by_number()
        pars = [by_number.get(n) for n in range(first, last + 1)]
        return None if any(p is None for p in pars) else sum(cast(List[int], pars))

    def _nine_total(self, first: int, last: int) -> Optional[int]:
        numbers = tuple(range(first, last + 1))
        scored = self.scored_holes(numbers)
        if scored is None or {s.hole_number for s in scored} != set(numbers):
            return None
        return sum(s.strokes for s in scored)

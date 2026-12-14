from datetime import datetime
from pydantic import Field, PrivateAttr, model_serializer, model_validator
from typing import Annotated, Any, Callable, Dict, List, Optional, Union, cast

from .base import BaseGolfModel, checked_list, edit_count
from .course import Course
from .hole import HOLES_PER_NINE, HOLES_PER_ROUND
from .hole_score import HoleScore, ScoreKind, score_kind
from .hole_layout import FRONT_NINE, FULL_ROUND, HoleCoverage
from .tee import Tee
from .user_tee import UserTee


STRETCH_HOLES = 4
STRETCH_LEAST = 2
SCORED_CACHE = "_scored_holes_cache"
HOLES_CACHE = "_holes_by_number_cache"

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
        for field in ('putts', 'green_in_regulation'):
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
            elif self._summary_sources.get(field) != self._stat_fingerprint(field):
                self._summary_sources[field] = None

    def scored_holes(self, numbers=None) -> Optional[list[HoleScore]]:
        if numbers is not None:
            return self._find_scored_holes(numbers)
        scored = self._cached(SCORED_CACHE, self._find_all_scored_holes)
        return None if scored is None else list(scored)

    def _cached(self, name: str, compute: Callable[[], Any]) -> Any:
        key = (edit_count(), id(self))
        cached = self.__dict__.get(name)
        if cached is None or cached[0] != key:
            cached = self.__dict__[name] = (key, compute())
        return cached[1]

    def _find_all_scored_holes(self) -> Optional[list[HoleScore]]:
        return self._find_scored_holes(None)

    def _holes_numbered(self, hole_number: Optional[int]) -> list[HoleScore]:
        return self._cached(HOLES_CACHE, self._index_holes).get(hole_number, [])

    def _index_holes(self) -> dict[Optional[int], list[HoleScore]]:
        index: dict[Optional[int], list[HoleScore]] = {}
        for score in self.hole_scores:
            index.setdefault(score.hole_number, []).append(score)
        return index

    def _find_scored_holes(self, numbers) -> Optional[list[HoleScore]]:
        selected = [s for s in self.hole_scores if s.hole_number is not None
                    and (numbers is None or s.hole_number in numbers)]
        identities = [s.hole_number for s in selected]
        if len(identities) != len(set(identities)):
            return None
        scored = [s for s in selected if s.strokes is not None and s.played is not False]
        intended = self.get_intended_holes()
        if intended is not None and any(s.hole_number not in intended for s in scored):
            return None
        return scored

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
        if any(value is not None for value in observations):
            return sum(observations) if all(value is not None for value in observations) else None
        if supplied is None:
            return None
        if self._summary_sources.get(field) == self._stat_fingerprint(field):
            return supplied
        return None

    def _stroke_total(self, numbers=None) -> Optional[int]:
        scored = self.scored_holes(numbers)
        return sum(s.strokes for s in scored) if scored else None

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
        if any(s.hole_number is None and s.strokes is not None for s in self.hole_scores):
            return False
        return {s.hole_number for s in scored} == set(intended)

    def get_hole_score(self, hole_number: int) -> Optional[HoleScore]:
        matches = self._holes_numbered(hole_number)
        return matches[0] if len(matches) == 1 else None

    def get_hole_par(self, hole_number: int) -> Optional[int]:
        matches = self._holes_numbered(hole_number)
        if len(matches) > 1:
            return None
        score = matches[0] if matches else None
        if score is not None and score.par_played is not None:
            return score.par_played
        if self.course:
            hole = self.course.get_hole(hole_number)
            return hole.par if hole else None
        return None

    def get_par(self) -> Optional[int]:
        intended = self.get_intended_holes()
        if intended is None:
            return None
        if self.scored_holes() is None:
            return None
        pars = [self.get_hole_par(n) for n in intended]
        if all(par is not None for par in pars):
            return sum(pars)
        if self.course is not None and intended == self.course.get_expected_holes():
            if not any(s.par_played is not None for s in self.hole_scores):
                return self.course.get_par()
        return None

    def score_to_par(self, hole_number: int) -> Optional[int]:
        score = self.get_hole_score(hole_number)
        par = self.get_hole_par(hole_number)
        if score and par:
            return score.to_par(par)
        return None

    def get_score_type(self, hole_number: int) -> Optional[str]:
        score = self.get_hole_score(hole_number)
        par = self.get_hole_par(hole_number)
        if score and par:
            return score.get_score_type(par)
        return None

    def total_to_par(self) -> Optional[int]:
        scored = self.scored_holes()
        if not scored:
            return None
        pars = [self.get_hole_par(s.hole_number) for s in scored]
        if any(par is None for par in pars):
            return None
        return sum(s.strokes for s in scored) - sum(pars)

    def calculate_net_score(self, course_handicap: Optional[int] = None) -> Optional[int]:
        if course_handicap is not None and type(course_handicap) is not int:
            raise ValueError('Course Handicap must be an integer')
        if course_handicap is None or not self.is_complete():
            return None
        return self.calculate_total_score() - course_handicap

    def worst_stretch(self) -> Optional[Dict[str, int]]:
        to_par = {
            s.hole_number: self.score_to_par(s.hole_number)
            for s in self.hole_scores if s.hole_number is not None
        }
        worst: Optional[Dict[str, int]] = None
        for first in sorted(to_par):
            holes = range(first, first + STRETCH_HOLES)
            if any(to_par.get(h) is None for h in holes):
                continue
            over = sum(cast(int, to_par[h]) for h in holes)
            if over >= STRETCH_LEAST and (worst is None or over > worst["to_par"]):
                worst = {"first_hole": first, "last_hole": first + STRETCH_HOLES - 1, "to_par": over}
        return worst

    def running_to_par(self) -> Dict[int, int]:
        running: Dict[int, int] = {}
        total = 0
        for number in sorted(s.hole_number for s in self.hole_scores if s.hole_number is not None):
            to_par = self.score_to_par(number)
            if to_par is None:
                continue
            total += to_par
            running[number] = total
        return running

    def played_par(self) -> Optional[int]:
        pars = [self.get_hole_par(s.hole_number) for s in self.hole_scores
                if s.strokes is not None and s.hole_number is not None]
        if not pars or any(p is None for p in pars):
            return None
        return sum(cast(List[int], pars))

    def get_score_counts(self) -> Dict[ScoreKind, int]:
        counts: Dict[ScoreKind, int] = {}
        for s in self.hole_scores:
            kind = self.get_score_kind(s.hole_number) if s.hole_number is not None else None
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
        score = self.get_hole_score(hole_number)
        if score is not None and score.handicap_played is not None:
            return score.handicap_played
        hole = self.course.get_hole(hole_number) if self.course else None
        return hole.handicap if hole else None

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
        pars = [self.get_hole_par(n) for n in range(first, last + 1)]
        return None if any(p is None for p in pars) else sum(cast(List[int], pars))

    def _nine_total(self, first: int, last: int) -> Optional[int]:
        numbers = tuple(range(first, last + 1))
        scored = self.scored_holes(numbers)
        if scored is None or {s.hole_number for s in scored} != set(numbers):
            return None
        return sum(s.strokes for s in scored)

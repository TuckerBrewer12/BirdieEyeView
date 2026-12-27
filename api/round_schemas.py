from datetime import datetime
from typing import List, Optional, Tuple

from pydantic import Field

from api.course_schemas import CourseResponse
from api.schemas import ResponseModel
from models import UserTee
from models.hole_score import ScoreKind


class ScoreCounts(ResponseModel):
    eagle: int = 0
    birdie: int = 0
    par: int = 0
    bogey: int = 0
    double: int = 0
    triple: int = 0
    quad: int = 0


class HoleScoreResponse(ResponseModel):
    played: Optional[bool] = None
    hole_number: int
    strokes: Optional[int] = None
    net_score: Optional[int] = None
    putts: Optional[int] = None
    shots_to_green: Optional[int] = None
    fairway_hit: Optional[bool] = None
    green_in_regulation: Optional[bool] = None
    par_played: Optional[int] = None
    handicap_played: Optional[int] = None
    par: Optional[int] = None
    handicap: Optional[int] = None
    yardage: Optional[int] = None
    to_par: Optional[int] = None
    kind: Optional[ScoreKind] = None
    three_putt: bool = False
    running_to_par: Optional[int] = None


class NineFigures(ResponseModel):
    par: Optional[int] = None
    to_par: Optional[int] = None
    putts: Optional[int] = None
    gir: Optional[int] = None
    yards: Optional[int] = None


class Nines(ResponseModel):
    front: NineFigures = Field(default_factory=NineFigures)
    back: NineFigures = Field(default_factory=NineFigures)


class RoundFigures(ResponseModel):
    total_score: Optional[int] = None
    par: Optional[int] = None
    to_par: Optional[int] = None
    front_nine: Optional[int] = None
    back_nine: Optional[int] = None
    total_putts: Optional[int] = None
    total_gir: Optional[int] = None
    fairways_hit: Optional[int] = None
    nines: Nines = Field(default_factory=Nines)
    yards: Optional[int] = None
    score_counts: ScoreCounts = Field(default_factory=ScoreCounts)
    holes_played: int = 0


class HoleSummaryResponse(ResponseModel):
    hole_number: int
    strokes: Optional[int] = None
    kind: Optional[ScoreKind] = None
    running_to_par: Optional[int] = None


class RoundSummaryResponse(ResponseModel):
    id: str
    course_id: Optional[str] = None
    course_name: Optional[str] = None
    tee_box: Optional[str] = None
    date: Optional[datetime] = None
    holes: Optional[int] = None
    holes_played: Optional[int] = None
    total_score: Optional[int] = None
    to_par: Optional[int] = None
    front_nine: Optional[int] = None
    back_nine: Optional[int] = None
    total_putts: Optional[int] = None
    score_counts: ScoreCounts = Field(default_factory=ScoreCounts)
    hole_scores: List[HoleSummaryResponse] = Field(default_factory=list)
    best_rank: Optional[int] = None
    worst_rank: Optional[int] = None


class WorstStretch(ResponseModel):
    first_hole: int
    last_hole: int
    to_par: int


class RoundResponse(RoundFigures):
    intended_holes: Optional[Tuple[int, ...]] = None
    id: Optional[str] = None
    course: Optional[CourseResponse] = None
    tee_box: Optional[str] = None
    date: Optional[datetime] = None
    notes: Optional[str] = None
    course_name_played: Optional[str] = None
    user_tee: Optional[UserTee] = None
    hole_scores: List[HoleScoreResponse] = Field(default_factory=list)
    course_handicap: Optional[int] = None
    net_score: Optional[int] = None
    worst_stretch: Optional[WorstStretch] = None

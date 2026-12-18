from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Any, Dict, List, Literal, Optional, Tuple

from analytics.verdicts import ChangeVerdict
from api.messages import ERROR_CODES
from models import Hole, UserTee
from models.hole_score import ScoreKind
from services.scan_assembly import ConfidenceLevel


ErrorCode = Literal[tuple(ERROR_CODES.values())]


class ErrorResponse(BaseModel):
    detail: str
    code: Optional[ErrorCode] = None


class ResponseModel(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True, from_attributes=True)

    @model_validator(mode="before")
    @classmethod
    def serialize_domain(cls, value):
        if isinstance(value, BaseModel) and not isinstance(value, ResponseModel):
            return value.model_dump()
        return value


class ScoreCounts(ResponseModel):
    eagle: int = 0
    birdie: int = 0
    par: int = 0
    bogey: int = 0
    double: int = 0
    triple: int = 0
    quad: int = 0


class TeeResponse(ResponseModel):
    yardage_holes: Optional[Tuple[int, ...]] = None
    rating_holes: Optional[Tuple[int, ...]] = None
    ratings: List[Dict[str, Any]] = Field(default_factory=list)
    color: Optional[str] = None
    slope_rating: Optional[float] = None
    course_rating: Optional[float] = None
    hole_yardages: Dict[int, int] = Field(default_factory=dict)
    total_yardage: Optional[int] = None
    front_nine_yardage: Optional[int] = None
    back_nine_yardage: Optional[int] = None
    course_handicap: Optional[int] = None


class CourseResponse(ResponseModel):
    total_holes: Optional[int] = None
    id: Optional[str] = None
    name: Optional[str] = None
    external_course_id: Optional[str] = None
    location: Optional[str] = None
    user_id: Optional[str] = None
    par: Optional[int] = None
    front_nine_par: Optional[int] = None
    back_nine_par: Optional[int] = None
    holes: List[Hole] = Field(default_factory=list)
    tees: List[TeeResponse] = Field(default_factory=list)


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


class ScoreMix(ResponseModel):
    eagle: float = 0.0
    birdie: float = 0.0
    par: float = 0.0
    bogey: float = 0.0
    double: float = 0.0
    triple: float = 0.0
    quad: float = 0.0


class HandicapChange(ResponseModel):
    this_month: Optional[float] = None
    this_month_verdict: Optional[ChangeVerdict] = None


class WhsRound(ResponseModel):
    round_index: int
    course_name: Optional[str] = None
    course_rating: Optional[float] = None
    slope_rating: Optional[float] = None
    score: Optional[int] = None
    differential: Optional[float] = None
    used: bool = False


class WhsBreakdown(ResponseModel):
    rows: List[WhsRound] = Field(default_factory=list)
    window_size: int = 0
    count_used: int = 0
    adjustment: float = 0.0
    diff_avg: Optional[float] = None
    has_rated_rounds: bool = False


DifferentialStatus = Literal["counting", "close", "out", "unrated"]


class ScoreTrendRow(ResponseModel):
    holes: Optional[int] = None
    round_index: int
    round_id: Optional[str] = None
    total_score: Optional[int] = None
    to_par: Optional[int] = None
    par: Optional[int] = None
    course_name: Optional[str] = None
    rolling_average: Optional[float] = None
    score_counts: ScoreCounts = Field(default_factory=ScoreCounts)


class HandicapTrendRow(ResponseModel):
    round_index: int
    round_id: Optional[str] = None
    handicap_index: Optional[float] = None
    differential: Optional[float] = None
    used_in_hi: Optional[bool] = None
    hi_threshold: Optional[float] = None
    differential_status: DifferentialStatus = "unrated"
    in_window: bool = False


class DashboardResponse(ResponseModel):
    total_rounds: int = 0
    scoring_average: Optional[float] = None
    average_putts: Optional[float] = None
    average_gir: Optional[float] = None
    scoring_average_nine: Optional[float] = None
    best_round_nine: Optional[int] = None
    best_round_nine_id: Optional[str] = None
    best_round_nine_course: Optional[str] = None
    average_putts_nine: Optional[float] = None
    average_gir_nine: Optional[float] = None

    best_round: Optional[int] = None
    best_round_id: Optional[str] = None
    best_round_course: Optional[str] = None
    best_round_to_par: Optional[int] = None
    best_round_date: Optional[datetime] = None
    handicap_index: Optional[float] = None
    recent_rounds: List[RoundSummaryResponse]
    scoring_average_l5: Optional[float] = None
    scoring_average_change: Optional[float] = None
    scoring_average_verdict: Optional[ChangeVerdict] = None
    handicap_change: HandicapChange = Field(default_factory=HandicapChange)
    recent_score_mix: ScoreMix = Field(default_factory=ScoreMix)
    whs: WhsBreakdown = Field(default_factory=WhsBreakdown)
    score_trend: List[ScoreTrendRow] = Field(default_factory=list)
    handicap_trend: List[HandicapTrendRow] = Field(default_factory=list)
    rounds_this_year: int = 0


class PlayedCourseResponse(ResponseModel):
    id: str
    name: Optional[str] = None
    location: Optional[str] = None


class ComparisonFigure(ResponseModel):
    metric: Literal["score", "putts", "greens", "three_putts", "putts_per_gir", "scrambling"]
    value: Optional[float] = None
    average: Optional[float] = None
    difference: Optional[float] = None
    verdict: Optional[Literal["good", "bad", "neutral"]] = None


class ComparisonWindowResponse(ResponseModel):
    window: Literal["l5", "l20", "all"]
    rounds: int
    metrics: List[ComparisonFigure] = Field(default_factory=list)


class RoundComparisonResponse(ResponseModel):
    windows: List[ComparisonWindowResponse] = Field(default_factory=list)


GoalSaverType = Literal[
    "three_putt_bleed",
    "blowup_holes",
    "achilles_heel",
    "home_course_demon",
    "gir_opportunity",
    "scrambling_opportunity",
    "par5_opportunity",
]


class GoalSaver(ResponseModel):
    type: GoalSaverType
    strokes_saved: float
    percentage_of_gap: float
    headline: str
    detail: str
    data: Dict[str, Any] = Field(default_factory=dict)


class GoalAttempt(ResponseModel):
    round_id: Optional[str] = None
    score: int
    met_goal: bool


class GoalReportResponse(ResponseModel):
    nine_hole: Optional[Dict[str, Any]] = None
    scoring_average: Optional[float] = None
    lowest_score: Optional[int] = None
    scoring_goal: Optional[int] = None
    gap: Optional[float] = None
    on_track: bool = False
    progress_pct: Optional[float] = None
    rounds_meeting_goal: int = 0
    peak_gap: Optional[float] = None
    peak_meets_goal: Optional[bool] = None
    attempts: List[GoalAttempt] = Field(default_factory=list)
    savers: List[GoalSaver] = Field(default_factory=list)


class BenchmarkShape(ResponseModel):
    gir_percentage: Optional[float] = None
    scrambling_percentage: Optional[float] = None
    putts_per_gir: Optional[float] = None
    par3_to_par: Optional[float] = None
    par4_to_par: Optional[float] = None
    par5_to_par: Optional[float] = None


class ParTypeComparison(ResponseModel):
    par: Literal[3, 4, 5]
    average_to_par: Optional[float] = None
    benchmark_to_par: Optional[float] = None
    gap: Optional[float] = None
    verdict: Optional[Literal["ahead", "even", "behind"]] = None


class BenchmarkVerdicts(ResponseModel):
    gir_percentage: Optional[Literal["ahead", "even", "behind"]] = None
    scrambling_percentage: Optional[Literal["ahead", "even", "behind"]] = None
    putts_per_gir: Optional[Literal["ahead", "even", "behind"]] = None
    par3_to_par: Optional[Literal["ahead", "even", "behind"]] = None
    par4_to_par: Optional[Literal["ahead", "even", "behind"]] = None
    par5_to_par: Optional[Literal["ahead", "even", "behind"]] = None


class BenchmarkComparisonResponse(ResponseModel):
    against: Literal["handicap", "friend"]
    handicap: Optional[int] = None
    benchmark: Optional[BenchmarkShape] = None
    par_types: List[ParTypeComparison] = Field(default_factory=list)
    verdicts: BenchmarkVerdicts = Field(default_factory=BenchmarkVerdicts)


class CourseHoleStatsRow(ResponseModel):
    hole_number: int
    par: int
    sample_size: int
    average_score: float
    average_to_par: float
    difficulty_rank: int
    score_std_dev: Optional[float] = None
    gir_percentage: Optional[float] = None
    average_putts: Optional[float] = None
    putts_verdict: Optional[ChangeVerdict] = None
    score_mix: ScoreMix


class CourseAnalyticsResponse(ResponseModel):
    course_id: str
    rounds_played: int
    last_played: Optional[datetime] = None
    scoring_average: Optional[float] = None
    scoring_average_to_par: Optional[float] = None
    best_round_id: Optional[str] = None
    worst_round_id: Optional[str] = None
    rounds: List[RoundSummaryResponse] = Field(default_factory=list)
    score_trend: List[ScoreTrendRow] = Field(default_factory=list)
    holes: List[CourseHoleStatsRow] = Field(default_factory=list)
    hole_to_par_front_nine: Optional[float] = None
    hole_to_par_back_nine: Optional[float] = None
    hole_to_par_total: Optional[float] = None
    gir_front_nine: Optional[float] = None
    gir_back_nine: Optional[float] = None
    gir_total: Optional[float] = None


class CourseSummaryResponse(ResponseModel):
    id: str
    name: Optional[str] = None
    external_course_id: Optional[str] = None
    source: Literal["local", "external"] = "local"
    location: Optional[str] = None
    par: Optional[int] = None
    total_holes: int = 0
    tee_count: int = 0
    tees: List[str] = Field(default_factory=list)
    rounds_played: int = 0
    scoring_average: Optional[float] = None
    best_score: Optional[int] = None


class UserResponse(ResponseModel):
    email_verified: bool = False
    email_verified_at: Optional[datetime] = None
    last_handicap_update: Optional[datetime] = None
    id: str
    friend_code: Optional[str] = None
    name: Optional[str] = None
    email: Optional[str] = None
    home_course_id: Optional[str] = None
    scoring_goal_nine: Optional[int] = None
    handicap: Optional[float] = None
    created_at: Optional[datetime] = None
    scoring_goal: Optional[int] = None


class ScannedHole(ResponseModel):
    number: int
    par: Optional[int] = None
    handicap: Optional[int] = None


class ScannedTee(ResponseModel):
    color: Optional[str] = None
    slope_rating: Optional[float] = None
    course_rating: Optional[float] = None
    hole_yardages: Dict[str, int] = Field(default_factory=dict)
    course_handicap: Optional[int] = None


class ScannedCourse(ResponseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    par: Optional[int] = None
    holes: List[ScannedHole] = Field(default_factory=list)
    tees: List[ScannedTee] = Field(default_factory=list)


class ScannedHoleScore(ResponseModel):
    hole_number: int
    strokes: Optional[int] = None
    putts: Optional[int] = None
    shots_to_green: Optional[int] = None
    fairway_hit: Optional[bool] = None
    green_in_regulation: Optional[bool] = None


class ScannedRound(ResponseModel):
    course: Optional[ScannedCourse] = None
    tee_box: Optional[str] = None
    date: Optional[str] = None
    hole_scores: List[ScannedHoleScore] = Field(default_factory=list)
    notes: Optional[str] = None


class FieldConfidence(ResponseModel):
    final_confidence: float
    level: ConfidenceLevel
    validation_flags: List[str] = Field(default_factory=list)


class HoleFieldConfidence(ResponseModel):
    strokes: Optional[FieldConfidence] = None
    putts: Optional[FieldConfidence] = None
    green_in_regulation: Optional[FieldConfidence] = None


class HoleConfidence(ResponseModel):
    hole_number: int
    fields: HoleFieldConfidence
    overall: float
    level: ConfidenceLevel


class ScanConfidence(ResponseModel):
    overall: float
    level: ConfidenceLevel
    hole_scores: List[HoleConfidence] = Field(default_factory=list)


class ScanResponse(ResponseModel):
    round: ScannedRound
    confidence: ScanConfidence
    fields_needing_review: List[str] = Field(default_factory=list)


class OcrTextResponse(ResponseModel):
    ocr_text: str


class SaveScanResponse(ResponseModel):
    id: str
    total_score: Optional[int] = None


class DomainResponse(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _serialize_domain_model(cls, value: Any) -> Any:
        if isinstance(value, BaseModel) and not isinstance(value, DomainResponse):
            return value.model_dump()
        return value


class TeeRatingResponse(DomainResponse):
    hole_numbers: Tuple[int, ...]
    course_rating: Optional[float] = None
    slope_rating: Optional[float] = None


class TeeDataResponse(DomainResponse):
    total_yardage: Optional[int] = None
    hole_yardages: Dict[int, int] = {}
    yardage_holes: Optional[Tuple[int, ...]] = None
    course_rating: Optional[float] = None
    slope_rating: Optional[float] = None
    rating_holes: Optional[Tuple[int, ...]] = None
    ratings: List[TeeRatingResponse] = []


class UserTeeResponse(TeeDataResponse):
    id: Optional[str] = None
    user_id: str
    course_id: Optional[str] = None
    name: str
    created_at: Optional[datetime] = None


class FriendshipResponse(BaseModel):
    id: str
    requester_id: str
    addressee_id: str
    status: Literal["pending", "accepted", "declined", "blocked"]
    created_at: str
    updated_at: str
    requester_name: Optional[str] = None
    requester_email: Optional[str] = None
    addressee_name: Optional[str] = None
    addressee_email: Optional[str] = None
    friend_handicap_index: Optional[float] = None
    friend_last_played: Optional[str] = None

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import Field

from analytics.verdicts import ChangeVerdict
from api.round_schemas import RoundSummaryResponse, ScoreCounts
from api.schemas import ResponseModel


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


class PlayedNine(ResponseModel):
    round_id: Optional[str] = None
    date: Optional[str] = None
    course_name: Optional[str] = None
    score: int
    par: Optional[int] = None
    course_rating: Optional[float] = None
    slope_rating: Optional[float] = None
    differential: float


class NineDetails(ResponseModel):
    played: List[PlayedNine]
    estimate_index: Optional[float] = None
    expected: Optional[float] = None


class WhsRound(ResponseModel):
    nine_details: Optional[NineDetails] = None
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

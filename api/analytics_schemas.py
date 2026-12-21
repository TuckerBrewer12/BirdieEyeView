from typing import List, Literal, Optional

from pydantic import Field

from analytics.verdicts import ChangeVerdict
from api.achievement_schemas import NotableAchievements
from api.schemas import ResponseModel
from api.stats_schemas import HandicapTrendRow, ParTypeComparison, ScoreMix, ScoreTrendRow


class AnalyticsKpis(ResponseModel):
    scoring_average_nine: Optional[float] = None
    best_round_nine: Optional[int] = None
    average_putts_nine: Optional[float] = None
    scoring_average: Optional[float] = None
    gir_percentage: Optional[float] = None
    putts_per_gir: Optional[float] = None
    scrambling_percentage: Optional[float] = None
    up_and_down_percentage: Optional[float] = None
    handicap_index: Optional[float] = None
    total_rounds: int = 0
    best_round: Optional[int] = None
    best_round_id: Optional[str] = None
    best_round_course: Optional[str] = None
    average_putts: Optional[float] = None
    three_putts_per_round: Optional[float] = None
    three_putt_rate: Optional[float] = None


class NetScoreTrendRow(ResponseModel):
    round_index: int
    round_id: Optional[str] = None
    gross_score: Optional[int] = None
    course_handicap: Optional[int] = None
    net_score: Optional[int] = None
    course_name: Optional[str] = None
    to_par: Optional[int] = None
    rolling_average: Optional[float] = None


class GirTrendRow(ResponseModel):
    round_index: int
    round_id: Optional[str] = None
    total_gir: Optional[int] = None
    holes_played: int
    gir_percentage: Optional[float] = None
    rolling_average: Optional[float] = None


class PuttsTrendRow(ResponseModel):
    round_index: int
    round_id: Optional[str] = None
    total_putts: Optional[int] = None
    holes_played: int
    rolling_average: Optional[float] = None


class ThreePuttsTrendRow(ResponseModel):
    round_index: int
    round_id: Optional[str] = None
    three_putt_count: Optional[int]
    holes_with_putt_data: int
    three_putt_percentage: Optional[float]
    costly: bool = False


class ScoringByParRow(ResponseModel):
    par: int
    average_to_par: float
    average_strokes: float
    sample_size: int


class YardageScore(ResponseModel):
    to_par: int
    yardage: int


class ScoringByYardageBucket(ResponseModel):
    par: int
    bucket_label: str
    bucket_order: int
    average_to_par: float
    average_strokes: float
    gir_percentage: Optional[float] = None
    sample_size: int
    score_mix: ScoreMix = Field(default_factory=ScoreMix)
    worst: bool = False


class ScoringByYardageRow(ScoringByYardageBucket):
    raw_scores: List[YardageScore] = Field(default_factory=list)


class ScoringByHandicapRow(ResponseModel):
    handicap: int
    average_to_par: float
    sample_size: int
    hardest: bool = False


class GirVsNonGirRow(ResponseModel):
    bucket: Literal["GIR", "No GIR"]
    holes_counted: int
    eagle: Optional[float]
    birdie: Optional[float]
    par: Optional[float]
    bogey: Optional[float]
    double_bogey: Optional[float]
    triple_bogey: Optional[float]
    quad_bogey: Optional[float]

class PeakRound(ResponseModel):
    round_id: Optional[str] = None
    course_name: Optional[str] = None
    score: int


class PeakImpact(ResponseModel):
    kind: Literal["birdies", "bogeys", "doubles"]
    peak: float
    average: float
    strokes: float


class PeakGame(ResponseModel):
    rounds: List[PeakRound] = Field(default_factory=list)
    average: float
    impacts: List[PeakImpact] = Field(default_factory=list)


class HeadlineFigure(ResponseModel):
    metric: Literal["scoring_average", "gir_percentage", "average_putts", "scrambling_percentage", "three_putt_rate"]
    value: Optional[float] = None
    change: Optional[float] = None
    verdict: Optional[ChangeVerdict] = None
    trend: List[float] = Field(default_factory=list)


class PuttsPerHole(ResponseModel):
    holes: int = 0
    one_or_fewer: float = 0.0
    two: float = 0.0
    three_or_more: float = 0.0


class TourShortGame(ResponseModel):
    scrambling_percentage: float
    up_and_down_percentage: float


class AnalyticsResponse(ResponseModel):
    kpis: AnalyticsKpis = Field(default_factory=AnalyticsKpis)
    score_trend: List[ScoreTrendRow] = Field(default_factory=list)
    net_score_trend: List[NetScoreTrendRow] = Field(default_factory=list)
    gir_trend: List[GirTrendRow] = Field(default_factory=list)
    putts_trend: List[PuttsTrendRow] = Field(default_factory=list)
    three_putts_trend: List[ThreePuttsTrendRow] = Field(default_factory=list)
    scoring_by_par: List[ScoringByParRow] = Field(default_factory=list)
    scoring_by_yardage: List[ScoringByYardageRow] = Field(default_factory=list)
    scoring_by_handicap: List[ScoringByHandicapRow] = Field(default_factory=list)
    gir_vs_non_gir: List[GirVsNonGirRow] = Field(default_factory=list)
    handicap_trend: List[HandicapTrendRow] = Field(default_factory=list)
    notable_achievements: NotableAchievements = Field(default_factory=NotableAchievements)
    score_mix: ScoreMix = Field(default_factory=ScoreMix)
    peak_game: Optional[PeakGame] = None
    headline: List[HeadlineFigure] = Field(default_factory=list)
    putts_per_hole: PuttsPerHole = Field(default_factory=PuttsPerHole)
    tour_short_game: Optional[TourShortGame] = None
    next_level_handicap: Optional[int] = None
    par_types: List[ParTypeComparison] = Field(default_factory=list)

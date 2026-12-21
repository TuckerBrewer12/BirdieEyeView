from typing import List, Optional

from pydantic import Field

from api.achievement_schemas import NotableAchievements
from api.analytics_schemas import (
    AnalyticsResponse,
    GirTrendRow,
    GirVsNonGirRow,
    HeadlineFigure,
    NetScoreTrendRow,
    PeakGame,
    PuttsPerHole,
    PuttsTrendRow,
    ScoringByHandicapRow,
    ScoringByParRow,
    ScoringByYardageBucket,
    ThreePuttsTrendRow,
    TourShortGame,
)
from api.schemas import ResponseModel
from api.stats_schemas import HandicapTrendRow, ParTypeComparison, ScoreMix, ScoreTrendRow


class ScoringStats(ResponseModel):
    total_rounds: int = 0
    scoring_average: Optional[float] = None
    scoring_average_nine: Optional[float] = None
    best_round: Optional[int] = None
    best_round_nine: Optional[int] = None
    best_round_id: Optional[str] = None
    best_round_course: Optional[str] = None
    headline: List[HeadlineFigure] = Field(default_factory=list)
    score_trend: List[ScoreTrendRow] = Field(default_factory=list)
    net_score_trend: List[NetScoreTrendRow] = Field(default_factory=list)
    score_mix: ScoreMix = Field(default_factory=ScoreMix)
    scoring_by_par: List[ScoringByParRow] = Field(default_factory=list)
    par_types: List[ParTypeComparison] = Field(default_factory=list)
    scoring_by_yardage: List[ScoringByYardageBucket] = Field(default_factory=list)
    scoring_by_handicap: List[ScoringByHandicapRow] = Field(default_factory=list)
    peak_game: Optional[PeakGame] = None
    notable_achievements: NotableAchievements = Field(default_factory=NotableAchievements)


class ShortGameStats(ResponseModel):
    total_rounds: int = 0
    gir_percentage: Optional[float] = None
    putts_per_gir: Optional[float] = None
    scrambling_percentage: Optional[float] = None
    up_and_down_percentage: Optional[float] = None
    average_putts: Optional[float] = None
    average_putts_nine: Optional[float] = None
    three_putts_per_round: Optional[float] = None
    three_putt_rate: Optional[float] = None
    gir_trend: List[GirTrendRow] = Field(default_factory=list)
    gir_vs_non_gir: List[GirVsNonGirRow] = Field(default_factory=list)
    putts_trend: List[PuttsTrendRow] = Field(default_factory=list)
    three_putts_trend: List[ThreePuttsTrendRow] = Field(default_factory=list)
    putts_per_hole: PuttsPerHole = Field(default_factory=PuttsPerHole)
    tour_short_game: Optional[TourShortGame] = None


class HandicapStats(ResponseModel):
    handicap_index: Optional[float] = None
    next_level_handicap: Optional[int] = None
    handicap_trend: List[HandicapTrendRow] = Field(default_factory=list)


def section(model: type[ResponseModel], analytics: AnalyticsResponse) -> ResponseModel:
    return model.model_validate({**analytics.kpis.model_dump(), **analytics.model_dump(exclude={"kpis"})})

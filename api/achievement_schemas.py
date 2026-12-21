from typing import List, Optional

from pydantic import Field

from api.schemas import ResponseModel


class MilestoneEvent(ResponseModel):
    date: str
    course: str
    round_id: Optional[str] = None


class MilestoneAchievement(MilestoneEvent):
    in_window: bool = False


class UnderParEvent(MilestoneAchievement):
    score: int


class ThresholdMilestone(ResponseModel):
    threshold: int
    achievement: Optional[MilestoneAchievement] = None


class LifetimeScoringRecords(ResponseModel):
    lowest_round_nine: Optional[int] = None
    lowest_round: Optional[int] = None
    highest_round: Optional[int] = None
    lowest_9_holes: Optional[int] = None
    most_birdies_in_round: Optional[int] = None
    most_eagles_in_round: Optional[int] = None
    most_gir_in_round: Optional[int] = None
    fewest_putts_in_round: Optional[int] = None


class OneYearScoringRecords(ResponseModel):
    lowest_round_nine: Optional[int] = None
    lowest_round: Optional[int] = None
    most_birdies_in_round: Optional[int] = None
    most_gir_in_round: Optional[int] = None
    fewest_putts_in_round: Optional[int] = None


class ScoringRecords(ResponseModel):
    lifetime: LifetimeScoringRecords = Field(default_factory=LifetimeScoringRecords)
    one_year: OneYearScoringRecords = Field(default_factory=OneYearScoringRecords)


class LifetimeScoringRecordEvents(ResponseModel):
    lowest_round_nine: Optional[MilestoneEvent] = None
    lowest_round: Optional[MilestoneEvent] = None
    highest_round: Optional[MilestoneEvent] = None
    lowest_9_holes: Optional[MilestoneEvent] = None
    most_birdies_in_round: Optional[MilestoneEvent] = None
    most_eagles_in_round: Optional[MilestoneEvent] = None
    most_gir_in_round: Optional[MilestoneEvent] = None
    fewest_putts_in_round: Optional[MilestoneEvent] = None


class OneYearScoringRecordEvents(ResponseModel):
    lowest_round_nine: Optional[MilestoneEvent] = None
    lowest_round: Optional[MilestoneEvent] = None
    most_birdies_in_round: Optional[MilestoneEvent] = None
    most_gir_in_round: Optional[MilestoneEvent] = None
    fewest_putts_in_round: Optional[MilestoneEvent] = None


class ScoringRecordEvents(ResponseModel):
    lifetime: LifetimeScoringRecordEvents = Field(default_factory=LifetimeScoringRecordEvents)
    one_year: OneYearScoringRecordEvents = Field(default_factory=OneYearScoringRecordEvents)


class LifetimeCareerTotals(ResponseModel):
    total_albatrosses: int = 0
    total_rounds_played: int = 0
    total_holes_played: int = 0
    total_birdies: int = 0
    total_eagles: int = 0
    total_hole_in_ones: int = 0
    total_pars: int = 0
    total_bogeys: int = 0
    total_double_bogeys: int = 0
    total_triple_bogeys: int = 0
    total_quad_bogeys_plus: int = 0
    total_gir: int = 0
    total_3_putts: int = 0


class OneYearCareerTotals(ResponseModel):
    albatrosses: int = 0
    rounds_played: int = 0
    birdies: int = 0
    eagles: int = 0
    hole_in_ones: int = 0
    gir: int = 0
    double_bogeys: int = 0
    triple_bogeys: int = 0
    quad_bogeys_plus: int = 0
    three_putts: int = 0


class CareerTotals(ResponseModel):
    lifetime: LifetimeCareerTotals = Field(default_factory=LifetimeCareerTotals)
    one_year: OneYearCareerTotals = Field(default_factory=OneYearCareerTotals)


class PerformanceStreaks(ResponseModel):
    longest_birdie_streak: int = 0
    longest_par_streak: int = 0
    most_gir_in_a_row: int = 0
    longest_2_putt_or_less_streak: int = 0


class WindowedPerformanceStreaks(ResponseModel):
    lifetime: PerformanceStreaks = Field(default_factory=PerformanceStreaks)
    one_year: PerformanceStreaks = Field(default_factory=PerformanceStreaks)


class PerformanceStreakEvents(ResponseModel):
    longest_birdie_streak: Optional[MilestoneEvent] = None
    longest_par_streak: Optional[MilestoneEvent] = None
    most_gir_in_a_row: Optional[MilestoneEvent] = None
    longest_2_putt_or_less_streak: Optional[MilestoneEvent] = None


class WindowedPerformanceStreakEvents(ResponseModel):
    lifetime: PerformanceStreakEvents = Field(default_factory=PerformanceStreakEvents)
    one_year: PerformanceStreakEvents = Field(default_factory=PerformanceStreakEvents)


class LifetimeHomeCourseRecords(ResponseModel):
    home_course_name: Optional[str] = None
    lowest_score_on_home_course: Optional[int] = None
    most_rounds_played_at_home_course: int = 0


class OneYearHomeCourseRecords(ResponseModel):
    home_course_name: Optional[str] = None
    lowest_score_on_home_course: Optional[int] = None


class HomeCourseRecords(ResponseModel):
    lifetime: LifetimeHomeCourseRecords = Field(default_factory=LifetimeHomeCourseRecords)
    one_year: OneYearHomeCourseRecords = Field(default_factory=OneYearHomeCourseRecords)


class HomeCourseRecordEvent(ResponseModel):
    lowest_score_on_home_course: Optional[MilestoneEvent] = None


class HomeCourseRecordEvents(ResponseModel):
    lifetime: HomeCourseRecordEvent = Field(default_factory=HomeCourseRecordEvent)
    one_year: HomeCourseRecordEvent = Field(default_factory=HomeCourseRecordEvent)


class LifetimePuttingMilestones(ResponseModel):
    fewest_putts_in_round: Optional[int] = None
    most_1_putts_in_round: Optional[int] = None
    most_3_putts_in_round: Optional[int] = None
    putt_breaks: List[ThresholdMilestone] = Field(default_factory=list)


class OneYearPuttingMilestones(ResponseModel):
    fewest_putts_in_round: Optional[int] = None
    most_1_putts_in_round: Optional[int] = None
    most_3_putts_in_round: Optional[int] = None
    putting_milestones_achieved_from_lifetime_set: int = 0


class PuttingMilestones(ResponseModel):
    lifetime: LifetimePuttingMilestones = Field(default_factory=LifetimePuttingMilestones)
    one_year: OneYearPuttingMilestones = Field(default_factory=OneYearPuttingMilestones)


class PuttingMilestoneEvent(ResponseModel):
    fewest_putts_in_round: Optional[MilestoneEvent] = None
    most_1_putts_in_round: Optional[MilestoneEvent] = None
    most_3_putts_in_round: Optional[MilestoneEvent] = None


class PuttingMilestoneEvents(ResponseModel):
    lifetime: PuttingMilestoneEvent = Field(default_factory=PuttingMilestoneEvent)
    one_year: PuttingMilestoneEvent = Field(default_factory=PuttingMilestoneEvent)


class LifetimeGirMilestones(ResponseModel):
    gir_breaks: List[ThresholdMilestone] = Field(default_factory=list)
    highest_gir_percentage_in_round: Optional[float] = None
    most_gir_in_round: Optional[int] = None


class OneYearGirMilestones(ResponseModel):
    best_gir_round: Optional[MilestoneEvent] = None
    best_gir_in_round: Optional[int] = None
    highest_gir_percentage: Optional[float] = None
    gir_milestones_achieved_from_lifetime_set: int = 0


class GirMilestones(ResponseModel):
    lifetime: LifetimeGirMilestones = Field(default_factory=LifetimeGirMilestones)
    one_year: OneYearGirMilestones = Field(default_factory=OneYearGirMilestones)


class LifetimeGirMilestoneEvents(ResponseModel):
    highest_gir_percentage_in_round: Optional[MilestoneEvent] = None
    most_gir_in_round: Optional[MilestoneEvent] = None


class OneYearGirMilestoneEvents(ResponseModel):
    best_gir_round: Optional[MilestoneEvent] = None
    highest_gir_percentage: Optional[MilestoneEvent] = None


class GirMilestoneEvents(ResponseModel):
    lifetime: LifetimeGirMilestoneEvents = Field(default_factory=LifetimeGirMilestoneEvents)
    one_year: OneYearGirMilestoneEvents = Field(default_factory=OneYearGirMilestoneEvents)


class LifetimeRoundMilestones(ResponseModel):
    score_breaks: List[ThresholdMilestone] = Field(default_factory=list)
    under_par_position: int = 0
    first_round_under_par: Optional[UnderParEvent] = None
    first_eagle: Optional[MilestoneAchievement] = None
    first_hole_in_one: Optional[MilestoneAchievement] = None


class OneYearRoundMilestones(ResponseModel):
    new_personal_records_achieved: List[str] = Field(default_factory=list)
    new_personal_records_achieved_count: int = 0


class RoundMilestones(ResponseModel):
    lifetime: LifetimeRoundMilestones = Field(default_factory=LifetimeRoundMilestones)
    one_year: OneYearRoundMilestones = Field(default_factory=OneYearRoundMilestones)


class NineHoleRecords(ResponseModel):
    lowest_nine: Optional[int] = None
    fewest_putts_in_nine: Optional[int] = None
    most_birdies_in_nine: Optional[int] = None
    most_gir_in_nine: Optional[int] = None


class WindowedNineHoleRecords(ResponseModel):
    lifetime: NineHoleRecords = Field(default_factory=NineHoleRecords)
    one_year: NineHoleRecords = Field(default_factory=NineHoleRecords)


class NineHoleRecordEvents(ResponseModel):
    lowest_nine: Optional[MilestoneEvent] = None
    fewest_putts_in_nine: Optional[MilestoneEvent] = None
    most_birdies_in_nine: Optional[MilestoneEvent] = None
    most_gir_in_nine: Optional[MilestoneEvent] = None


class WindowedNineHoleRecordEvents(ResponseModel):
    lifetime: NineHoleRecordEvents = Field(default_factory=NineHoleRecordEvents)
    one_year: NineHoleRecordEvents = Field(default_factory=NineHoleRecordEvents)


class LifetimeNineHoleMilestones(ResponseModel):
    score_breaks: List[ThresholdMilestone] = Field(default_factory=list)
    under_par_position: int = 0
    first_nine_under_par: Optional[UnderParEvent] = None
    putt_breaks: List[ThresholdMilestone] = Field(default_factory=list)
    gir_breaks: List[ThresholdMilestone] = Field(default_factory=list)


class NineHoleMilestones(ResponseModel):
    lifetime: LifetimeNineHoleMilestones = Field(default_factory=LifetimeNineHoleMilestones)
    one_year: OneYearRoundMilestones = Field(default_factory=OneYearRoundMilestones)


class NineHoleAchievements(ResponseModel):
    records: WindowedNineHoleRecords = Field(default_factory=WindowedNineHoleRecords)
    records_events: WindowedNineHoleRecordEvents = Field(default_factory=WindowedNineHoleRecordEvents)
    milestones: NineHoleMilestones = Field(default_factory=NineHoleMilestones)


class NotableAchievements(ResponseModel):
    scoring_records: ScoringRecords = Field(default_factory=ScoringRecords)
    scoring_records_events: ScoringRecordEvents = Field(default_factory=ScoringRecordEvents)
    career_totals: CareerTotals = Field(default_factory=CareerTotals)
    best_performance_streaks: WindowedPerformanceStreaks = Field(default_factory=WindowedPerformanceStreaks)
    best_performance_streaks_events: WindowedPerformanceStreakEvents = Field(
        default_factory=WindowedPerformanceStreakEvents
    )
    home_course_records: HomeCourseRecords = Field(default_factory=HomeCourseRecords)
    home_course_records_events: HomeCourseRecordEvents = Field(default_factory=HomeCourseRecordEvents)
    putting_milestones: PuttingMilestones = Field(default_factory=PuttingMilestones)
    putting_milestones_events: PuttingMilestoneEvents = Field(default_factory=PuttingMilestoneEvents)
    gir_milestones: GirMilestones = Field(default_factory=GirMilestones)
    gir_milestones_events: GirMilestoneEvents = Field(default_factory=GirMilestoneEvents)
    round_milestones: RoundMilestones = Field(default_factory=RoundMilestones)
    nine_holes: NineHoleAchievements = Field(default_factory=NineHoleAchievements)
    window_days: int = 365

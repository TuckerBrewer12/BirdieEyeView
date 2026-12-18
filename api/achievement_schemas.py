from pydantic import Field

from api.schemas import (
    CareerTotals,
    GirMilestoneEvents,
    GirMilestones,
    HomeCourseRecordEvents,
    HomeCourseRecords,
    PuttingMilestoneEvents,
    PuttingMilestones,
    ResponseModel,
    RoundMilestones,
    ScoringRecordEvents,
    ScoringRecords,
    WindowedPerformanceStreakEvents,
    WindowedPerformanceStreaks,
)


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
    window_days: int = 365

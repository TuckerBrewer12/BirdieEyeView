from dataclasses import dataclass
from datetime import date
from typing import Optional

from fastapi import HTTPException, Query

from analytics import dashboard
from analytics.player_history import HOME_COURSE, Timeframe, timeframe_start
from api.input_validation import ensure_uuid_str
from api.messages import COURSE_ID_MUST_BE_A_VALID_UUID

MAX_ROUNDS = 500


@dataclass(frozen=True)
class StatsFilters:
    limit: int
    course_id: Optional[str]
    since: Optional[date]


def course_filter(course_id: Optional[str]) -> Optional[str]:
    if course_id == HOME_COURSE:
        return HOME_COURSE
    if not course_id or course_id == "all":
        return None
    try:
        return ensure_uuid_str(course_id, "course_id")
    except ValueError:
        raise HTTPException(422, COURSE_ID_MUST_BE_A_VALID_UUID) from None


def stats_filters(
    limit: int = Query(default=50, ge=1, le=MAX_ROUNDS),
    timeframe: Optional[Timeframe] = Query(default=None),
    course_id: Optional[str] = Query(default=None, description='A course id, "home" or "all".'),
) -> StatsFilters:
    return StatsFilters(limit, course_filter(course_id), timeframe_start(timeframe, dashboard.today()))

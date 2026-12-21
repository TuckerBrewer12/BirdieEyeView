from uuid import UUID

from fastapi import APIRouter, Depends

from analytics.history_cache import HistoryCache
from api import stats_answers as answers
from api.course_analytics_responses import course_analytics
from api.dependencies import get_current_user, get_db, get_histories
from api.stats_schemas import CourseAnalyticsResponse, MyCoursesResponse
from database.db_manager import DatabaseManager
from models import User

router = APIRouter()


@router.get("/courses", response_model=MyCoursesResponse)
async def list_my_courses(
    user: User = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
    histories: HistoryCache = Depends(get_histories),
):
    return MyCoursesResponse(items=await answers.played_courses(db, await histories.load(user), user))


@router.get("/courses/{course_id}", response_model=CourseAnalyticsResponse)
async def get_my_course(
    course_id: UUID,
    user: User = Depends(get_current_user),
    histories: HistoryCache = Depends(get_histories),
):
    history = await histories.load(user)
    return await history.answer(
        ("course", str(course_id)), lambda: course_analytics(str(course_id), history.window(course_id=str(course_id)))
    )

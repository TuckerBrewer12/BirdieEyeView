from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import Field

from api.schemas import ResponseModel
from models import Hole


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
    front_nine_course_handicap: Optional[int] = None
    back_nine_course_handicap: Optional[int] = None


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

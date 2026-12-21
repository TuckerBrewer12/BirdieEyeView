from datetime import datetime
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, model_validator

from api.schemas import Page, ResponseModel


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


class UserTeePage(Page[UserTeeResponse]):
    pass


class FriendshipPage(Page[FriendshipResponse]):
    pass

import asyncio
import inspect
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cached_property
from typing import Any, Awaitable, Callable, Dict, Hashable, List, Literal, Optional, Protocol, Sequence, TypeVar, Union

from analytics import best_rounds
from analytics import eligibility as el
from analytics import handicap as hcap
from analytics.achievements import notable_achievements
from analytics.settled_round import settle
from models import Round, User

HOME_COURSE = "home"
Timeframe = Literal["ytd", "1y"]
ANSWERS_KEPT = 32
T = TypeVar("T")


class RoundSource(Protocol):
    async def get_rounds_for_user(self, user_id: str, *, limit: Optional[int]) -> List[Round]: ...


class ManyRoundsSource(Protocol):
    async def get_rounds_for_users(self, user_ids: Sequence[str]) -> Dict[str, List[Round]]: ...


@dataclass(frozen=True)
class RoundWindow:
    rounds: List[Round]
    newest_first: List[Round]


def timeframe_start(timeframe: Optional[Timeframe], today: date) -> Optional[date]:
    if timeframe == "ytd":
        return date(today.year, 1, 1)
    if timeframe == "1y":
        return today - timedelta(days=365)
    return None


class PlayerHistory:
    def __init__(self, user: Optional[User], newest_first: Sequence[Round]):
        self.user = user
        self.newest_first = [settle(r) for r in newest_first]
        self.rounds = el.chronological(reversed(self.newest_first))
        self._achievements: Dict[Optional[date], Dict[str, Any]] = {}
        self._answers: "OrderedDict[Hashable, Any]" = OrderedDict()
        self._working: "Dict[Hashable, asyncio.Future[Any]]" = {}

    @classmethod
    async def load(cls, source: RoundSource, user: Optional[User]) -> "PlayerHistory":
        if user is None or user.id is None:
            return cls(user, [])
        return cls(user, await source.get_rounds_for_user(str(user.id), limit=None))

    @classmethod
    async def load_many(cls, source: ManyRoundsSource, users: Sequence[User]) -> List["PlayerHistory"]:
        rounds = await source.get_rounds_for_users([str(user.id) for user in users])
        return [cls(user, rounds.get(str(user.id), [])) for user in users]

    def window(
        self,
        *,
        limit: Optional[int] = None,
        course_id: Optional[str] = None,
        since: Optional[date] = None,
    ) -> RoundWindow:
        if course_id == HOME_COURSE:
            home = self.user.home_course_id if self.user is not None else None
            if home is None:
                return RoundWindow([], [])
            course_id = str(home)
        picked = [r for r in self.newest_first if _played_on(r, course_id) and _played_since(r, since)]
        if limit is not None:
            picked = picked[:limit]
        return RoundWindow(el.chronological(reversed(picked)), picked)

    async def answer(self, question: Hashable, work_out: Callable[[], Union[T, Awaitable[T]]]) -> T:
        if question in self._answers:
            self._answers.move_to_end(question)
            return self._answers[question]
        if question in self._working:
            return await self._working[question]
        answer: Any = work_out()
        if inspect.isawaitable(answer):
            self._working[question] = asyncio.ensure_future(answer)
            try:
                answer = await self._working[question]
            finally:
                del self._working[question]
        self._answers[question] = answer
        while len(self._answers) > ANSWERS_KEPT:
            self._answers.popitem(last=False)
        return answer

    def last_full_rounds(self, count: int) -> List[Round]:
        return best_rounds.full_rounds(self.rounds)[-count:]

    @property
    def handicap_index(self) -> Optional[float]:
        return self.index_window["index"]

    @cached_property
    def index_window(self) -> Dict[str, Any]:
        return hcap.player_index_window(self.user, self.rounds)

    @property
    def index_rounds(self) -> List[Round]:
        return [r for i, r in enumerate(self.rounds) if i in self.index_window["eligible"]]

    def achievements(self, today: Optional[date]) -> Dict[str, Any]:
        if today not in self._achievements:
            home = self.user.home_course_id if self.user is not None else None
            self._achievements[today] = notable_achievements(self.rounds, reference_date=today, home_course_id=home)
        return self._achievements[today]

    def handicap_rows(self, rounds: Sequence[Round]) -> List[Dict[str, Any]]:
        return [self._handicap_row_by_round[id(r)] for r in rounds]

    @cached_property
    def _handicap_row_by_round(self) -> Dict[int, Dict[str, Any]]:
        trend = hcap.player_handicap_trend(self.user, self.rounds)
        return {id(r): row for r, row in zip(self.rounds, trend)}


def _played_on(round_obj: Round, course_id: Optional[str]) -> bool:
    if course_id is None:
        return True
    return round_obj.course is not None and str(round_obj.course.id) == str(course_id)


def _played_since(round_obj: Round, since: Optional[date]) -> bool:
    if since is None:
        return True
    return round_obj.date is not None and round_obj.date.date() >= since

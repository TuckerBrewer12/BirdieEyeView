import asyncio
from collections import OrderedDict
from datetime import date
from typing import Awaitable, Callable, Dict, Hashable, Optional, Protocol, Tuple

from analytics.answer_cache import ANSWER_BYTES_KEPT, AnswerCache
from analytics.dashboard import today as utc_today
from analytics.player_figures import FigureCache, FigureSource
from analytics.player_history import PlayerHistory, RoundSource
from models import User

ROUNDS_KEPT = 2_000
INDEXES_KEPT = 10_000


class VersionedRoundSource(RoundSource, FigureSource, Protocol):
    async def get_stats_version(self, user_id: str) -> Optional[int]: ...


Key = Tuple[Optional[int], date, Tuple]


def _stat_fields(user: User) -> Tuple:
    return (user.handicap, user.last_handicap_update, user.home_course_id, user.scoring_goal, user.scoring_goal_nine)


class HistoryCache:
    def __init__(
        self,
        source: VersionedRoundSource,
        *,
        today: Callable[[], date] = utc_today,
        rounds: int = ROUNDS_KEPT,
        answer_bytes: int = ANSWER_BYTES_KEPT,
    ):
        self.source = source
        self.figures = FigureCache(source)
        self.answers = AnswerCache(answer_bytes)
        self.warming = asyncio.Lock()
        self.working: "Dict[Hashable, asyncio.Future[bytes]]" = {}
        self._today = today
        self._rounds_kept = rounds
        self._round_count = 0
        self._kept: "OrderedDict[str, Tuple[Key, PlayerHistory]]" = OrderedDict()
        self._indexes: "OrderedDict[str, Tuple[Key, Optional[float]]]" = OrderedDict()
        self._loading: Dict[str, asyncio.Lock] = {}

    @property
    def rounds_kept(self) -> int:
        return self._rounds_kept

    async def load(self, user: Optional[User]) -> PlayerHistory:
        if user is None or user.id is None:
            return await PlayerHistory.load(self.source, user)
        return await self.load_at(user, await self._key(user))

    async def player(self, user: User) -> "PlayerAnswers":
        return PlayerAnswers(self, user, await self._key(user))

    async def _key(self, user: User) -> Key:
        return (await self.source.get_stats_version(str(user.id)), self._today(), _stat_fields(user))

    async def load_at(self, user: User, key: Key) -> PlayerHistory:
        user_id = str(user.id)
        kept = self._kept_history(user_id, key)
        if kept is not None:
            return kept
        lock = self._loading.setdefault(user_id, asyncio.Lock())
        async with lock:
            kept = self._kept_history(user_id, key)
            if kept is None:
                kept = await PlayerHistory.load(self.source, user)
                self._keep(user_id, key, kept)
        if not lock.locked():
            self._loading.pop(user_id, None)
        return kept

    async def handicap_index(self, user: User) -> Optional[float]:
        user_id, key = str(user.id), await self._key(user)
        history = self._kept_history(user_id, key)
        if history is not None:
            return history.handicap_index
        kept = self._indexes.get(user_id)
        if kept is None or kept[0] != key:
            kept = (key, await PlayerHistory.load_handicap_index(self.source, user))
            self._indexes[user_id] = kept
        self._indexes.move_to_end(user_id)
        while len(self._indexes) > INDEXES_KEPT:
            self._indexes.popitem(last=False)
        return kept[1]

    async def _key(self, user: User) -> Key:
        return (await self.source.get_stats_version(str(user.id)), self._today(), _stat_fields(user))

    def _kept_history(self, user_id: str, key: Key) -> Optional[PlayerHistory]:
        kept = self._kept.get(user_id)
        if kept is None or kept[0] != key:
            return None
        self._kept.move_to_end(user_id)
        return kept[1]

    def _keep(self, user_id: str, key: Key, history: PlayerHistory) -> None:
        self._forget(user_id)
        self._kept[user_id] = (key, history)
        self._round_count += len(history.rounds)
        while self._round_count > self._rounds_kept and len(self._kept) > 1:
            self._forget(next(iter(self._kept)))

    def _forget(self, user_id: str) -> None:
        kept = self._kept.pop(user_id, None)
        if kept is not None:
            self._round_count -= len(kept[1].rounds)


class PlayerAnswers:
    def __init__(self, histories: HistoryCache, user: User, key: Key):
        self._histories = histories
        self._user = user
        self._user_id = str(user.id)
        self._key = key
        self._history: Optional[PlayerHistory] = None

    async def answer(self, question: Hashable, work_out: Callable[[PlayerHistory], Awaitable[bytes]]) -> bytes:
        answers, working = self._histories.answers, self._histories.working
        asked = (self._user_id, question, self._key)
        while True:
            kept = answers.get(*asked)
            if kept is not None:
                return kept
            if asked not in working:
                working[asked] = asyncio.ensure_future(self._work_out(question, work_out))
                working[asked].add_done_callback(lambda _: working.pop(asked))
                return await working[asked]
            shared = working[asked]
            await asyncio.wait([shared])
            if not shared.cancelled():
                return shared.result()

    async def _work_out(self, question: Hashable, work_out: Callable[[PlayerHistory], Awaitable[bytes]]) -> bytes:
        if self._history is None:
            self._history = await self._histories.load_at(self._user, self._key)
        answer = await work_out(self._history)
        self._histories.answers.keep(self._user_id, question, self._key, answer)
        return answer

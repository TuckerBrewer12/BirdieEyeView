import asyncio
from collections import OrderedDict
from datetime import date
from typing import Dict, List, NamedTuple, Optional, Protocol, Sequence, Tuple

from analytics.player_history import ManyRoundsSource, PlayerHistory
from models import User

PLAYERS_KEPT = 10_000
ROUNDS_PER_BATCH = 90

VersionedUser = Tuple[User, Optional[int]]


class PlayerFigures(NamedTuple):
    handicap_index: Optional[float]
    last_played: Optional[date]


class FigureSource(ManyRoundsSource, Protocol):
    async def get_round_counts(self, user_ids: Sequence[str]) -> Dict[str, int]: ...


def _figures_of(history: PlayerHistory) -> PlayerFigures:
    newest = history.newest_first[0].date if history.newest_first else None
    return PlayerFigures(history.handicap_index, newest.date() if newest is not None else None)


class FigureCache:
    def __init__(self, source: FigureSource, *, players: int = PLAYERS_KEPT, rounds_per_batch: int = ROUNDS_PER_BATCH):
        self._source = source
        self._players_kept = players
        self._rounds_per_batch = rounds_per_batch
        self._kept: "OrderedDict[str, Tuple[Optional[int], PlayerFigures]]" = OrderedDict()
        self._one_batch_at_a_time = asyncio.Lock()

    async def load(self, players: Sequence[VersionedUser]) -> Dict[str, PlayerFigures]:
        found, changed = self._split(players)
        if changed:
            for batch in await self._batches(changed):
                async with self._one_batch_at_a_time:
                    found |= await self._work_out(batch)
        return found

    def _split(self, players: Sequence[VersionedUser]) -> Tuple[Dict[str, PlayerFigures], List[VersionedUser]]:
        found, changed = {}, []
        for user, version in players:
            user_id = str(user.id)
            kept = self._kept.get(user_id)
            if kept is not None and kept[0] == version:
                self._kept.move_to_end(user_id)
                found[user_id] = kept[1]
            else:
                changed.append((user, version))
        return found, changed

    async def _batches(self, players: Sequence[VersionedUser]) -> List[List[VersionedUser]]:
        counts = await self._source.get_round_counts([str(user.id) for user, _ in players])
        batches: List[List[VersionedUser]] = [[]]
        rounds = 0
        for player in players:
            count = counts.get(str(player[0].id), 0)
            if batches[-1] and rounds + count > self._rounds_per_batch:
                batches.append([])
                rounds = 0
            batches[-1].append(player)
            rounds += count
        return batches

    async def _work_out(self, batch: Sequence[VersionedUser]) -> Dict[str, PlayerFigures]:
        found, changed = self._split(batch)
        if not changed:
            return found
        histories = await PlayerHistory.load_many(self._source, [user for user, _ in changed])
        for history, (user, version) in zip(histories, changed):
            found[str(user.id)] = figures = _figures_of(history)
            self._keep(str(user.id), version, figures)
            await asyncio.sleep(0)
        return found

    def _keep(self, user_id: str, version: Optional[int], figures: PlayerFigures) -> None:
        self._kept[user_id] = (version, figures)
        self._kept.move_to_end(user_id)
        while len(self._kept) > self._players_kept:
            self._kept.popitem(last=False)

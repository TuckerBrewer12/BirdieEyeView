from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from api import stats_answers


@pytest.mark.asyncio
async def test_the_latest_signed_in_players_that_fit_are_warmed_with_the_latest_kept_longest(monkeypatch):
    warmed = []
    monkeypatch.setattr(stats_answers, "warm", AsyncMock(side_effect=lambda db, histories, user_id: warmed.append(user_id)))
    monkeypatch.setattr(stats_answers, "WARM_PAUSE_SECONDS", 0)
    players = [("newest", 100), ("middle", 100), ("oldest", 100)]
    db = SimpleNamespace(users=SimpleNamespace(get_signed_in_players=AsyncMock(return_value=players)))

    await stats_answers.warm_signed_in_players(db, SimpleNamespace(rounds_kept=250))

    assert warmed == ["middle", "newest"]

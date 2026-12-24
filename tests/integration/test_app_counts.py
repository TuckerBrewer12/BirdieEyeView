import asyncio

import asyncpg
import pytest

from database.repositories import app_counts_repo
from tests.integration.test_api_e2e import api, custom_course, save_round, upload
from tests.test_scan_assembly import _load_hmb_markdown

pytestmark = pytest.mark.integration

__all__ = ["api"]

READABLE = {
    "ocr_text": _load_hmb_markdown(),
    "user_context": "my name is G. scores written to par. no putts recorded. name on score row.",
}
UNREADABLE = {"ocr_text": "No legible score rows"}


def scan(api, card: dict) -> int:
    return api.client.post("/api/scan/extract", files=upload(), data=card).status_code


def owner_of_app(api, monkeypatch) -> dict:
    monkeypatch.setenv("APP_OWNER_EMAILS", "owner@example.com")
    return api.user("owner@example.com")


def counts(api, viewer: dict) -> dict:
    response = api.client.get("/api/stats/app", headers=viewer["headers"])
    assert response.status_code == 200, response.text
    return response.json()


def test_every_scan_adds_one_tally_in_order(api, monkeypatch):
    owner = owner_of_app(api, monkeypatch)
    before = counts(api, owner)
    assert (before["scans_worked"], before["scans_failed"], before["recent_scans"]) == (0, 0, [])
    assert before["scans_counted_since"] is None

    assert [scan(api, card) for card in (READABLE, UNREADABLE, READABLE)] == [200, 422, 200]
    assert api.client.post("/api/scan/extract").status_code == 422

    after = counts(api, owner)
    assert (after["scans_worked"], after["scans_failed"]) == (2, 1)
    assert after["recent_scans"] == [True, False, True]
    assert after["scans_counted_since"] is not None


def test_tallies_keep_the_latest_scans_and_count_them_all(api, monkeypatch):
    monkeypatch.setattr(app_counts_repo, "RECENT_SCANS", 2)
    owner = owner_of_app(api, monkeypatch)
    for card in (READABLE, READABLE, UNREADABLE):
        scan(api, card)

    after = counts(api, owner)
    assert (after["scans_worked"], after["scans_failed"], after["recent_scans"]) == (2, 1, [True, False])


def test_a_scan_still_answers_when_its_tally_cannot_be_saved(api):
    async def drop_table():
        conn = await asyncpg.connect(api.url)
        try:
            await conn.execute("DROP TABLE users.scan_attempts")
        finally:
            await conn.close()

    asyncio.run(drop_table())
    assert [scan(api, card) for card in (READABLE, UNREADABLE)] == [200, 422]


def test_users_are_counted_by_how_far_they_got(api, monkeypatch):
    owner = owner_of_app(api, monkeypatch)
    player = api.user("player@example.com")
    api.register("unverified@example.com")
    course = custom_course(api, player)
    save_round(api, player, course)
    save_round(api, player, course, date="2026-10-02")

    found = counts(api, owner)
    assert (found["users"], found["verified_users"], found["new_users_30_days"]) == (3, 2, 3)
    assert (found["users_with_a_round"], found["users_with_a_round_30_days"]) == (1, 1)


def test_only_owners_see_the_counts(api, monkeypatch):
    owner = owner_of_app(api, monkeypatch)
    player = api.user("player@example.com")

    assert api.client.get("/api/stats/app", headers=player["headers"]).status_code == 403
    assert api.client.get("/api/stats/app").status_code == 401
    is_owner = lambda who: api.client.get("/api/auth/me", headers=who["headers"]).json()["is_app_owner"]
    assert (is_owner(owner), is_owner(player)) == (True, False)
    assert api.login("owner@example.com").json()["is_app_owner"] is True

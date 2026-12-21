import asyncio
import uuid

import asyncpg
import pytest

from database.repositories.round_repo import RoundRepositoryDB
from tests.integration.test_api_e2e import PASSWORD, _create_master_course, api, custom_course, save_round

pytestmark = pytest.mark.integration

__all__ = ["api"]


def raw_version(api, user: dict) -> int | None:
    async def read() -> int | None:
        pool = await asyncpg.create_pool(api.url, min_size=1, max_size=1)
        try:
            return await RoundRepositoryDB(pool, None).get_stats_version(user["id"])
        finally:
            await pool.close()

    return asyncio.run(read())


def version(api, user: dict) -> int:
    return raw_version(api, user) or 0


def sql(api, statement: str, *args) -> None:
    async def run() -> None:
        conn = await asyncpg.connect(api.url)
        try:
            await conn.execute(statement, *args)
        finally:
            await conn.close()

    asyncio.run(run())


def moves(api, user: dict, change) -> bool:
    before = version(api, user)
    change()
    return version(api, user) > before


def ok(response, status: int = 200):
    assert response.status_code == status, response.text
    return response


def test_every_write_that_feeds_stats_moves_the_players_version(api):
    alice = api.user("alice@example.com")
    assert raw_version(api, alice) is None
    home = custom_course(api, alice)
    other = custom_course(api, alice, name="Other Links")
    h = alice["headers"]
    round_id = None

    def save():
        nonlocal round_id
        round_id = save_round(api, alice, home)

    tee = {}

    def add_tee():
        tee["id"] = ok(api.client.post(f"/api/users/{alice['id']}/tees", headers=h,
                                       json={"name": "Gold", "course_id": home, "slope_rating": 130}), 201).json()["id"]

    writes = {
        "save a scanned round": save,
        "edit a hole": lambda: ok(api.client.put(f"/api/rounds/{round_id}", headers=h,
                                                 json={"hole_scores": [{"hole_number": 1, "strokes": 3}]})),
        "edit round notes": lambda: ok(api.client.put(f"/api/rounds/{round_id}", headers=h, json={"notes": "windy"})),
        "rename a played course": lambda: ok(api.client.put(f"/api/courses/{home}", headers=h, json={"name": "Home 2"})),
        "set a scoring goal": lambda: ok(api.client.patch(f"/api/users/{alice['id']}", headers=h, json={"scoring_goal": 80})),
        "set a nine-hole goal": lambda: ok(api.client.patch(f"/api/users/{alice['id']}", headers=h, json={"scoring_goal_nine": 40})),
        "set a home course": lambda: ok(api.client.patch(f"/api/users/{alice['id']}", headers=h, json={"home_course_id": home})),
        "set a handicap": lambda: ok(api.client.patch(f"/api/users/{alice['id']}", headers=h, json={"handicap": 7.5})),
        "add a tee": add_tee,
        "edit a tee": lambda: ok(api.client.put(f"/api/users/{alice['id']}/tees/{tee['id']}", headers=h, json={"slope_rating": 131})),
        "delete a tee": lambda: ok(api.client.delete(f"/api/users/{alice['id']}/tees/{tee['id']}", headers=h), 204),
        "link another course": lambda: ok(api.client.post(f"/api/rounds/{round_id}/link-course", headers=h,
                                                          json={"course_id": other})),
        "delete the round": lambda: ok(api.client.delete(f"/api/rounds/{round_id}", headers=h), 204),
    }

    assert [name for name, write in writes.items() if not moves(api, alice, write)] == []


def test_writes_that_cannot_change_stats_leave_the_version_alone(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    save_round(api, alice, custom_course(api, alice))
    bobs_course = custom_course(api, bob, name="Bob Links")

    unrelated = {
        "log in": lambda: ok(api.login("alice@example.com", PASSWORD)),
        "same goal again": lambda: ok(api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={})),
        "another player's course": lambda: ok(api.client.put(f"/api/courses/{bobs_course}", headers=bob["headers"],
                                                             json={"name": "Bob Links 2"})),
        "another player's round": lambda: save_round(api, bob, bobs_course),
    }

    assert [name for name, write in unrelated.items() if moves(api, alice, write)] == []


def test_a_master_course_change_moves_every_player_of_that_course_only(api):
    alice, bob, carol = (api.user(f"{name}@example.com") for name in ("alice", "bob", "carol"))
    shared = asyncio.run(_create_master_course(api.url))
    save_round(api, alice, shared)
    save_round(api, bob, shared)
    course_id = uuid.UUID(shared)
    edits = [
        ("UPDATE courses.holes SET par = 5 WHERE course_id = $1 AND hole_number = 1", course_id),
        ("UPDATE courses.tees SET course_rating = 70.1 WHERE course_id = $1", course_id),
        ("UPDATE courses.tee_yardages SET yardage = 401 WHERE tee_id IN (SELECT id FROM courses.tees WHERE course_id = $1)", course_id),
        ("INSERT INTO courses.tee_ratings (tee_id, hole_numbers, course_rating) "
         "SELECT id, ARRAY(SELECT generate_series(1, 9)), 35.0 FROM courses.tees WHERE course_id = $1", course_id),
    ]

    for statement, arg in edits:
        before = {name: version(api, user) for name, user in (("alice", alice), ("bob", bob), ("carol", carol))}
        sql(api, statement, arg)
        after = {name: version(api, user) for name, user in (("alice", alice), ("bob", bob), ("carol", carol))}
        assert {name: after[name] > before[name] for name in before} == {"alice": True, "bob": True, "carol": False}, statement


def test_deleting_a_player_with_rounds_still_works(api):
    alice = api.user("alice@example.com")
    save_round(api, alice, custom_course(api, alice))

    sql(api, "DELETE FROM users.users WHERE id = $1", uuid.UUID(alice["id"]))

    assert raw_version(api, alice) is None


def test_hole_and_tee_rating_rows_written_on_their_own_move_their_owner(api):
    alice = api.user("alice@example.com")
    course = custom_course(api, alice)
    round_id = uuid.UUID(save_round(api, alice, course))
    tee_id = uuid.UUID(ok(api.client.post(f"/api/users/{alice['id']}/tees", headers=alice["headers"],
                                          json={"name": "Gold", "course_id": course}), 201).json()["id"])
    edits = {
        "hole score": ("UPDATE users.hole_scores SET putts = 1 WHERE round_id = $1 AND hole_number = 2", round_id),
        "tee rating": ("INSERT INTO users.user_tee_ratings (tee_id, hole_numbers, course_rating) "
                       "VALUES ($1, ARRAY(SELECT generate_series(1, 9)), 35.0)", tee_id),
    }

    assert [name for name, (statement, arg) in edits.items() if not moves(api, alice, lambda s=statement, a=arg: sql(api, s, a))] == []


def test_stats_pages_show_each_change_straight_after_it_is_made(api):
    alice = api.user("alice@example.com")
    h = alice["headers"]
    course = custom_course(api, alice)
    first = save_round(api, alice, course, over=10, date="2026-10-01")
    pages = {
        "dashboard": f"/api/stats/dashboard/{alice['id']}",
        "analytics": f"/api/stats/analytics/{alice['id']}",
        "course": f"/api/stats/course-analytics/{alice['id']}/{course}",
        "comparison": f"/api/stats/compare/{alice['id']}/{first}",
    }

    def read():
        return {name: ok(api.client.get(url, headers=h)).json() for name, url in pages.items()}

    before = read()
    assert read() == before
    second = save_round(api, alice, course, over=2, date="2026-10-02")
    after_save = read()
    ok(api.client.put(f"/api/rounds/{second}", headers=h, json={"hole_scores": [{"hole_number": 1, "strokes": 3}]}))
    after_edit = read()
    ok(api.client.delete(f"/api/rounds/{second}", headers=h), 204)
    after_delete = read()

    assert (before["dashboard"]["total_rounds"], after_save["dashboard"]["total_rounds"]) == (1, 2)
    assert after_save["dashboard"]["best_round"] == 74
    assert after_edit["dashboard"]["best_round"] == 72
    assert after_save["analytics"]["kpis"]["total_rounds"] == 2
    assert all(after_edit[name] != after_save[name] for name in ("dashboard", "analytics", "course"))
    assert after_delete == before

    ok(api.client.patch(f"/api/users/{alice['id']}", headers=h, json={"scoring_goal": 85}))
    goal = ok(api.client.get(f"/api/stats/{alice['id']}/goal-report", headers=h)).json()
    ok(api.client.patch(f"/api/users/{alice['id']}", headers=h, json={"scoring_goal": 75}))
    assert ok(api.client.get(f"/api/stats/{alice['id']}/goal-report", headers=h)).json()["scoring_goal"] == 75
    assert goal["scoring_goal"] == 85

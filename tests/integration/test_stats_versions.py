import asyncio
import uuid
from unittest.mock import AsyncMock

import asyncpg
import pytest

from analytics.history_cache import HistoryCache
from api import stats_answers
from api.dependencies import app_histories
from api.error_responses import UNEXPECTED_ERROR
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


def test_a_transaction_moves_each_player_once_however_many_rows_it_changes(api):
    alice, bob = (api.user(f"{name}@example.com") for name in ("alice", "bob"))
    shared = asyncio.run(_create_master_course(api.url))
    save_round(api, alice, shared)
    save_round(api, bob, shared)
    course_id = uuid.UUID(shared)
    change_every_hole = "UPDATE courses.holes SET par = $2 WHERE course_id = $1"
    change_every_yardage = ("UPDATE courses.tee_yardages SET yardage = yardage + 1 "
                            "WHERE tee_id IN (SELECT id FROM courses.tees WHERE course_id = $1)")

    async def two_statements_one_in_a_savepoint(conn):
        async with conn.transaction():
            await conn.execute(change_every_hole, course_id, 5)
            async with conn.transaction():
                await conn.execute(change_every_yardage, course_id)

    async def change_after_an_undone_savepoint(conn):
        async with conn.transaction():
            undone = conn.transaction()
            await undone.start()
            await conn.execute(change_every_hole, course_id, 3)
            await undone.rollback()
            await conn.execute(change_every_yardage, course_id)

    async def undone_transaction(conn):
        undone = conn.transaction()
        await undone.start()
        await conn.execute(change_every_hole, course_id, 3)
        await undone.rollback()

    async def two_transactions_at_once(conn):
        other = await asyncpg.connect(api.url)
        try:
            async with conn.transaction():
                await conn.execute(change_every_hole, course_id, 4)
                waiting = asyncio.create_task(other.execute("UPDATE users.users SET scoring_goal = 77 WHERE id = ANY($1::uuid[])",
                                                            [uuid.UUID(alice["id"]), uuid.UUID(bob["id"])]))
                await asyncio.sleep(0.2)
                assert not waiting.done()
                await conn.execute(change_every_yardage, course_id)
            await waiting
        finally:
            await other.close()

    async def run(change):
        conn = await asyncpg.connect(api.url)
        try:
            await change(conn)
        finally:
            await conn.close()

    moved = {}
    for change in (two_statements_one_in_a_savepoint, change_after_an_undone_savepoint, undone_transaction,
                   two_transactions_at_once):
        before = version(api, alice), version(api, bob)
        asyncio.run(run(change))
        moved[change.__name__] = (version(api, alice) - before[0], version(api, bob) - before[1])

    assert moved == {
        "two_statements_one_in_a_savepoint": (1, 1),
        "change_after_an_undone_savepoint": (1, 1),
        "undone_transaction": (0, 0),
        "two_transactions_at_once": (2, 2),
    }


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

    assert (before["dashboard"]["total_rounds"], after_save["dashboard"]["total_rounds"], after_save["dashboard"]["best_round"],
            after_edit["dashboard"]["best_round"], after_save["analytics"]["kpis"]["total_rounds"]) == (1, 2, 74, 72, 2)
    assert all(after_edit[name] != after_save[name] for name in ("dashboard", "analytics", "course"))
    assert after_delete == before

    ok(api.client.patch(f"/api/users/{alice['id']}", headers=h, json={"scoring_goal": 85}))
    goal = ok(api.client.get(f"/api/stats/{alice['id']}/goal-report", headers=h)).json()
    ok(api.client.patch(f"/api/users/{alice['id']}", headers=h, json={"scoring_goal": 75}))
    assert ok(api.client.get(f"/api/stats/{alice['id']}/goal-report", headers=h)).json()["scoring_goal"] == 75
    assert goal["scoring_goal"] == 85


def test_a_write_works_the_pages_out_ahead_and_unchanged_pages_come_back_as_304(api, monkeypatch):
    alice = api.user("alice@example.com")
    h = alice["headers"]
    course = custom_course(api, alice)
    ok(api.client.patch(f"/api/users/{alice['id']}", headers=h, json={"scoring_goal": 80}))
    reads = []
    loads = RoundRepositoryDB.get_rounds_for_user

    async def counted(self, user_id, **kwargs):
        reads.append(user_id)
        return await loads(self, user_id, **kwargs)

    monkeypatch.setattr(RoundRepositoryDB, "get_rounds_for_user", counted)
    save_round(api, alice, course)
    warmed = len(reads)
    pages = [f"/api/stats/dashboard/{alice['id']}", f"/api/stats/analytics/{alice['id']}?limit=50",
             f"/api/stats/analytics/{alice['id']}?limit=500", f"/api/stats/{alice['id']}/goal-report?limit=50"]
    first = [ok(api.client.get(url, headers=h)) for url in pages]
    again = [api.client.get(url, headers={**h, "If-None-Match": r.headers["etag"]}) for url, r in zip(pages, first)]

    assert (warmed, len(reads)) == (1, 1)
    assert [r.status_code for r in again] == [304] * len(pages)
    save_round(api, alice, course, date="2026-10-02")
    assert ok(api.client.get(pages[0], headers={**h, "If-None-Match": first[0].headers["etag"]})).json()["total_rounds"] == 2


def test_signing_in_opening_the_app_and_restarting_work_the_dashboard_out_ahead(api, monkeypatch):
    alice = api.user("alice@example.com")
    save_round(api, alice, custom_course(api, alice))
    reads = []
    loads = RoundRepositoryDB.get_rounds_for_user

    async def counted(self, user_id, **kwargs):
        reads.append(user_id)
        return await loads(self, user_id, **kwargs)

    monkeypatch.setattr(RoundRepositoryDB, "get_rounds_for_user", counted)
    dashboard = f"/api/stats/dashboard/{alice['id']}"

    state = api.client.app.state
    for opened in (lambda: api.login("alice@example.com"), lambda: api.client.get("/api/auth/me", headers=alice["headers"])):
        state.histories, before = None, len(reads)
        ok(opened())
        warmed = len(reads) - before
        ok(api.client.get(dashboard, headers=alice["headers"]))
        assert (warmed, len(reads) - before) == (1, 1)

    state.histories = None
    api.client.portal.call(stats_answers.warm_signed_in_players, state.db_manager, app_histories(state, state.db_manager))
    assert reads == [alice["id"]] * 3
    ok(api.client.get(dashboard, headers=alice["headers"]))
    assert len(reads) == 3


def test_a_friends_list_shows_each_friends_change_and_reads_only_that_friends_rounds(api, monkeypatch):
    alice, *friends = (api.user(f"{name}@example.com") for name in ("alice", "bob", "carol", "dave"))
    bob, carol, dave = friends
    shared = asyncio.run(_create_master_course(api.url))
    for friend in friends:
        code = ok(api.client.get(f"/api/users/{friend['id']}", headers=friend["headers"])).json()["friend_code"]
        friendship = ok(api.client.post("/api/users/me/friends", headers=alice["headers"],
                                        json={"addressee_friend_code": code}), 201).json()["id"]
        if friend is not dave:
            ok(api.client.patch(f"/api/users/me/friends/{friendship}", headers=friend["headers"], json={"status": "accepted"}))
        save_round(api, friend, shared)
    read = []
    loads = RoundRepositoryDB.get_rounds_for_users

    async def recorded(self, user_ids):
        read.append(set(user_ids))
        return await loads(self, user_ids)

    monkeypatch.setattr(RoundRepositoryDB, "get_rounds_for_users", recorded)

    def listed():
        rows = ok(api.client.get("/api/users/me/friends", headers=alice["headers"])).json()
        return {row["addressee_id"]: (row["friend_handicap_index"], row["friend_last_played"]) for row in rows}

    assert listed() == {bob["id"]: (None, "2026-10-01"), carol["id"]: (None, "2026-10-01"), dave["id"]: (None, None)}
    save_round(api, bob, shared, date="2026-10-05")
    assert listed()[bob["id"]] == (None, "2026-10-05")
    ok(api.client.patch(f"/api/users/{carol['id']}", headers=carol["headers"], json={"handicap": 7.5}))
    assert listed()[carol["id"]] == (7.5, "2026-10-01")
    listed()
    sql(api, "DELETE FROM users.users WHERE id = $1", uuid.UUID(carol["id"]))

    assert set(listed()) == {bob["id"], dave["id"]}
    assert read == [{bob["id"], carol["id"]}, {bob["id"]}, {carol["id"]}]


def test_a_longer_friends_list_takes_no_more_queries(api, monkeypatch):
    alice, bob, carol, dave = (api.user(f"{name}@example.com") for name in ("alice", "bob", "carol", "dave"))
    shared = asyncio.run(_create_master_course(api.url))
    queries = []
    execute = asyncpg.Connection._execute

    async def counted(self, query, *args, **kwargs):
        queries.append(query)
        return await execute(self, query, *args, **kwargs)

    monkeypatch.setattr(asyncpg.Connection, "_execute", counted)

    def befriend(friend):
        save_round(api, friend, shared)
        sql(api, "INSERT INTO users.friendships (requester_id, addressee_id, status) VALUES ($1, $2, 'accepted')",
            uuid.UUID(friend["id"]), uuid.UUID(alice["id"]))

    def queries_to_open():
        ok(api.client.get("/api/auth/me", headers=alice["headers"]))
        api.client.app.state.histories = None
        counts = []
        for _ in range(2):
            queries.clear()
            ok(api.client.get("/api/users/me/friends", headers=alice["headers"]))
            counts.append(len(queries))
        return counts

    befriend(bob)
    one_friend = queries_to_open()
    befriend(carol)
    befriend(dave)

    assert queries_to_open() == one_friend
    assert one_friend[1] < one_friend[0]


def test_players_taking_turns_past_the_rounds_kept_still_have_their_pages_worked_out_once(api, monkeypatch):
    players = [api.user("alice@example.com"), api.user("bob@example.com")]
    pages, rounds_played = [], {}
    for player in players:
        course = custom_course(api, player, name=f"{player['id']} Links")
        rounds_played[player["id"]] = save_round(api, player, course, date="2026-10-01")
        save_round(api, player, course, date="2026-10-02")
        ok(api.client.patch(f"/api/users/{player['id']}", headers=player["headers"], json={"scoring_goal": 80}))
        pages += [
            (player["headers"], url)
            for url in (
                f"/api/stats/dashboard/{player['id']}",
                f"/api/stats/analytics/{player['id']}?limit=20",
                f"/api/stats/analytics/{player['id']}?limit=500&course_id={course}",
                f"/api/stats/{player['id']}/goal-report",
                f"/api/stats/{player['id']}/played-courses",
                f"/api/stats/{player['id']}/benchmark?against=handicap&handicap=10",
                f"/api/stats/compare/{player['id']}/{rounds_played[player['id']]}",
                f"/api/stats/course-analytics/{player['id']}/{course}",
            )
        ]
    reads = []
    loads = RoundRepositoryDB.get_rounds_for_user

    async def counted(self, user_id, **kwargs):
        reads.append(user_id)
        return await loads(self, user_id, **kwargs)

    monkeypatch.setattr(RoundRepositoryDB, "get_rounds_for_user", counted)
    state = api.client.app.state
    state.histories = HistoryCache(state.db_manager.rounds, rounds=1)

    def read():
        return [ok(api.client.get(url, headers=headers)) for headers, url in pages]

    def sent(response):
        return response.content, {name: value for name, value in response.headers.items() if name != "x-request-id"}

    first = read()
    worked_out = len(reads)
    again = read()

    assert (worked_out, len(reads)) == (2, 2)
    assert [sent(r) for r in again] == [sent(r) for r in first]
    alice, bob = players
    assert [(alice["id"] in r.text.lower(), bob["id"] in r.text.lower()) for r in (first[0], first[len(first) // 2])] == [(True, False), (False, True)]
    ok(api.client.put(f"/api/rounds/{rounds_played[alice['id']]}", headers=alice["headers"],
                      json={"hole_scores": [{"hole_number": 1, "strokes": 9}]}))
    assert api.client.get(pages[0][1], headers=alice["headers"]).content != first[0].content


def test_a_page_that_does_not_fit_its_documented_shape_is_an_error_and_is_not_kept(api, monkeypatch):
    alice = api.user("alice@example.com")
    courses = AsyncMock(side_effect=[[{"id": None}], []])
    monkeypatch.setattr(RoundRepositoryDB, "get_played_courses_for_user", courses)
    monkeypatch.setattr(api.client._transport, "raise_server_exceptions", False)
    replies = [api.client.get(f"/api/stats/{alice['id']}/played-courses", headers=alice["headers"]) for _ in range(3)]

    assert [(r.status_code, r.json()) for r in replies] == [(500, {"detail": UNEXPECTED_ERROR}), (200, []), (200, [])]
    assert courses.await_count == 2

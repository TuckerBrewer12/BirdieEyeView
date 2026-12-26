import asyncio
import uuid

import asyncpg
import pytest

from api import stats_answers
from api.dependencies import app_histories
from database.repositories.round_repo import RoundRepositoryDB
from models import Course, Hole, Tee, TeeRating
from models.hole_layout import BACK_NINE, FRONT_NINE, FULL_ROUND
from tests.integration.test_api_e2e import (
    NINE_PARS, PARS, PASSWORD, _card, _create_master_course, _create_master_courses, api, custom_course, rated_links, save_round,
)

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

    assert (before["dashboard"]["total_rounds"], after_save["dashboard"]["total_rounds"], after_save["dashboard"]["best_round"],
            after_edit["dashboard"]["best_round"], after_save["analytics"]["kpis"]["total_rounds"]) == (1, 2, 74, 72, 2)
    assert all(after_edit[name] != after_save[name] for name in ("dashboard", "analytics", "course"))
    assert after_delete == before

    ok(api.client.patch(f"/api/users/{alice['id']}", headers=h, json={"scoring_goal": 85}))
    goal = ok(api.client.get(f"/api/stats/{alice['id']}/goal-report", headers=h)).json()
    ok(api.client.patch(f"/api/users/{alice['id']}", headers=h, json={"scoring_goal": 75}))
    assert ok(api.client.get(f"/api/stats/{alice['id']}/goal-report", headers=h)).json()["scoring_goal"] == 75
    assert goal["scoring_goal"] == 85


def save_front_nine(api, golfer, course_id: str, offsets: list, date: str) -> str:
    return ok(api.client.post("/api/scan/save", headers=golfer["headers"], json={
        "course_id": course_id, "tee_box": "Blue", "nine": "front", "date": date,
        "hole_scores": _card(NINE_PARS, offsets, [2]),
    })).json()["id"]


def test_a_nines_handicap_and_records_are_sent_anew_after_each_change_to_it_or_its_tee(api):
    alice = api.user("alice@example.com")
    h = alice["headers"]
    ok(api.client.patch(f"/api/users/{alice['id']}", headers=h, json={"handicap": 14.0}))
    [course] = asyncio.run(_create_master_courses(api.url, [Course(
        name="Split Links", total_holes=18,
        holes=[Hole(number=n, par=par, handicap=n) for n, par in PARS.items()],
        tees=[Tee(color="Blue", hole_yardages={n: 355 for n in FRONT_NINE} | {n: 400 for n in BACK_NINE},
                  ratings=[TeeRating(hole_numbers=FULL_ROUND, course_rating=72.0, slope_rating=113)])],
    )]))
    course_id = uuid.UUID(course)
    pages = [f"/api/stats/dashboard/{alice['id']}", f"/api/stats/analytics/{alice['id']}"]
    tags = {}

    def read():
        replies = [ok(api.client.get(url, headers={**h, "If-None-Match": tags.get(url, "")})) for url in pages]
        tags.update({url: reply.headers["etag"] for url, reply in zip(pages, replies)})
        unchanged = [api.client.get(url, headers={**h, "If-None-Match": tags[url]}).status_code for url in pages]
        assert unchanged == [304, 304]
        dashboard, analytics = (reply.json() for reply in replies)
        details = [(row["nine_details"]["score"], round(row["nine_details"]["course_rating"], 2))
                   for row in dashboard["whs"]["rows"]]
        return details, analytics["notable_achievements"]["nine_holes"]["records"]["lifetime"]["lowest_nine"]

    read()
    round_id = save_front_nine(api, alice, course, [1] * 4 + [0] * 5, "2026-10-05")
    saved = read()
    ok(api.client.put(f"/api/rounds/{round_id}", headers=h, json={"hole_scores": [{"hole_number": 1, "strokes": NINE_PARS[1]}]}))
    edited = read()
    sql(api, "UPDATE courses.tee_yardages SET yardage = 400 WHERE hole_number <= 9 "
             "AND tee_id IN (SELECT id FROM courses.tees WHERE course_id = $1)", course_id)
    longer = read()
    sql(api, "INSERT INTO courses.tee_ratings (tee_id, hole_numbers, course_rating, slope_rating) "
             "SELECT id, ARRAY(SELECT generate_series(1, 9)), 35.5, 113 FROM courses.tees WHERE course_id = $1", course_id)
    rated = read()
    sql(api, "UPDATE users.rounds SET intended_holes = ARRAY(SELECT generate_series(1, 18)) WHERE id = $1", uuid.UUID(round_id))
    unfinished_eighteen = read()
    ok(api.client.delete(f"/api/rounds/{round_id}", headers=h), 204)

    assert (saved, edited, longer, rated, unfinished_eighteen, read()) == (
        ([(40, 35.08)], 40), ([(39, 35.08)], 39), ([(39, 36.0)], 39), ([(39, 35.5)], 39), ([], 39), ([], None),
    )


def test_a_nine_that_moves_the_index_moves_the_course_handicaps_shown_for_each_nine(api):
    alice = api.user("alice@example.com")
    course = rated_links(api)
    for day, over in enumerate(range(12, 18), start=1):
        save_round(api, alice, course, over=over, date=f"2026-09-{day:02d}")

    def handicaps():
        [tee] = ok(api.client.get(f"/api/courses/{course}", headers=alice["headers"])).json()["tees"]
        return tee["course_handicap"], tee["front_nine_course_handicap"], tee["back_nine_course_handicap"]

    before = handicaps()
    save_front_nine(api, alice, course, [0], "2026-10-07")

    assert (before, handicaps()) == ((12, 6, 7), (10, 5, 6))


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

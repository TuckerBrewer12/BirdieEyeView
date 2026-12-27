import asyncio
import copy
import dataclasses
import io
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from urllib.parse import parse_qs, urlparse

import asyncpg
import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
import jwt
from PIL import Image

import api.main as api_main
import sentry_sdk
from api import monitoring
from sentry_sdk.transport import Transport
from api import auth_utils
from services import auth_tokens
from api import scan_uploads
from api import stats_answers
from api.routers import auth, courses, scan, scan_reports
from services.golfcourse_api_service import CourseProviderNotFound, CourseProviderUnavailable, GolfCourseAPIService
from services import gemini_table_merger, scan_ocr
from services.scorecard_sections import NEXT_PHOTO
from services.scorecard_table import split_pipe_row
from database import DatabaseManager
from database.exceptions import DatabaseFaultError, DuplicateError, IntegrityError, NotFoundError
from database.repositories import user_repo
from database.repositories.round_repo import RoundRepositoryDB
from database.repositories.user_repo import UserRepositoryDB
from models import Course, Hole, HoleScore, Round, Tee
from models.hole_layout import BACK_NINE, FRONT_NINE, FULL_ROUND
from models.tee import TeeRating
from tests.integration.conftest import SCHEMA_PATH, _get_test_database_url
from api.error_responses import ROUND_SAVE_FAILED, SCAN_FAILED, UNEXPECTED_ERROR
from database.repositories.course_repo import CourseRepositoryDB
from api.messages import (
    ACCOUNT_CREATED, COURSE_DATA_INVALID, FRIEND_CODE_NOT_FOUND, HOME_COURSE_NOT_FOUND,
    Q_MUST_BE_PLAIN_TEXT_OF_AT_MOST_120_CHARACTERS, VERIFICATION_SENT_IF_ACCOUNT_EXISTS, INVALID_CREDENTIALS, RESET_LINK_SENT_IF_ACCOUNT_EXISTS,
    SOURCE_COURSE_NOT_FOUND, USER_TEE_EXISTS,
    CHANGES_INVALID, CROSS_SITE_REQUEST_REFUSED, EMAIL_NOT_VERIFIED, FORBIDDEN, INVALID_OR_EXPIRED_TOKEN,
    ITEM_CONFLICT, ITEM_NOT_FOUND, NOT_AUTHENTICATED, VALUES_INVALID,
    FRIEND_REQUEST_ALREADY_SENT, FRIEND_REQUEST_AWAITING_YOU, FRIEND_REQUEST_BLOCKED_FOR_THIS_PAIR,
    FRIEND_UNBLOCK_FIRST, USER_TEE_OUTSIDE_COURSE,
    COURSE_NAME_TAKEN, COURSE_PAR_FROM_HOLES, COURSE_PROVIDER_ID_TAKEN, HOLE_NOT_READ, HOLES_NOT_READ,
    OCR_TEXT_TOO_LONG, DIFFERENT_NAME_ON_SCORES, PLAYER_NAME_NOT_FOUND, PLAYER_NAME_NOT_READ, REPORT_METADATA_INVALID, SCAN_REVIEW_NOTES, SCAN_REVIEW_REASONS,
    SEVERAL_PLAYERS_ENTER_NAME, SEVERAL_PLAYERS_NO_NAME, UNEVEN_NINES, UNREADABLE_SCORE_ROWS,
)
from scripts.quick_scan_eval import SUITE_MANIFEST_PATHS, grade_case, load_cases
from tests.scan_report_fixtures import pdf_card
from tests.test_mistral_scorecard_parser import EAGLE_VINES_WITH_INITIALS, INCOMPLETE_FULL_ROW

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery"
APP_ORIGIN = {"Origin": "http://localhost:5173"}
PARS = {n: 4 for n in range(1, 19)} | {3: 3, 7: 3, 12: 3, 16: 3, 5: 5, 9: 5, 13: 5, 18: 5}


async def _reset_schema(url: str) -> None:
    conn = await asyncpg.connect(url)
    try:
        await conn.execute("DROP SCHEMA IF EXISTS courses CASCADE; DROP SCHEMA IF EXISTS users CASCADE;")
        await conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
    finally:
        await conn.close()


async def _create_master_course(url: str) -> str:
    pool = await asyncpg.create_pool(url, min_size=1, max_size=1)
    try:
        course = Course(
            name="Master Links",
            total_holes=18,
            holes=[Hole(number=n, par=p, handicap=n) for n, p in PARS.items()],
            tees=[Tee(color="Blue", hole_yardages={n: 400 for n in PARS})],
        )
        return str((await DatabaseManager(pool).courses.create_course(course, user_id=None)).id)
    finally:
        await pool.close()



async def _create_master_courses(url: str, courses: list[Course], owner: str | None = None) -> list[str]:
    pool = await asyncpg.create_pool(url, min_size=1, max_size=1)
    try:
        db = DatabaseManager(pool)
        return [str((await db.courses.create_course(course, user_id=owner)).id) for course in courses]
    finally:
        await pool.close()


class Api:
    def __init__(self, client: TestClient, url: str):
        self.client = client
        self.url = url
        self.emails: list[tuple[str, str, str]] = []

    def token_from(self, kind: str, to: str) -> str:
        link = next(link for k, email, link in reversed(self.emails) if k == kind and email == to)
        return parse_qs(urlparse(link).query)["token"][0]

    def register(self, email: str, name: str = "Golfer") -> None:
        response = self.client.post("/api/auth/register", json={"name": name, "email": email, "password": PASSWORD})
        assert response.status_code == 201, response.text

    def verify(self, email: str) -> None:
        response = self.client.post("/api/auth/verify-email", json={"token": self.token_from("verify", email)})
        assert response.status_code == 200, response.text

    def login(self, email: str, password: str = PASSWORD):
        return self.client.post("/api/auth/login", json={"email": email, "password": password})

    def user(self, email: str) -> dict:
        self.register(email)
        self.verify(email)
        body = self.login(email).json()
        self.client.cookies.clear()
        return {"id": body["user_id"], "headers": {"Authorization": f"Bearer {body['access_token']}"}}


@pytest.fixture
def api(monkeypatch):
    url = _get_test_database_url()
    asyncio.run(_reset_schema(url))
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("SECRET_KEY", "e2e-only-secret-key-not-used-anywhere-else-0123")
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    monkeypatch.setattr(stats_answers, "WARM_PAUSE_SECONDS", 0)
    for limit in ("REGISTER_RATE_LIMIT_MAX_ATTEMPTS", "REGISTER_RATE_LIMIT_PER_EMAIL_ATTEMPTS",
                  "LOGIN_REQUEST_RATE_LIMIT_MAX_ATTEMPTS", "FORGOT_PASSWORD_RATE_LIMIT_MAX_ATTEMPTS"):
        monkeypatch.setenv(limit, "1000")
    for limiter in (auth.login_rate_limiter, auth.register_rate_limiter, auth.auth_request_rate_limiter):
        empty = copy.copy(limiter._buckets)
        empty.clear()
        monkeypatch.setattr(limiter, "_buckets", empty)
    with TestClient(api_main.create_app(), base_url="http://localhost") as client:
        harness = Api(client, url)
        monkeypatch.setattr(auth, "send_verification_email", AsyncMock(side_effect=lambda to, link: harness.emails.append(("verify", to, link))))
        monkeypatch.setattr(auth, "send_password_reset_email", AsyncMock(side_effect=lambda to, link: harness.emails.append(("reset", to, link))))
        yield harness


def custom_course(api: Api, owner: dict, name: str = "Home Links") -> str:
    response = api.client.post(
        "/api/courses",
        headers=owner["headers"],
        json={
            "name": name,
            "holes": [{"number": n, "par": p, "handicap": n} for n, p in PARS.items()],
            "tees": [{"color": "Blue", "course_rating": 71.2, "slope_rating": 125,
                      "hole_yardages": {str(n): 400 for n in PARS}}],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def save_round(api: Api, owner: dict, course_id: str, over: int = 10, date: str = "2026-10-01") -> str:
    scores = [{"hole_number": n, "strokes": p + (1 if n <= over else 0), "putts": 2} for n, p in PARS.items()]
    response = api.client.post(
        "/api/scan/save",
        headers=owner["headers"],
        json={"course_id": course_id, "tee_box": "Blue", "date": date, "hole_scores": scores},
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_register_verify_login_me_logout(api):
    api.register("ada@example.com", name="Ada")

    unverified = api.login("ada@example.com")
    assert (unverified.status_code, unverified.json()) == (403, {"detail": EMAIL_NOT_VERIFIED, "code": "EMAIL_NOT_VERIFIED"})
    api.verify("ada@example.com")
    login = api.login("ada@example.com")
    assert login.status_code == 200
    cookie = login.headers["set-cookie"].lower()
    assert "httponly" in cookie

    me = api.client.get("/api/auth/me")
    assert (me.status_code, me.json()["email"], me.json()["name"]) == (200, "ada@example.com", "Ada")

    assert api.client.post("/api/auth/logout", headers=APP_ORIGIN).status_code == 200
    assert api.client.get("/api/auth/me").status_code == 401



def test_long_passwords_are_refused_clearly(api):
    register = lambda email, password: api.client.post(
        "/api/auth/register", json={"name": "Golfer", "email": email, "password": password})

    assert register("ascii@example.com", "a" * 73).status_code == 422
    assert register("accents@example.com", "é" * 40).status_code == 422
    assert register("exact@example.com", "a" * 72).status_code == 201

    api.user("dee@example.com")
    api.client.post("/api/auth/forgot-password", json={"email": "dee@example.com"})
    token = api.token_from("reset", "dee@example.com")
    reset = lambda password: api.client.post(
        "/api/auth/reset-password", json={"token": token, "new_password": password})
    assert reset("a" * 73).status_code == 422
    assert reset("a brand new password").status_code == 200


def test_logout_and_reset_end_sessions(api):
    api.user("dee@example.com")
    me = lambda headers: api.client.get("/api/auth/me", headers=headers).status_code
    device = lambda: {"Authorization": f"Bearer {api.login('dee@example.com').json()['access_token']}"}
    phone, laptop = device(), device()
    api.client.cookies.clear()

    assert api.client.post("/api/auth/logout", headers=phone).status_code == 200
    assert (me(phone), me(laptop)) == (401, 200)

    api.login("dee@example.com")
    assert api.client.get("/api/auth/me").status_code == 200
    assert api.client.post("/api/auth/logout", headers=APP_ORIGIN).status_code == 200
    assert api.client.get("/api/auth/me").status_code == 401

    api.login("dee@example.com")
    cookie_session = api.client.cookies.get("golf_access_token")
    assert api.client.post("/api/auth/logout", headers=laptop).status_code == 200
    assert me({"Authorization": f"Bearer {cookie_session}"}) == 401
    laptop = device()
    api.client.cookies.clear()

    api.client.post("/api/auth/forgot-password", json={"email": "dee@example.com"})
    token = api.token_from("reset", "dee@example.com")
    assert api.client.post("/api/auth/reset-password",
                           json={"token": token, "new_password": "a brand new password"}).status_code == 200
    assert me(laptop) == 401
    assert api.login("dee@example.com").status_code == 401
    assert api.login("dee@example.com", "a brand new password").status_code == 200


def test_cookie_requests_from_other_sites_are_refused(api, scan_providers):
    alice = api.user("alice@example.com")
    course = custom_course(api, alice)
    api.login("alice@example.com")
    evil = {"Origin": "https://evil.example"}
    clone = lambda headers: api.client.post(f"/api/courses/{course}/clone", headers=headers)

    refused = clone(evil)
    assert (refused.status_code, refused.json()["detail"]) == (403, CROSS_SITE_REQUEST_REFUSED)
    assert clone({}).status_code == 403
    assert clone({"Referer": "https://evil.example/page"}).status_code == 403
    assert clone({"Referer": "http://localhost:5173/courses"}).status_code == 201
    assert clone(APP_ORIGIN).status_code == 201
    assert clone({**evil, **alice["headers"]}).status_code == 201
    assert api.client.get("/api/auth/me", headers=evil).status_code == 200

    scan = api.client.post("/api/scan/extract", headers=evil, files=upload())
    assert scan.status_code == 403
    assert scan_providers["ocr"] == []


def test_bad_credentials_and_tokens_are_rejected(api):
    api.user("bob@example.com")

    assert api.login("bob@example.com", password="wrong password!").status_code == 401
    assert api.login("nobody@example.com").status_code == 401
    assert api.client.get("/api/auth/me").status_code == 401
    assert api.client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401


def test_verification_token_works_once(api):
    api.register("cy@example.com")
    token = api.token_from("verify", "cy@example.com")

    assert api.client.post("/api/auth/verify-email", json={"token": token}).status_code == 200
    assert api.client.post("/api/auth/verify-email", json={"token": token}).status_code == 400


def test_password_reset_replaces_the_password_and_its_token_works_once(api):
    api.user("dee@example.com")

    assert api.client.post("/api/auth/forgot-password", json={"email": "dee@example.com"}).status_code == 200
    assert api.client.post("/api/auth/forgot-password", json={"email": "dee@example.com"}).status_code == 200
    assert [kind for kind, _, _ in api.emails].count("reset") == 1
    token = api.token_from("reset", "dee@example.com")
    new_password = "a brand new passphrase"
    reset = {"token": token, "new_password": new_password}

    assert api.client.post("/api/auth/reset-password", json=reset).status_code == 200
    assert api.client.post("/api/auth/reset-password", json=reset).status_code == 400
    assert api.login("dee@example.com").status_code == 401
    assert api.login("dee@example.com", password=new_password).status_code == 200


def test_forgot_password_for_an_unknown_email_looks_the_same(api):
    response = api.client.post("/api/auth/forgot-password", json={"email": "ghost@example.com"})

    assert response.status_code == 200
    assert api.emails == []


def test_rounds_belong_to_their_owner(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    round_id = save_round(api, alice, custom_course(api, alice))

    assert api.client.get(f"/api/rounds/{round_id}", headers=alice["headers"]).status_code == 200
    assert api.client.get(f"/api/rounds/{round_id}", headers=bob["headers"]).status_code == 403
    edit = {"hole_scores": [{"hole_number": 1, "strokes": 3}]}
    assert api.client.put(f"/api/rounds/{round_id}", headers=bob["headers"], json=edit).status_code == 403
    assert api.client.delete(f"/api/rounds/{round_id}", headers=bob["headers"]).status_code == 403
    assert api.client.get(f"/api/rounds/user/{alice['id']}", headers=bob["headers"]).status_code == 403
    assert api.client.get(f"/api/rounds/{round_id}", headers=alice["headers"]).status_code == 200


def test_custom_courses_belong_to_their_owner_and_master_courses_are_read_only(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    private = custom_course(api, alice)
    master = asyncio.run(_create_master_course(api.url))

    assert api.client.get(f"/api/courses/{private}", headers=bob["headers"]).status_code == 403
    assert api.client.put(f"/api/courses/{private}", headers=bob["headers"], json={"name": "Mine"}).status_code == 403
    assert api.client.get(f"/api/courses/{master}", headers=bob["headers"]).status_code == 200
    assert api.client.put(f"/api/courses/{master}", headers=alice["headers"], json={"name": "Mine"}).status_code == 403
    tee = {"name": "Blue", "course_id": private}
    assert api.client.post(f"/api/users/{bob['id']}/tees", headers=bob["headers"], json=tee).status_code == 403


def test_profiles_tees_and_stats_belong_to_their_owner(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    tee = api.client.post(f"/api/users/{alice['id']}/tees", headers=alice["headers"], json={"name": "Gold"}).json()

    assert api.client.get(f"/api/users/{alice['id']}", headers=bob["headers"]).status_code == 403
    assert api.client.patch(f"/api/users/{alice['id']}", headers=bob["headers"], json={"scoring_goal": 80}).status_code == 403
    assert api.client.get(f"/api/users/{alice['id']}/tees", headers=bob["headers"]).status_code == 403
    assert api.client.delete(f"/api/users/{alice['id']}/tees/{tee['id']}", headers=bob["headers"]).status_code == 403
    assert api.client.delete(f"/api/users/{bob['id']}/tees/{tee['id']}", headers=bob["headers"]).status_code == 404
    for path in (f"/api/stats/dashboard/{alice['id']}", f"/api/stats/analytics/{alice['id']}"):
        assert api.client.get(path, headers=bob["headers"]).status_code == 403, path


def test_friends_can_view_analytics_only_after_accepting(api):
    alice, bob, carol = api.user("alice@example.com"), api.user("bob@example.com"), api.user("carol@example.com")
    save_round(api, alice, custom_course(api, alice))
    code = api.client.get(f"/api/users/{bob['id']}", headers=bob["headers"]).json()["friend_code"]
    request = api.client.post("/api/users/me/friends", headers=alice["headers"], json={"addressee_friend_code": code})
    friendship = request.json()["id"]

    assert api.client.get(f"/api/stats/analytics/{alice['id']}", headers=bob["headers"]).status_code == 403
    assert api.client.patch(f"/api/users/me/friends/{friendship}", headers=carol["headers"],
                            json={"status": "accepted"}).status_code in (403, 404)
    assert api.client.patch(f"/api/users/me/friends/{friendship}", headers=bob["headers"],
                            json={"status": "accepted"}).status_code == 200
    analytics = api.client.get(f"/api/stats/analytics/{alice['id']}", headers=bob["headers"])
    assert analytics.status_code == 200 and analytics.json()["kpis"]["total_rounds"] == 1
    assert api.client.get(f"/api/stats/dashboard/{alice['id']}", headers=bob["headers"]).status_code == 403

    comparison = f"/api/stats/{bob['id']}/benchmark?against=friend&friend_id={alice['id']}"
    assert api.client.get(comparison, headers=bob["headers"]).status_code == 200
    assert api.client.get(comparison, headers=carol["headers"]).status_code == 403
    unaccepted = f"/api/stats/{bob['id']}/benchmark?against=friend&friend_id={carol['id']}"
    assert api.client.get(unaccepted, headers=bob["headers"]).status_code == 403


def test_your_own_profile_and_analytics_read_your_user_row_once(api, monkeypatch):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    code = api.client.get(f"/api/users/{bob['id']}", headers=bob["headers"]).json()["friend_code"]
    friendship = api.client.post("/api/users/me/friends", headers=alice["headers"],
                                 json={"addressee_friend_code": code}).json()["id"]
    assert api.client.patch(f"/api/users/me/friends/{friendship}", headers=bob["headers"],
                            json={"status": "accepted"}).status_code == 200
    rows_read = []
    read_row = user_repo.user_from_row
    monkeypatch.setattr(user_repo, "user_from_row", lambda row: rows_read.append(str(row["id"])) or read_row(row))

    def user_rows_read_by(path):
        rows_read.clear()
        assert api.client.get(path, headers=bob["headers"]).status_code == 200, path
        return list(rows_read)

    assert user_rows_read_by(f"/api/users/{bob['id']}") == [bob["id"]]
    assert user_rows_read_by(f"/api/stats/analytics/{bob['id']}") == [bob["id"]]
    assert user_rows_read_by(f"/api/stats/analytics/{alice['id']}") == [bob["id"], alice["id"]]


def test_self_only_stats_refuse_everyone_else_even_an_accepted_friend(api):
    alice, bob, carol = api.user("alice@example.com"), api.user("bob@example.com"), api.user("carol@example.com")
    course = custom_course(api, alice)
    round_id = save_round(api, alice, course)
    assert api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"],
                            json={"scoring_goal": 80}).status_code == 200
    code = api.client.get(f"/api/users/{bob['id']}", headers=bob["headers"]).json()["friend_code"]
    friendship = api.client.post("/api/users/me/friends", headers=alice["headers"],
                                 json={"addressee_friend_code": code}).json()["id"]
    assert api.client.patch(f"/api/users/me/friends/{friendship}", headers=bob["headers"],
                            json={"status": "accepted"}).status_code == 200

    self_only = [
        f"/api/stats/dashboard/{alice['id']}",
        f"/api/stats/{alice['id']}/played-courses",
        f"/api/stats/{alice['id']}/goal-report",
        f"/api/stats/{alice['id']}/benchmark?against=handicap&handicap=15",
        f"/api/stats/compare/{alice['id']}/{round_id}",
        f"/api/stats/course-analytics/{alice['id']}/{course}",
    ]
    for path in self_only:
        assert api.client.get(path, headers=alice["headers"]).status_code == 200, path
        for viewer in (bob, carol):
            assert api.client.get(path, headers=viewer["headers"]).status_code == 403, path
        assert api.client.get(path).status_code == 401, path
    assert api.client.get(f"/api/stats/analytics/{alice['id']}", headers=bob["headers"]).status_code == 200
    assert api.client.get(f"/api/stats/analytics/{alice['id']}", headers=carol["headers"]).status_code == 403
    assert api.client.get(f"/api/stats/milestones/{alice['id']}", headers=alice["headers"]).status_code == 404
    assert api.client.get(f"/api/ai-insights/{alice['id']}", headers=alice["headers"]).status_code == 404


def test_a_gap_filled_nine_hole_rating_covers_only_its_holes(api):
    alice = api.user("alice@example.com")
    assert api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"],
                            json={"handicap": 10.0}).status_code == 200
    course = api.client.post("/api/courses", headers=alice["headers"], json={
        "name": "Unrated Links",
        "holes": [{"number": n, "par": p, "handicap": n} for n, p in PARS.items()],
        "tees": [{"color": "Blue", "hole_yardages": {str(n): 400 for n in PARS}}],
    }).json()["id"]
    front = {n: p for n, p in PARS.items() if n <= 9}

    def save(scores, **extra):
        response = api.client.post("/api/scan/save", headers=alice["headers"], json={
            "course_id": course, "tee_box": "Blue", "date": "2026-10-01", "hole_scores": scores, **extra,
        })
        assert response.status_code == 200, response.text
        return api.client.get(f"/api/rounds/{response.json()['id']}", headers=alice["headers"]).json()

    save([{"hole_number": n, "strokes": p + 1} for n, p in front.items()],
         course_holes=[{"hole_number": n, "par": p} for n, p in front.items()],
         all_tees=[{"color": "Blue", "course_rating": 35.2, "slope_rating": 118,
                    "hole_yardages": {str(n): 400 for n in front}}])

    tees = api.client.get(f"/api/courses/{course}", headers=alice["headers"]).json()["tees"]
    blue = next(t for t in tees if t["color"] == "Blue")
    assert (blue["course_rating"], blue["slope_rating"], blue["course_handicap"]) == (None, None, None)
    assert blue["ratings"] == [{"hole_numbers": list(front), "course_rating": 35.2, "slope_rating": 118.0}]
    eighteen = save([{"hole_number": n, "strokes": p + 1} for n, p in PARS.items()])
    assert (eighteen["course_handicap"], eighteen["net_score"]) == (None, None)


def test_putts_split_counts_only_scored_holes(api):
    alice = api.user("alice@example.com")
    course = custom_course(api, alice)
    scores = [{"hole_number": n, "strokes": p, "putts": 2} for n, p in PARS.items() if n != 2]
    unread_strokes = {"hole_number": 2, "putts": 3}
    saved = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": course, "tee_box": "Blue", "date": "2026-10-01", "hole_scores": [unread_strokes, *scores],
    })
    assert saved.status_code == 200, saved.text

    analytics = api.client.get(f"/api/stats/analytics/{alice['id']}", headers=alice["headers"]).json()

    assert analytics["putts_per_hole"] == {"holes": 17, "one_or_fewer": 0.0, "two": 100.0, "three_or_more": 0.0}


NINE_PARS = {n: PARS[n] for n in range(1, 10)}


def nine_hole_course(api: Api, owner: dict) -> str:
    response = api.client.post("/api/courses", headers=owner["headers"], json={
        "name": "Nine Links", "holes": [{"number": n, "par": p, "handicap": n} for n, p in NINE_PARS.items()],
        "tees": [{"color": "Blue", "course_rating": 35.6, "slope_rating": 125, "hole_yardages": {str(n): 400 for n in NINE_PARS}}],
    })
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _card(pars: dict, offsets: list, putts: list) -> list:
    card = []
    for i, (n, par) in enumerate(pars.items()):
        strokes, hole_putts = par + offsets[i % len(offsets)], putts[i % len(putts)]
        card.append({"hole_number": n, "strokes": strokes, "putts": hole_putts,
                     "green_in_regulation": strokes - hole_putts <= par - 2})
    return card


def test_a_nine_moves_only_the_stats_that_count_nines_even_at_the_round_limit(api):
    alice = api.user("alice@example.com")
    eighteen = custom_course(api, alice)
    nine = nine_hole_course(api, alice)
    assert api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"scoring_goal": 85}).status_code == 200
    for day, (offsets, putts) in enumerate([([0, 1, 2], [2]), ([1, 0, 1], [2, 3]), ([0, 2, 1], [1, 2]),
                                            ([1, 1, 0], [2]), ([2, 0, 1], [2, 2, 3])], start=1):
        api.client.post("/api/scan/save", headers=alice["headers"], json={
            "course_id": eighteen, "tee_box": "Blue", "date": f"2026-10-0{day}", "hole_scores": _card(PARS, offsets, putts),
        }).raise_for_status()

    def get(path):
        return api.client.get(path, headers=alice["headers"]).json()

    def stats():
        return (get(f"/api/stats/analytics/{alice['id']}?limit=5"), get(f"/api/stats/{alice['id']}/goal-report?limit=5"),
                get(f"/api/stats/dashboard/{alice['id']}"))

    before, goal_before, dashboard_before = stats()
    saved_nine = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": nine, "tee_box": "Blue", "date": "2026-10-09", "hole_scores": _card(NINE_PARS, [-1, 3, 0], [1, 3]),
    })
    saved_nine.raise_for_status()
    after, goal_after, dashboard_after = stats()

    for field in ("score_trend", "putts_trend", "three_putts_trend", "scoring_by_handicap", "peak_game"):
        assert after[field] == before[field], field
    assert [row["round_id"] for row in after["net_score_trend"]] == [row["round_id"] for row in before["net_score_trend"]]
    for kpi in ("scoring_average", "average_putts", "three_putt_rate", "three_putts_per_round", "best_round"):
        assert after["kpis"][kpi] == before["kpis"][kpi], kpi
    def by_metric(reply):
        return {row["metric"]: row for row in reply["headline"]}

    for metric in ("scoring_average", "average_putts", "three_putt_rate"):
        assert by_metric(after)[metric] == by_metric(before)[metric], metric
    assert {k: v for k, v in goal_after.items() if k != "nine_hole"} == {k: v for k, v in goal_before.items() if k != "nine_hole"}
    for field in ("scoring_average", "scoring_average_l5", "score_trend", "best_round", "average_putts"):
        assert dashboard_after[field] == dashboard_before[field], field

    nine_id = saved_nine.json()["id"]
    assert nine_id in [row["round_id"] for row in after["gir_trend"]]
    assert after["putts_per_hole"]["holes"] == 4 * 18 + 9
    assert after["scoring_by_par"] != before["scoring_by_par"]
    assert after["score_mix"] != before["score_mix"]
    assert by_metric(after)["gir_percentage"]["trend"] != by_metric(before)["gir_percentage"]["trend"]


def test_an_eighteens_best_nine_sets_the_nine_hole_records_while_the_round_counts_once_as_an_eighteen(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    out_33_in_41 = {1: -1, 2: -1, 4: -1, 10: 1, 11: 1, 12: 1, 13: 1, 14: 1}
    out_37_in_37 = {1: 1, 10: 1}

    def save_74(golfer, offsets):
        response = api.client.post("/api/scan/save", headers=golfer["headers"], json={
            "course_id": custom_course(api, golfer), "tee_box": "Blue", "date": "2026-10-01",
            "hole_scores": [{"hole_number": n, "strokes": par + offsets.get(n, 0), "putts": 2,
                             "green_in_regulation": n % 2 == 1} for n, par in PARS.items()],
        })
        assert response.status_code == 200, response.text
        return response.json()["id"]

    def analytics(golfer):
        return api.client.get(f"/api/stats/analytics/{golfer['id']}", headers=golfer["headers"]).json()

    split_id = save_74(alice, out_33_in_41)
    save_74(bob, out_37_in_37)
    split, even = analytics(alice), analytics(bob)

    nines = split["notable_achievements"]["nine_holes"]
    assert nines["records"]["lifetime"]["lowest_nine"] == 33
    assert nines["records_events"]["lifetime"]["lowest_nine"]["round_id"] == split_id
    under_par = nines["milestones"]["lifetime"]["first_nine_under_par"]
    assert (under_par["score"], under_par["round_id"], under_par["in_window"]) == (33, split_id, True)
    assert "first_nine_under_par" in nines["milestones"]["one_year"]["new_personal_records_achieved"]
    even_nines = even["notable_achievements"]["nine_holes"]
    assert even_nines["records"]["lifetime"]["lowest_nine"] == 37
    assert even_nines["milestones"]["lifetime"]["first_nine_under_par"] is None

    assert (split["kpis"]["total_rounds"], split["kpis"]["scoring_average"], split["kpis"]["best_round"]) == (1, 74.0, 74)
    for kpi in ("total_rounds", "scoring_average", "best_round", "average_putts", "gir_percentage", "putts_per_gir"):
        assert split["kpis"][kpi] == even["kpis"][kpi], kpi
    for trend, field in (("score_trend", "total_score"), ("putts_trend", "total_putts"), ("gir_trend", "total_gir")):
        assert [row[field] for row in split[trend]] == [row[field] for row in even[trend]], trend
    records = split["notable_achievements"]["scoring_records"]["lifetime"]
    assert records["lowest_round"] == 74
    assert split["notable_achievements"]["round_milestones"]["lifetime"]["first_round_under_par"] is None
    assert split["notable_achievements"]["career_totals"]["lifetime"]["total_rounds_played"] == 1


def test_a_saved_nine_with_only_round_totals_sets_the_nine_hole_putting_and_green_records(api):
    alice = api.user("alice@example.com")
    now = datetime.now(timezone.utc)

    async def persist(holes, putts, gir, played):
        pool = await asyncpg.create_pool(api.url, min_size=1, max_size=1)
        try:
            return (await DatabaseManager(pool).rounds.create_round(Round(
                date=played, intended_holes=holes, course_name_played="Totals Links", total_putts=putts, total_gir=gir,
                hole_scores=[HoleScore(hole_number=n, strokes=PARS[n] + 1, par_played=PARS[n]) for n in holes],
            ), alice["id"])).id
        finally:
            await pool.close()

    front = asyncio.run(persist(FRONT_NINE, 15, 7, now - timedelta(days=500)))
    back = asyncio.run(persist(BACK_NINE, 13, 5, now - timedelta(days=10)))
    nines = api.client.get(f"/api/stats/analytics/{alice['id']}",
                           headers=alice["headers"]).json()["notable_achievements"]["nine_holes"]

    life, year = nines["records"]["lifetime"], nines["records"]["one_year"]
    assert (life["fewest_putts_in_nine"], life["most_gir_in_nine"]) == (13, 7)
    assert (year["fewest_putts_in_nine"], year["most_gir_in_nine"]) == (13, 5)
    assert nines["records_events"]["lifetime"]["most_gir_in_nine"]["round_id"] == str(front)
    putt_breaks = {row["threshold"]: row["achievement"] for row in nines["milestones"]["lifetime"]["putt_breaks"]}
    assert (putt_breaks[16]["round_id"], putt_breaks[16]["in_window"]) == (str(front), False)
    assert (putt_breaks[14]["round_id"], putt_breaks[14]["in_window"]) == (str(back), True)
    gir_breaks = {row["threshold"]: row["achievement"] for row in nines["milestones"]["lifetime"]["gir_breaks"]}
    assert (gir_breaks[7]["round_id"], gir_breaks[9]) == (str(front), None)


def test_a_nine_updates_the_handicap_and_net_scores_but_keeps_eighteen_hole_gross_figures(api, monkeypatch):
    from analytics import dashboard as dashboard_metrics
    monkeypatch.setattr(dashboard_metrics, "today", lambda: datetime(2026, 10, 7, tzinfo=timezone.utc).date())
    alice = api.user("alice@example.com")
    [course_id] = asyncio.run(_create_master_courses(api.url, [Course(
        name="Rated Links", total_holes=18,
        holes=[Hole(number=n, par=p, handicap=n) for n, p in PARS.items()],
        tees=[Tee(color="Blue", ratings=[
            TeeRating(hole_numbers=FULL_ROUND, course_rating=72.0, slope_rating=113),
            TeeRating(hole_numbers=FRONT_NINE, course_rating=36.0, slope_rating=113),
        ])],
    )]))
    for day, over in enumerate(range(12, 18), start=1):
        save_round(api, alice, course_id, over=over, date=f"2026-09-{day:02d}")
    get = lambda path: api.client.get(path, headers=alice["headers"]).json()
    analytics_url = f"/api/stats/analytics/{alice['id']}?limit=5"
    before = get(analytics_url)
    assert before["kpis"]["handicap_index"] == 11.5

    saved = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": course_id, "tee_box": "Blue", "nine": "front", "date": "2026-10-07",
        "hole_scores": _card(NINE_PARS, [0], [2]),
    })
    assert saved.status_code == 200, saved.text
    after = get(analytics_url)
    assert after["kpis"]["handicap_index"] == 9.7
    for field in ("score_trend", "putts_trend", "three_putts_trend", "scoring_by_handicap", "peak_game"):
        assert after[field] == before[field], field
    assert [row["net_score"] for row in after["net_score_trend"]] == [row["net_score"] + 2 for row in before["net_score_trend"]]
    latest = after["handicap_trend"][-1]
    assert (latest["round_id"], latest["differential"], latest["handicap_index"], latest["differential_status"]) == (saved.json()["id"], 7.3, 9.7, "counting")
    dashboard = get(f"/api/stats/dashboard/{alice['id']}")
    assert dashboard["handicap_index"] == dashboard["handicap_trend"][-1]["handicap_index"] == 9.7
    assert dashboard["handicap_change"]["this_month"] == -1.8
    assert dashboard["whs"]["window_size"] == 7
    nine, *eighteens = dashboard["whs"]["rows"]
    assert all(row["nine_details"] is None and row["score"] is not None for row in eighteens)
    assert (nine["differential"], nine["score"], nine["course_rating"], nine["slope_rating"]) == (7.3, None, None, None)
    assert nine["nine_details"] == {"score": 36, "par": 36, "course_rating": 36.0, "slope_rating": 113,
                                    "nine_differential": 0, "estimate_index": 11.5, "expected": 7.25}
    assert (dashboard["whs"]["count_used"], dashboard["whs"]["diff_avg"]) == (2, 9.65)
    api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": course_id, "date": "2026-10-08", "hole_scores": [{"hole_number": 1, "strokes": 4}],
    }).raise_for_status()
    with_partial = get(f"/api/stats/dashboard/{alice['id']}")
    assert with_partial["handicap_trend"] == dashboard["handicap_trend"]
    assert with_partial["score_trend"] == dashboard["score_trend"]


def test_usga_six_early_nines_wait_for_54_holes_then_each_uses_the_initial_index_unpaired(api):
    alice = api.user("alice@example.com")
    [course_id] = asyncio.run(_create_master_courses(api.url, [Course(
        name="Rated Nine", total_holes=9,
        holes=[Hole(number=n, par=p, handicap=n) for n, p in NINE_PARS.items()],
        tees=[Tee(color="Blue", course_rating=36.0, slope_rating=113)],
    )]))
    url = f"/api/stats/dashboard/{alice['id']}"
    ids = []
    for day in range(1, 8):
        saved = api.client.post("/api/scan/save", headers=alice["headers"], json={
            "course_id": course_id, "tee_box": "Blue", "date": f"2026-10-{day:02d}",
            "hole_scores": _card(NINE_PARS, [1, 1, 0] if day < 7 else [0], [2]),
        })
        assert saved.status_code == 200, saved.text
        ids.append(saved.json()["id"])
        if day == 5:
            waiting = api.client.get(url, headers=alice["headers"]).json()
            assert waiting["handicap_index"] is None
            assert [row["differential"] for row in waiting["handicap_trend"]] == [None] * 5
            assert waiting["whs"]["rows"] == []
    dashboard = api.client.get(url, headers=alice["headers"]).json()

    assert dashboard["handicap_index"] == 11.0
    assert dashboard["score_trend"] == []
    assert [row["round_id"] for row in dashboard["handicap_trend"]] == ids
    assert [row["differential"] for row in dashboard["handicap_trend"]] == [14.0] * 6 + [8.0]
    assert [row["handicap_index"] for row in dashboard["handicap_trend"]] == [None] * 5 + [13.0, 11.0]
    assert (dashboard["whs"]["window_size"], dashboard["whs"]["count_used"], dashboard["whs"]["diff_avg"]) == (7, 2, 11.0)
    assert dashboard["whs"]["has_rated_rounds"] is True
    latest, *early = dashboard["whs"]["rows"]
    assert [row["used"] for row in dashboard["whs"]["rows"]] == [True, True] + [False] * 5
    assert latest["nine_details"] == {"score": 36, "par": 36, "course_rating": 36.0, "slope_rating": 113,
                                      "nine_differential": 0, "estimate_index": 13.0, "expected": 8.0}
    for row in early:
        assert (row["score"], row["course_rating"], row["differential"]) == (None, None, 14.0)
        assert (row["nine_details"]["score"], row["nine_details"]["nine_differential"]) == (42, 6)
        assert (row["nine_details"]["estimate_index"], row["nine_details"]["expected"]) == (13.0, 8.0)


def test_a_nine_held_before_the_index_keeps_its_date_and_leaves_the_twenty_score_window_first(api):
    alice = api.user("alice@example.com")
    [nine_id, links_id] = asyncio.run(_create_master_courses(api.url, [
        Course(name="Rated Nine", total_holes=9,
               holes=[Hole(number=n, par=p, handicap=n) for n, p in NINE_PARS.items()],
               tees=[Tee(color="Blue", course_rating=36.0, slope_rating=113)]),
        Course(name="Rated Links", total_holes=18,
               holes=[Hole(number=n, par=p, handicap=n) for n, p in PARS.items()],
               tees=[Tee(color="Blue", course_rating=72.0, slope_rating=113)]),
    ]))
    api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": nine_id, "tee_box": "Blue", "date": "2026-01-01", "hole_scores": _card(NINE_PARS, [0], [2]),
    }).raise_for_status()
    for day, over in enumerate([10, 12, 14] + [18] * 17, start=2):
        save_round(api, alice, links_id, over=over, date=f"2026-01-{day:02d}")
    dashboard = api.client.get(f"/api/stats/dashboard/{alice['id']}", headers=alice["headers"]).json()
    analytics = api.client.get(f"/api/stats/analytics/{alice['id']}", headers=alice["headers"]).json()

    assert dashboard["handicap_index"] == analytics["kpis"]["handicap_index"] == 15.8
    assert [row["handicap_index"] for row in analytics["handicap_trend"][:5]] == [None, None, None, 1.0, 2.0]
    nine, first_eighteen = analytics["handicap_trend"][:2]
    assert (nine["differential"], nine["used_in_hi"], nine["differential_status"]) == (2.0, False, "out")
    assert (first_eighteen["differential"], first_eighteen["differential_status"]) == (10.0, "counting")
    assert (dashboard["whs"]["window_size"], dashboard["whs"]["count_used"], dashboard["whs"]["diff_avg"]) == (20, 8, 15.75)
    assert all(row["nine_details"] is None for row in dashboard["whs"]["rows"])
    assert dashboard["whs"]["rows"][-1]["differential"] == 10.0


def test_twenty_nines_this_month_do_not_remove_the_previous_months_handicap_baseline(api, monkeypatch):
    from analytics import dashboard as dashboard_metrics
    monkeypatch.setattr(dashboard_metrics, "today", lambda: datetime(2026, 10, 25, tzinfo=timezone.utc).date())
    alice = api.user("alice@example.com")
    [course_id] = asyncio.run(_create_master_courses(api.url, [Course(
        name="Rated Links", total_holes=18,
        holes=[Hole(number=n, par=p, handicap=n) for n, p in PARS.items()],
        tees=[Tee(color="Blue", ratings=[
            TeeRating(hole_numbers=FULL_ROUND, course_rating=72.0, slope_rating=113),
            TeeRating(hole_numbers=FRONT_NINE, course_rating=36.0, slope_rating=113),
        ])],
    )]))
    for day, over in enumerate((10, 12, 14), start=1):
        save_round(api, alice, course_id, over=over, date=f"2026-09-{day:02d}")
    url = f"/api/stats/dashboard/{alice['id']}"
    before = api.client.get(url, headers=alice["headers"]).json()
    assert before["handicap_index"] == 8.0
    for day in range(1, 21):
        api.client.post("/api/scan/save", headers=alice["headers"], json={
            "course_id": course_id, "tee_box": "Blue", "nine": "front", "date": f"2026-10-{day:02d}",
            "hole_scores": _card(NINE_PARS, [0], [2]),
        }).raise_for_status()
    after = api.client.get(url, headers=alice["headers"]).json()

    assert after["handicap_index"] == 3.0
    assert after["handicap_change"] == {"this_month": -5.0, "this_month_verdict": "good"}
    assert len(after["handicap_trend"]) == 20
    assert after["score_trend"] == before["score_trend"]


def test_where_to_find_strokes_ignores_nines_on_a_nine_hole_home_course(api):
    alice = api.user("alice@example.com")
    home = nine_hole_course(api, alice)
    api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"],
                     json={"scoring_goal": 80, "home_course_id": home}).raise_for_status()
    save_round(api, alice, custom_course(api, alice), over=18, date="2026-10-01")
    for day in range(2, 8):
        api.client.post("/api/scan/save", headers=alice["headers"], json={
            "course_id": home, "tee_box": "Blue", "date": f"2026-10-0{day}", "hole_scores": _card(NINE_PARS, [0, 0, 3], [2]),
        }).raise_for_status()

    report = api.client.get(f"/api/stats/{alice['id']}/goal-report", headers=alice["headers"]).json()

    assert report["gap"] is not None
    assert "home_course_demon" not in [saver["type"] for saver in report["savers"]]


async def _make_front_nine(url, round_id):
    conn = await asyncpg.connect(url)
    try:
        await conn.execute("UPDATE users.rounds SET intended_holes = '{1,2,3,4,5,6,7,8,9}' WHERE id = $1", uuid.UUID(round_id))
    finally:
        await conn.close()


def test_course_score_trends_plot_only_18_hole_rounds(api):
    alice = api.user("alice@example.com")
    nine_course, eighteen_course = nine_hole_course(api, alice), custom_course(api, alice)
    for day in (1, 2):
        api.client.post("/api/scan/save", headers=alice["headers"], json={
            "course_id": nine_course, "tee_box": "Blue", "date": f"2026-10-0{day}", "hole_scores": _card(NINE_PARS, [0], [2]),
        }).raise_for_status()
    full = [save_round(api, alice, eighteen_course, over=over, date=f"2026-10-0{day}") for day, over in ((3, 6), (4, 2))]
    front = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": eighteen_course, "tee_box": "Blue", "date": "2026-10-05", "hole_scores": _card(NINE_PARS, [0], [2]),
    }).json()["id"]
    asyncio.run(_make_front_nine(api.url, front))

    def course(course_id):
        return api.client.get(f"/api/stats/course-analytics/{alice['id']}/{course_id}", headers=alice["headers"]).json()

    nines_only = course(nine_course)
    assert nines_only["score_trend"] == []
    assert nines_only["rounds_played"] == len(nines_only["rounds"]) == 2
    assert len(nines_only["holes"]) == 9 and nines_only["hole_to_par_front_nine"] is not None
    mixed = course(eighteen_course)
    assert [row["round_id"] for row in mixed["score_trend"]] == full
    assert all(row["total_score"] is not None for row in mixed["score_trend"])
    assert mixed["rounds_played"] == 3


def test_round_summaries_carry_their_format_and_rank_nines_among_nines(api):
    alice = api.user("alice@example.com")
    nine_course, eighteen_course = nine_hole_course(api, alice), custom_course(api, alice)
    eighteens = [save_round(api, alice, eighteen_course, over=over, date=f"2026-10-0{day}") for day, over in ((1, 9), (2, 3))]
    nines = [api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": nine_course, "tee_box": "Blue", "date": f"2026-10-0{day}", "hole_scores": _card(NINE_PARS, offsets, [2]),
    }).json()["id"] for day, offsets in ((3, [0]), (4, [1]))]
    front = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": eighteen_course, "tee_box": "Blue", "date": "2026-10-05", "hole_scores": _card(NINE_PARS, [-1], [2]),
    }).json()["id"]
    asyncio.run(_make_front_nine(api.url, front))
    incomplete = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": eighteen_course, "tee_box": "Blue", "date": "2026-10-06", "hole_scores": _card(NINE_PARS, [0], [2]),
    }).json()["id"]

    listed = api.client.get(f"/api/rounds/user/{alice['id']}", headers=alice["headers"]).json()
    by_id = {row["id"]: (row["holes"], row["best_rank"], row["worst_rank"]) for row in listed}
    assert by_id == {
        eighteens[0]: (18, 2, 1), eighteens[1]: (18, 1, 2),
        nines[0]: (9, 2, 2), nines[1]: (9, 3, 1), front: (9, 1, 3),
        incomplete: (18, None, None),
    }
    dashboard = api.client.get(f"/api/stats/dashboard/{alice['id']}", headers=alice["headers"]).json()
    assert dashboard["best_round_id"] == eighteens[1]
    assert [row["holes"] for row in dashboard["recent_rounds"]] == [18, 9, 9, 9]


def _partial_card(pars: dict, holes: int) -> list:
    return [
        {"hole_number": n, "strokes": par + 1, "putts": 2} if i < holes else {"hole_number": n, "strokes": None, "putts": None}
        for i, (n, par) in enumerate(pars.items())
    ]


def _standing(api, owner) -> dict:
    dashboard = api.client.get(f"/api/stats/dashboard/{owner['id']}", headers=owner["headers"]).json()
    analytics = api.client.get(f"/api/stats/analytics/{owner['id']}", headers=owner["headers"]).json()
    achievements = analytics["notable_achievements"]
    kpis = ("scoring_average", "scoring_average_nine", "best_round", "best_round_nine")
    return {
        "dashboard": {key: dashboard[key] for key in ("scoring_average", "best_round", "handicap_index", "score_trend")},
        "kpis": {key: analytics["kpis"][key] for key in kpis},
        "records": [achievements["scoring_records"], achievements["nine_holes"]["records"]],
    }


def test_unfinished_rounds_say_how_many_holes_were_played_and_stay_out_of_the_figures(api):
    alice = api.user("alice@example.com")
    nine_course, eighteen_course = nine_hole_course(api, alice), custom_course(api, alice)
    full = [save_round(api, alice, eighteen_course, over=over, date=f"2026-10-0{day}") for day, over in ((1, 10), (2, 12), (3, 14))]

    def save(course, date, holes, pars):
        response = api.client.post("/api/scan/save", headers=alice["headers"], json={
            "course_id": course, "tee_box": "Blue", "date": date, "hole_scores": _partial_card(pars, holes),
        })
        assert response.status_code == 200, response.text
        return response.json()["id"]

    finished_nine = save(nine_course, "2026-10-07", 9, NINE_PARS)
    before = _standing(api, alice)
    assert before["dashboard"]["handicap_index"] is not None
    fourteen = save(eighteen_course, "2026-10-04", 14, PARS)
    nine_of_eighteen = save(eighteen_course, "2026-10-05", 9, PARS)
    four_of_nine = save(nine_course, "2026-10-06", 4, NINE_PARS)

    def listed():
        rows = api.client.get(f"/api/rounds/user/{alice['id']}", headers=alice["headers"]).json()
        return {row["id"]: (row["holes_played"], row["holes"]) for row in rows}

    assert listed() == {
        full[0]: (18, 18), full[1]: (18, 18), full[2]: (18, 18),
        fourteen: (14, 18), nine_of_eighteen: (9, 18), four_of_nine: (4, 9), finished_nine: (9, 9),
    }
    dashboard = api.client.get(f"/api/stats/dashboard/{alice['id']}", headers=alice["headers"]).json()
    assert {row["id"]: row["holes_played"] for row in dashboard["recent_rounds"]}[fourteen] == 14
    course = api.client.get(f"/api/stats/course-analytics/{alice['id']}/{nine_course}", headers=alice["headers"]).json()
    assert {row["id"]: row["holes_played"] for row in course["rounds"]} == {four_of_nine: 4, finished_nine: 9}
    assert _standing(api, alice) == before

    rest = [{"hole_number": n, "strokes": PARS[n] + 1, "putts": 2} for n in range(15, 19)]
    filled = api.client.put(f"/api/rounds/{fourteen}", headers=alice["headers"], json={"hole_scores": rest})
    assert filled.status_code == 200, filled.text
    assert listed()[fourteen] == (18, 18)
    after = _standing(api, alice)
    assert after["dashboard"]["score_trend"] != before["dashboard"]["score_trend"]
    assert after["dashboard"]["scoring_average"] != before["dashboard"]["scoring_average"]
    assert after["dashboard"]["handicap_index"] != before["dashboard"]["handicap_index"]


def test_saved_round_is_listed_edited_and_deleted(api):
    alice = api.user("alice@example.com")
    round_id = save_round(api, alice, custom_course(api, alice), over=10)

    listed = api.client.get(f"/api/rounds/user/{alice['id']}", headers=alice["headers"]).json()
    assert [(r["id"], r["total_score"], r["to_par"]) for r in listed] == [(round_id, 82, 10)]

    edit = {"hole_scores": [{"hole_number": 1, "strokes": 3, "putts": 1}]}
    edited = api.client.put(f"/api/rounds/{round_id}", headers=alice["headers"], json=edit)
    assert edited.status_code == 200
    detail = api.client.get(f"/api/rounds/{round_id}", headers=alice["headers"]).json()
    assert sum(hole["strokes"] for hole in detail["hole_scores"]) == 80

    dashboard = api.client.get(f"/api/stats/dashboard/{alice['id']}", headers=alice["headers"]).json()
    assert (dashboard["scoring_average"], dashboard["best_round"]) == (80.0, 80)

    assert api.client.delete(f"/api/rounds/{round_id}", headers=alice["headers"]).status_code == 204
    assert api.client.get(f"/api/rounds/user/{alice['id']}", headers=alice["headers"]).json() == []


def _round_with_breakdown(api, owner, course):
    scores = [{"hole_number": n, "strokes": p + 1, "putts": 2, "shots_to_green": p - 1} for n, p in PARS.items()]
    response = api.client.post("/api/scan/save", headers=owner["headers"], json={
        "course_id": course, "tee_box": "Blue", "date": "2026-10-01", "hole_scores": scores,
    })
    assert response.status_code == 200, response.text
    return response.json()["id"]


async def _mark_unplayed(url, round_id, hole_number):
    conn = await asyncpg.connect(url)
    try:
        await conn.execute(
            """UPDATE users.hole_scores SET played=false, strokes=NULL, putts=NULL, shots_to_green=NULL
               WHERE round_id=$1 AND hole_number=$2""",
            uuid.UUID(round_id), hole_number,
        )
    finally:
        await conn.close()


def editor_payload(detail, changes=None):
    holes = []
    for hole in detail["hole_scores"]:
        edited = (changes or {}).get(hole["hole_number"], {})
        holes.append({
            "hole_number": hole["hole_number"],
            "strokes": edited.get("strokes", hole["strokes"]),
            "putts": edited.get("putts", hole["putts"]),
            "fairway_hit": hole["fairway_hit"],
            "green_in_regulation": hole["green_in_regulation"],
        })
    return {"hole_scores": holes, "tee_box": detail["tee_box"]}


def test_saving_from_the_round_editor_keeps_what_it_does_not_send(api):
    alice = api.user("alice@example.com")
    round_id = _round_with_breakdown(api, alice, custom_course(api, alice))
    asyncio.run(_mark_unplayed(api.url, round_id, 18))
    assert api.client.put(f"/api/rounds/{round_id}", headers=alice["headers"],
                          json={"notes": "windy"}).status_code == 200
    get = lambda: api.client.get(f"/api/rounds/{round_id}", headers=alice["headers"]).json()
    before = get()

    saved = api.client.put(f"/api/rounds/{round_id}", headers=alice["headers"],
                           json=editor_payload(before, {1: {"strokes": 4}}))
    assert saved.status_code == 200, saved.text
    after = get()

    holes = {h["hole_number"]: h for h in after["hole_scores"]}
    assert holes[1]["strokes"] == 4
    assert [holes[n]["shots_to_green"] for n in range(1, 18)] == [PARS[n] - 1 for n in range(1, 18)]
    assert (holes[18]["played"], holes[18]["strokes"]) == (False, None)
    assert [(h["par"], h["handicap"]) for h in after["hole_scores"]] == [(h["par"], h["handicap"]) for h in before["hole_scores"]]
    assert (after["notes"], after["tee_box"]) == ("windy", "Blue")

    completed = api.client.put(f"/api/rounds/{round_id}", headers=alice["headers"],
                              json=editor_payload(after, {18: {"strokes": 5, "putts": 2}}))
    assert completed.status_code == 200, completed.text
    persisted = get()
    last_hole = next(h for h in persisted["hole_scores"] if h["hole_number"] == 18)
    assert (last_hole["played"], last_hole["strokes"], last_hole["putts"]) == (True, 5, 2)
    assert persisted["holes_played"] == 18


def test_round_editor_can_correct_strokes_below_the_stored_shots_to_green(api):
    alice = api.user("alice@example.com")
    round_id = _round_with_breakdown(api, alice, custom_course(api, alice))
    get = lambda: api.client.get(f"/api/rounds/{round_id}", headers=alice["headers"]).json()
    before = get()

    corrected = api.client.put(f"/api/rounds/{round_id}", headers=alice["headers"],
                              json=editor_payload(before, {1: {"strokes": 2, "putts": 1}}))
    assert corrected.status_code == 200, corrected.text
    holes = {h["hole_number"]: h for h in get()["hole_scores"]}
    assert (holes[1]["strokes"], holes[1]["putts"], holes[1]["shots_to_green"]) == (2, 1, None)
    assert holes[2]["shots_to_green"] == 3
    assert (holes[1]["par"], holes[1]["handicap"]) == (before["hole_scores"][0]["par"], before["hole_scores"][0]["handicap"])

    replacement = api.client.put(f"/api/rounds/{round_id}", headers=alice["headers"], json={
        "hole_scores": [{"hole_number": 2, "strokes": 2, "putts": 1, "shots_to_green": 1}],
    })
    assert replacement.status_code == 200, replacement.text
    second = next(h for h in get()["hole_scores"] if h["hole_number"] == 2)
    assert (second["strokes"], second["shots_to_green"]) == (2, 1)

    rejected = api.client.put(f"/api/rounds/{round_id}", headers=alice["headers"], json={
        "hole_scores": [{"hole_number": 2, "shots_to_green": 3}, {"hole_number": 3, "strokes": 7}],
    })
    assert rejected.status_code == 422, rejected.text
    unchanged = {h["hole_number"]: h for h in get()["hole_scores"]}
    assert unchanged[2]["shots_to_green"] == 1
    assert unchanged[3]["strokes"] == 4


def test_a_hole_edit_changes_only_the_fields_it_sends(api):
    alice = api.user("alice@example.com")
    round_id = _round_with_breakdown(api, alice, custom_course(api, alice))
    edit = lambda body: api.client.put(f"/api/rounds/{round_id}", headers=alice["headers"], json=body)
    hole = lambda body: {h["hole_number"]: h for h in body["hole_scores"]}[1]

    putts_only = edit({"hole_scores": [{"hole_number": 1, "putts": 1}]})
    assert putts_only.status_code == 200, putts_only.text
    assert (hole(putts_only.json())["strokes"], hole(putts_only.json())["putts"]) == (5, 1)
    assert hole(putts_only.json())["shots_to_green"] == 3

    cleared = edit({"hole_scores": [{"hole_number": 1, "strokes": None}]})
    assert cleared.status_code == 200, cleared.text
    assert (hole(cleared.json())["strokes"], hole(cleared.json())["putts"]) == (None, 1)
    assert hole(cleared.json())["shots_to_green"] == 3

    too_many = edit({"hole_scores": [{"hole_number": 2, "putts": 9}, {"hole_number": 3, "strokes": 7}]})
    assert too_many.status_code == 422
    unchanged = api.client.get(f"/api/rounds/{round_id}", headers=alice["headers"]).json()
    assert [(h["strokes"], h["putts"]) for h in unchanged["hole_scores"][1:3]] == [(5, 2), (4, 2)]


def test_null_clears_round_fields_and_omitting_them_keeps_them(api):
    alice = api.user("alice@example.com")
    course = custom_course(api, alice)
    round_id = _round_with_breakdown(api, alice, course)
    edit = lambda body: api.client.put(f"/api/rounds/{round_id}", headers=alice["headers"], json=body).json()

    named = edit({"notes": "windy", "course_name_played": "Typed Links"})
    assert (named["notes"], named["tee_box"], named["course_name_played"]) == ("windy", "Blue", "Typed Links")
    kept = edit({"hole_scores": [{"hole_number": 1, "putts": 1}]})
    assert (kept["notes"], kept["tee_box"], kept["course_name_played"]) == ("windy", "Blue", "Typed Links")

    cleared = edit({"notes": None, "tee_box": None, "course_name_played": None})
    assert (cleared["notes"], cleared["tee_box"], cleared["course_name_played"]) == (None, None, None)
    assert cleared["course"]["name"] == "Home Links"


def test_a_round_edit_cannot_change_par_hole_handicap_or_weather(api):
    alice = api.user("alice@example.com")
    course = custom_course(api, alice)
    scores = [{"hole_number": n, "strokes": p + 1, "par_played": p, "handicap_played": n} for n, p in PARS.items()]
    saved = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": course, "tee_box": "Blue", "date": "2026-10-01", "hole_scores": scores,
    })
    assert saved.status_code == 200, saved.text
    url = f"/api/rounds/{saved.json()['id']}"
    stored = lambda: {h["hole_number"]: (h["par_played"], h["handicap_played"]) for h in api.client.get(url, headers=alice["headers"]).json()["hole_scores"]}
    assert stored() == {n: (p, n) for n, p in PARS.items()}

    for body in (
        {"hole_scores": [{"hole_number": 1, "par_played": 5}]},
        {"hole_scores": [{"hole_number": 1, "handicap_played": 18}]},
        {"weather_conditions": "rain"},
    ):
        assert api.client.put(url, headers=alice["headers"], json=body).status_code == 422, body

    after = api.client.get(url, headers=alice["headers"]).json()
    assert stored() == {n: (p, n) for n, p in PARS.items()}
    assert after["total_score"] == saved.json()["total_score"] and "weather_conditions" not in after


@pytest.mark.parametrize("failure", ["invalid_link", "deleted_round"])
def test_a_failed_course_link_leaves_the_course_unfilled(api, monkeypatch, failure):
    alice = api.user("alice@example.com")
    round_id = _round_with_breakdown(api, alice, custom_course(api, alice))
    bare = api.client.post("/api/courses", headers=alice["headers"], json={
        "name": "Bare Links", "holes": [{"number": n, "par": p} for n, p in PARS.items()],
        "tees": [{"color": "Blue"}],
    })
    assert bare.status_code == 201, bare.text
    bare_id = bare.json()["id"]

    original_link = RoundRepositoryDB.link_course_to_round

    async def link_fails(self, *args, **kwargs):
        if failure == "invalid_link":
            raise IntegrityError("link rejected after the gap fill")
        conn = await asyncpg.connect(api.url)
        try:
            await conn.execute("DELETE FROM users.rounds WHERE id=$1", uuid.UUID(round_id))
        finally:
            await conn.close()
        return await original_link(self, *args, **kwargs)

    monkeypatch.setattr(RoundRepositoryDB, "link_course_to_round", link_fails)
    linked = api.client.post(f"/api/rounds/{round_id}/link-course", headers=alice["headers"],
                             json={"course_id": bare_id})
    assert linked.status_code == (422 if failure == "invalid_link" else 404), linked.text

    course = api.client.get(f"/api/courses/{bare_id}", headers=alice["headers"]).json()
    blue = next(t for t in course["tees"] if t["color"] == "Blue")
    assert (blue["course_rating"], blue["slope_rating"], blue["hole_yardages"]) == (None, None, {})
    assert [h["handicap"] for h in course["holes"]] == [None] * 18
    remaining = api.client.get(f"/api/rounds/{round_id}", headers=alice["headers"])
    if failure == "invalid_link":
        assert remaining.json()["course"]["name"] == "Home Links"
    else:
        assert remaining.status_code == 404


SCORECARD_DIR = Path(__file__).resolve().parents[1] / "test_scorecards"
EAGLE_VINES = next(
    case for case in json.loads((SCORECARD_DIR / "quick_eval_cases.json").read_text())["cases"]
    if case["id"] == "eagle_vines_tucker"
)
EAGLE_VINES_STROKES = {int(hole): strokes for hole, strokes in EAGLE_VINES["expected"]["strokes"].items()}


@pytest.fixture
def scan_providers(monkeypatch):
    calls = {"ocr": [], "ocr_bytes": []}

    async def fake_ocr(self, file_path, **kwargs):
        data = await asyncio.to_thread(Path(file_path).read_bytes)
        calls["ocr_bytes"].append(data)
        if data.startswith(b"%PDF-"):
            calls["ocr"].append("PDF")
        else:
            with Image.open(file_path) as image:
                calls["ocr"].append(image.format)
        return {"pages": [{"markdown": EAGLE_VINES_WITH_INITIALS}]}

    monkeypatch.setattr(scan_ocr.MistralOCRService, "ocr_file", fake_ocr)
    return calls


@pytest.fixture
def gemini(monkeypatch):
    from google import genai

    state = {"answer": "", "delay": 0, "calls": []}

    async def generate_content(*, contents, **kwargs):
        state["calls"].append(contents)
        await asyncio.sleep(state["delay"])
        if isinstance(state["answer"], Exception):
            raise state["answer"]
        return SimpleNamespace(text=state["answer"])

    models = SimpleNamespace(generate_content=generate_content)
    monkeypatch.setattr(genai, "Client", lambda api_key: SimpleNamespace(aio=SimpleNamespace(models=models)))
    monkeypatch.setenv("GOOGLE_API_KEY", "offline")
    return state


def as_saved(hole_scores: list) -> list:
    return [{field: value for field, value in hole.items() if field != "calculated"} for hole in hole_scores]


def upload(name: str = "eaglevins_90.jpg") -> dict:
    return {"file": (name, (SCORECARD_DIR / name).read_bytes(), "image/jpeg")}


def test_scan_pipeline_turns_an_uploaded_scorecard_into_a_saved_round(api, scan_providers):
    alice = api.user("alice@example.com")

    ocr = api.client.post("/api/scan/ocr", headers=alice["headers"], files=upload())
    assert ocr.status_code == 200, ocr.text
    assert scan_providers["ocr"] == ["JPEG"]
    extract = api.client.post(
        "/api/scan/extract",
        headers=alice["headers"],
        files=upload(),
        data={"ocr_text": ocr.json()["ocr_text"], "user_context": EAGLE_VINES["user_context"]},
    )
    assert extract.status_code == 200, extract.text
    assert len(scan_providers["ocr"]) == 1
    extracted = extract.json()["round"]
    assert {h["hole_number"]: h["strokes"] for h in extracted["hole_scores"]} == EAGLE_VINES_STROKES

    unreviewed = {"tee_box": "White", "date": "2026-10-02", "hole_scores": as_saved(extracted["hole_scores"])}
    no_course = api.client.post("/api/scan/save", headers=alice["headers"], json=unreviewed)
    assert (no_course.status_code, no_course.json()) == (422, {"detail": "Link a course or type the course name to save this round."})
    assert api.client.get(f"/api/rounds/user/{alice['id']}", headers=alice["headers"]).json() == []

    reviewed = unreviewed | {
        "course_name": "Eagle Vines",
        "course_holes": [{"hole_number": h["number"], "par": h["par"]} for h in extracted["course"]["holes"]],
        "tee_yardages": {str(n): 380 for n in range(1, 19)},
    }
    saved = api.client.post("/api/scan/save", headers=alice["headers"], json=reviewed)
    assert saved.status_code == 200, saved.text
    assert saved.json()["total_score"] == sum(EAGLE_VINES_STROKES.values()) == 90

    detail = api.client.get(f"/api/rounds/{saved.json()['id']}", headers=alice["headers"]).json()
    assert {h["hole_number"]: h["strokes"] for h in detail["hole_scores"]} == EAGLE_VINES_STROKES
    assert sum(h["par_played"] for h in detail["hole_scores"]) == 72
    course_id = detail["course"]["id"]
    assert detail["course"]["name"] == "Eagle Vines"
    bob = api.user("bob@example.com")
    assert api.client.get(f"/api/courses/{course_id}", headers=bob["headers"]).status_code == 403

    again = api.client.post("/api/scan/save", headers=alice["headers"], json=reviewed | {"date": "2026-10-09"})
    assert again.status_code == 200, again.text
    second = api.client.get(f"/api/rounds/{again.json()['id']}", headers=alice["headers"]).json()
    assert second["course"]["id"] == course_id


@pytest.mark.parametrize(("caller", "seventh"), [
    ("anonymous", 429), ("junk token", 429), ("signed in", 200), ("junk token beside a real cookie", 200),
])
def test_only_a_real_session_earns_the_signed_in_scan_quota(api, scan_providers, caller, seventh):
    signed_in = caller in ("signed in", "junk token beside a real cookie")
    user_headers = api.user("alice@example.com")["headers"] if signed_in else {}
    if caller == "junk token beside a real cookie":
        api.client.cookies.set(auth_utils.get_access_token_cookie_name(), user_headers["Authorization"].removeprefix("Bearer "))
    headers = user_headers if caller == "signed in" else (
        {"Authorization": "Bearer not-a-real-token"} if "junk" in caller else {}
    )

    statuses = [api.client.post("/api/scan/ocr", files=upload(), headers=headers).status_code for _ in range(7)]

    assert statuses == [200] * 6 + [seventh]


def test_scan_extract_and_save_refuse_another_users_course(api, scan_providers):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    private = custom_course(api, alice)

    extract = api.client.post(
        "/api/scan/extract",
        headers=bob["headers"],
        files=upload(),
        data={"ocr_text": EAGLE_VINES_WITH_INITIALS, "course_id": private},
    )
    assert extract.status_code == 403, extract.text
    scores = [{"hole_number": n, "strokes": p} for n, p in PARS.items()]
    save = api.client.post("/api/scan/save", headers=bob["headers"],
                           json={"course_id": private, "tee_box": "Blue", "hole_scores": scores})
    assert save.status_code == 403, save.text
    missing_id = str(uuid.uuid4())
    missing = api.client.post("/api/scan/save", headers=bob["headers"],
                              json={"course_id": missing_id, "tee_box": "Blue", "hole_scores": scores})
    assert (missing.status_code, missing.json()["detail"]) == (404, f"Course {missing_id} not found")
    assert api.client.get(f"/api/rounds/user/{bob['id']}", headers=bob["headers"]).json() == []

    as_bob = {"user_id": bob["id"], "course_id": private, "tee_box": "Blue", "hole_scores": scores}
    assert api.client.post("/api/scan/save", headers=alice["headers"], json=as_bob).status_code == 200
    assert len(api.client.get(f"/api/rounds/user/{alice['id']}", headers=alice["headers"]).json()) == 1
    assert api.client.get(f"/api/rounds/user/{bob['id']}", headers=bob["headers"]).json() == []
    assert scan_providers["ocr"] == []


MISTRAL_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "mistral"
GEMINI_FIXTURES = MISTRAL_FIXTURES.parent / "gemini"
EVAL_CASES = {
    case.case_id: case for suite in ("quick", "large") for case in load_cases(SUITE_MANIFEST_PATHS[suite])
}
FIXTURE_MINIMUMS = {
    "360_ewa_beach_d": 17, "360_ewa_beach_g": 18, "bay_view_d": 52, "bay_view_g": 53,
    "blackhawk_falls_derek": 51, "blue_rock_springs_west_g": 53, "boundary_oaks_d": 53,
    "boundary_oaks_g": 53, "corica_park_south_d": 53, "diablo_creek_d": 54, "diablo_creek_g": 54,
    "franklin_canyon_d": 54, "franklin_canyon_g": 54, "ko_olina_d": 53, "ko_olina_g": 54,
    "lake_chabot_d": 31, "lake_chabot_g": 33,
    "metropolitan_d": 54, "rancho_solano_d": 52, "rancho_solano_g": 54, "shadow_lakes_d": 54,
    "yocha_dehe_g": 49,
    "blue_rock_tucker": 18, "eagle_vines_tucker": 18, "half_moon_bay_g": 54, "half_moon_bay_t": 54,
}


def test_every_eval_case_is_covered_by_a_capture_and_a_minimum():
    assert set(FIXTURE_MINIMUMS) == set(EVAL_CASES)
    for case in EVAL_CASES.values():
        assert (MISTRAL_FIXTURES / f"{case.image.rsplit('.', 1)[0]}.json").is_file(), case.image


@pytest.fixture
def mistral_capture(monkeypatch):
    state = {"image": None, "damage": lambda tables: None}

    async def fake_ocr(self, file_path, **kwargs):
        capture = json.loads((MISTRAL_FIXTURES / f"{state['image']}.json").read_text())
        tables = [BeautifulSoup(table["content"], "html.parser") for table in capture["pages"][0]["tables"]]
        state["damage"](tables)
        for table, content in zip(capture["pages"][0]["tables"], tables):
            table["content"] = str(content)
        return capture

    monkeypatch.setattr(scan_ocr.MistralOCRService, "ocr_file", fake_ocr)
    return state


def cell_at(tables, table: int, row: int, cell: int):
    return tables[table].find_all("tr")[row].find_all(["td", "th"])[cell]


def without_cell(*place: int):
    return lambda tables: cell_at(tables, *place).decompose()


def with_blank_cells(*places: tuple[int, int, int]):
    return lambda tables: [cell_at(tables, *place).clear() for place in places]


def extract_case(api, mistral_capture, case_id: str, *, prefetched: bool = True, context: str | None = None):
    case = EVAL_CASES[case_id]
    mistral_capture["image"] = case.image.rsplit(".", 1)[0]
    alice = api.user(f"{case_id}@example.com")
    ocr = api.client.post("/api/scan/ocr", headers=alice["headers"], files=upload(case.image))
    assert ocr.status_code == 200, ocr.text
    extract = api.client.post(
        "/api/scan/extract",
        headers=alice["headers"],
        files=upload(case.image),
        data={"user_context": context or case.user_context}
        | ({"ocr_text": ocr.json()["ocr_text"]} if prefetched else {}),
    )
    return case, extract


@pytest.mark.parametrize("case_id", sorted(FIXTURE_MINIMUMS))
def test_mistral_captures_extract_the_expected_scores(api, mistral_capture, case_id):
    case, extract = extract_case(api, mistral_capture, case_id)
    assert extract.status_code == 200, extract.text
    body = extract.json()
    assert set(body) == {"round", "confidence", "fields_needing_review", "review_notes"}

    graded = grade_case(case, body["round"]["hole_scores"])
    assert graded.matched_cells >= FIXTURE_MINIMUMS[case_id], graded.mismatches


@pytest.mark.parametrize("prefetched", [True, False])
@pytest.mark.parametrize(("case_id", "answer", "calls", "cells", "unread"), [
    ("half_moon_bay_g", "rancho_solano", 0, 54, []),
    ("yocha_dehe_g", "rancho_solano", 0, 49, []),
    ("rancho_solano_d", "rancho_solano", 0, 52, []),
    ("rancho_solano_d", "rancho_solano", 0, 26, [(3, 2, 5), (3, 2, 6)]),
    ("rancho_solano_g", "rancho_solano", 1, 54, [(1, 7, 5), (1, 7, 6), (1, 8, 5), (1, 8, 6)]),
    ("lake_chabot_g", "lake_chabot", 1, 33, []),
])
def test_gemini_is_called_only_for_a_broken_table_and_kept_only_when_better(
    api, mistral_capture, gemini, case_id, answer, calls, cells, unread, prefetched
):
    mistral_capture["damage"] = with_blank_cells(*unread)
    gemini["answer"] = (GEMINI_FIXTURES / f"{answer}.md").read_text()
    case, extract = extract_case(api, mistral_capture, case_id, prefetched=prefetched)

    assert extract.status_code == 200, extract.text
    assert len(gemini["calls"]) == calls
    assert grade_case(case, extract.json()["round"]["hole_scores"]).matched_cells == cells


def test_missing_name_fallback_flags_the_round_for_review(api, mistral_capture):
    # Mistral read every digit of D's rows on this card but left the name cell blank.
    _case, extract = extract_case(api, mistral_capture, "rancho_solano_d")
    assert extract.status_code == 200, extract.text
    body = extract.json()
    assert sum(h["strokes"] is not None for h in body["round"]["hole_scores"]) >= 17
    assert PLAYER_NAME_NOT_READ in body["fields_needing_review"]
    name_note = {"hole_number": None, "field": None, "message": SCAN_REVIEW_REASONS["player_name_not_read"]}
    assert name_note in body["review_notes"]
    _case, found = extract_case(api, mistral_capture, "rancho_solano_g")
    assert PLAYER_NAME_NOT_READ not in found.json()["fields_needing_review"]
    assert name_note not in found.json()["review_notes"]

def review_messages(response) -> dict:
    return {(note["hole_number"], note["field"]): note["message"] for note in response.json()["review_notes"]}


BREAKDOWN = SCAN_REVIEW_REASONS["breakdown_conflict"]
NO_SCORE = SCAN_REVIEW_REASONS["strokes_missing"]
WORKED_OUT = SCAN_REVIEW_REASONS["worked_out"]


def marked(response) -> dict:
    return {hole["hole_number"]: hole["calculated"] for hole in response.json()["round"]["hole_scores"] if hole["calculated"]}


def level_of(response, hole: int, field: str = "strokes") -> str:
    return next(h for h in response.json()["confidence"]["hole_scores"] if h["hole_number"] == hole)["fields"][field]["level"]


def strokes_level(response, hole: int) -> str:
    return level_of(response, hole)


@pytest.mark.parametrize("prefetched", [True, False])
@pytest.mark.parametrize(("case_id", "place", "hole"), [
    ("diablo_creek_d", (0, 11, 4), 4),
    ("diablo_creek_d", (0, 11, 15), 13),
    ("ko_olina_g", (0, 7, 3), 4),
    ("ko_olina_g", (1, 7, 4), 13),
])
def test_a_dropped_score_is_put_back_in_its_hole_when_shots_and_putts_prove_which(
    api, mistral_capture, gemini, case_id, place, hole, prefetched
):
    mistral_capture["damage"] = without_cell(*place)
    case, extract = extract_case(api, mistral_capture, case_id, prefetched=prefetched)

    assert extract.status_code == 200, extract.text
    assert strokes_by_hole(extract.json()["round"]["hole_scores"]) == case.expected["strokes"]
    assert review_messages(extract)[hole, "strokes"] == WORKED_OUT
    assert marked(extract)[hole] == ["strokes"]
    assert strokes_level(extract, hole) != "high"
    assert gemini["calls"] == []


@pytest.mark.parametrize(("case_id", "place", "lost"), [
    ("360_ewa_beach_g", (0, 6, 3), FRONT_NINE),
    ("360_ewa_beach_g", (0, 6, 15), BACK_NINE),
    ("blue_rock_tucker", (0, 5, 4), FRONT_NINE),
])
def test_a_dropped_score_nothing_can_place_leaves_its_nine_blank_and_keeps_the_other(
    api, mistral_capture, gemini, case_id, place, lost
):
    mistral_capture["damage"] = without_cell(*place)
    case, extract = extract_case(api, mistral_capture, case_id)

    assert extract.status_code == 200, extract.text
    assert strokes_by_hole(extract.json()["round"]["hole_scores"]) == case.expected["strokes"] | dict.fromkeys(lost)
    assert {hole for (hole, _), message in review_messages(extract).items() if message == NO_SCORE} == set(lost)
    assert gemini["calls"] == []


@pytest.mark.parametrize("golfer", ["I am player 1", "my name is Tucker"])
def test_an_empty_first_hole_is_not_taken_for_a_label(api, mistral_capture, golfer):
    mistral_capture["damage"] = with_blank_cells((2, 7, 1))
    context = f"no putts recorded. scores written to par. {golfer}"
    case, extract = extract_case(api, mistral_capture, "eagle_vines_tucker", context=context)

    assert extract.status_code == 200, extract.text
    assert strokes_by_hole(extract.json()["round"]["hole_scores"]) == case.expected["strokes"] | {1: None}


@pytest.mark.parametrize("hole", [4, *BACK_NINE])
def test_an_extra_cell_never_hides_a_dropped_score(api, mistral_capture, hole):
    mistral_capture["damage"] = without_cell(2, 7, hole if hole <= 9 else hole + 2)
    case, extract = extract_case(api, mistral_capture, "eagle_vines_tucker")

    assert extract.status_code == 200, extract.text
    lost, kept = (FRONT_NINE, BACK_NINE) if hole <= 9 else (BACK_NINE, FRONT_NINE)
    strokes = strokes_by_hole(extract.json()["round"]["hole_scores"])
    assert {n: strokes[n] for n in kept} == {n: case.expected["strokes"][n] for n in kept}
    assert {n for n in lost if strokes[n] is not None} == set()


FRONT_NINE_CARD = (MISTRAL_FIXTURES / "front_nine_two_golfers.md").read_text()
FRONT_NINE_CONTEXT = "scores written to par. {holes}name on shots to green row. row order: shots to green, putts, score"
FRONT_NINE_STROKES = dict(zip(FRONT_NINE, [5, 4, 4, 6, 5, 5, 5, 4, 4]))
FRONT_NINE_SECOND_PLAYER = dict(zip(FRONT_NINE, [6, 7, 4, 6, 5, 7, 5, 4, 5]))


def scan_ocr_text(api, golfer, user_context: str, card: str = FRONT_NINE_CARD, course_id: str | None = None):
    return api.client.post("/api/scan/extract", headers=golfer["headers"],
                           files={"file": ("card.png", png_bytes(), "image/png")},
                           data={"ocr_text": card, "user_context": user_context}
                           | ({"course_id": course_id} if course_id else {}))


def scan_failure(reason: str, detail: str, holes: list[int] | None = None) -> dict:
    return {"detail": detail, "failure": {
        "category": "unreadable_scores", "stage": "parse", "reason": reason, "holes": holes or [],
    }}


def extract_front_nine(api, golfer, *, nine_holes: bool, course_id: str | None = None) -> dict:
    context = FRONT_NINE_CONTEXT.format(holes="9 holes played. " if nine_holes else "") + ". I am player 1"
    response = scan_ocr_text(api, golfer, context, course_id=course_id)
    assert response.status_code == 200, response.text
    return response.json()


def strokes_by_hole(hole_scores: list[dict]) -> dict:
    return {h["hole_number"]: h["strokes"] for h in hole_scores}


def card_row(label: str, values) -> str:
    return "| " + " | ".join([label, *("" if v is None else str(v) for v in values)]) + " |"


def test_a_card_with_several_players_and_no_name_found_asks_which_player_you_are(api):
    alice = api.user("alice@example.com")
    nine = FRONT_NINE_CONTEXT.format(holes="9 holes played. ")

    def choice(detail: str, *players: dict) -> dict:
        return {
            "detail": detail, "code": "choose_player",
            "players": [
                {"player": n, "hole_scores": [{"hole_number": h, "strokes": s} for h, s in strokes.items()]}
                for n, strokes in enumerate(players, start=1)
            ],
            "failure": {"category": "unreadable_scores", "stage": "parse"},
        }

    named = scan_ocr_text(api, alice, f"my name is G. {nine}")
    assert named.status_code == 422, named.text
    assert named.json() == choice(SEVERAL_PLAYERS_NO_NAME, FRONT_NINE_STROKES, FRONT_NINE_SECOND_PLAYER)
    nameless = scan_ocr_text(api, alice, nine)
    assert nameless.status_code == 422, nameless.text
    assert nameless.json() == choice(SEVERAL_PLAYERS_NO_NAME, FRONT_NINE_STROKES, FRONT_NINE_SECOND_PLAYER)
    eighteen = scan_ocr_text(api, alice, FRONT_NINE_CONTEXT.format(holes=""))
    assert eighteen.json() == choice(
        SEVERAL_PLAYERS_NO_NAME,
        FRONT_NINE_STROKES | dict.fromkeys(BACK_NINE), FRONT_NINE_SECOND_PLAYER | dict.fromkeys(BACK_NINE),
    )

    second = scan_ocr_text(api, alice, f"my name is G. {nine}. I am player 2")
    assert second.status_code == 200, second.text
    assert strokes_by_hole(second.json()["round"]["hole_scores"]) == FRONT_NINE_SECOND_PLAYER
    assert PLAYER_NAME_NOT_READ not in second.json()["fields_needing_review"]
    first = scan_ocr_text(api, alice, f"{nine}. I am player 1")
    assert strokes_by_hole(first.json()["round"]["hole_scores"]) == FRONT_NINE_STROKES

    no_such_player = scan_ocr_text(api, alice, f"{nine}. I am player 3")
    assert no_such_player.status_code == 422, no_such_player.text
    assert no_such_player.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


def test_a_found_name_or_a_single_player_never_asks_which_player_you_are(api):
    alice = api.user("alice@example.com")
    nine = FRONT_NINE_CONTEXT.format(holes="9 holes played. ")
    lines = FRONT_NINE_CARD.splitlines()
    first_shots_row, second_shots_row = 5, 9
    labeled = lines.copy()
    labeled[first_shots_row] = labeled[first_shots_row].replace("|  |", "| G |", 1)
    labeled[second_shots_row] = labeled[second_shots_row].replace("|  |", "| T |", 1)
    one_player = lines[:second_shots_row] + lines[second_shots_row + 3:]

    found = scan_ocr_text(api, alice, f"my name is T. {nine}", card="\n".join(labeled))
    alone = scan_ocr_text(api, alice, nine, card="\n".join(one_player))

    assert found.status_code == 200, found.text
    assert strokes_by_hole(found.json()["round"]["hole_scores"]) == FRONT_NINE_SECOND_PLAYER
    assert alone.status_code == 200, alone.text
    assert strokes_by_hole(alone.json()["round"]["hole_scores"]) == FRONT_NINE_STROKES


def test_choosing_a_player_reads_their_nine_on_an_eighteen_hole_card(api):
    alice = api.user("alice@example.com")
    sam = [PARS[n] + 1 for n in FRONT_NINE]
    tucker = [PARS[n] for n in FRONT_NINE]
    card = "\n".join([
        card_row("HOLE", FULL_ROUND), card_row("PAR", PARS.values()),
        card_row("", [*sam, *[None] * 9]), card_row("", [*tucker, *[None] * 9]),
    ])
    context = "no putts recorded. 9 holes played"

    asked = scan_ocr_text(api, alice, context, card=card)
    chosen = scan_ocr_text(api, alice, f"{context}. I am player 2", card=card)

    assert asked.status_code == 422, asked.text
    assert [(p["player"], strokes_by_hole(p["hole_scores"])) for p in asked.json()["players"]] == [
        (1, dict(zip(FRONT_NINE, sam))), (2, dict(zip(FRONT_NINE, tucker))),
    ]
    assert chosen.status_code == 200, chosen.text
    assert strokes_by_hole(chosen.json()["round"]["hole_scores"]) == dict(zip(FRONT_NINE, tucker))


def test_a_chosen_player_with_a_blank_gets_their_own_row_never_another_players(api):
    alice = api.user("alice@example.com")
    first = [5] * 8 + [None]
    card = "\n".join([
        card_row("HOLE", FRONT_NINE), card_row("PAR", [4] * 9), card_row("", first), card_row("", [6] * 9),
    ])

    asked = scan_ocr_text(api, alice, "no putts recorded", card=card)
    chosen = scan_ocr_text(api, alice, "no putts recorded. I am player 1", card=card)

    assert asked.status_code == 422, asked.text
    assert [(p["player"], strokes_by_hole(p["hole_scores"])) for p in asked.json()["players"]] == [
        (1, dict(zip(FRONT_NINE, first)) | dict.fromkeys(BACK_NINE)),
        (2, dict.fromkeys(FRONT_NINE, 6) | dict.fromkeys(BACK_NINE)),
    ]
    assert chosen.status_code == 200, chosen.text
    assert strokes_by_hole(chosen.json()["round"]["hole_scores"]) == dict(zip(FRONT_NINE, first)) | dict.fromkeys(
        BACK_NINE
    )


def test_a_split_card_offers_its_players_and_refuses_a_player_past_them(api):
    alice = api.user("alice@example.com")
    card = "\n".join([
        card_row("HOLE", [*FRONT_NINE, "OUT"]), card_row("PAR", [4] * 9 + [36]),
        card_row("", [5] * 9 + [45]), card_row("", [6] * 9 + [54]),
        "",
        card_row("HOLE", [*BACK_NINE, "IN"]), card_row("PAR", [4] * 9 + [36]),
        card_row("", [4] * 9 + [36]), card_row("", [3] * 9 + [27]),
    ])

    asked = scan_ocr_text(api, alice, "no putts recorded", card=card)
    third = scan_ocr_text(api, alice, "no putts recorded. I am player 3", card=card)

    assert asked.status_code == 422, asked.text
    assert [(p["player"], strokes_by_hole(p["hole_scores"])) for p in asked.json()["players"]] == [
        (1, dict.fromkeys(FRONT_NINE, 5) | dict.fromkeys(BACK_NINE, 4)),
        (2, dict.fromkeys(FRONT_NINE, 6) | dict.fromkeys(BACK_NINE, 3)),
    ]
    assert third.status_code == 422, third.text
    assert third.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


def nine_hole_card(*rows) -> str:
    return "\n".join([card_row("HOLE", FRONT_NINE), card_row("PAR", [4] * 9), *(card_row(*row) for row in rows)])


def offered_players(response) -> list:
    return [(p["player"], strokes_by_hole(p["hole_scores"])) for p in response.json()["players"]]


def front_nine_only(strokes) -> dict:
    return dict(zip(FRONT_NINE, strokes)) | dict.fromkeys(BACK_NINE)


def test_putts_rows_the_form_left_out_are_not_offered_as_players(api):
    alice = api.user("alice@example.com")
    card = nine_hole_card(("Sam", [5] * 9), ("", [2] * 9), ("Tucker", [4] * 9), ("", [1] * 9))

    asked = scan_ocr_text(api, alice, "no putts recorded", card=card)
    second = scan_ocr_text(api, alice, "no putts recorded. I am player 2", card=card)

    assert asked.status_code == 422, asked.text
    assert offered_players(asked) == [(1, front_nine_only([5] * 9)), (2, front_nine_only([4] * 9))]
    assert second.status_code == 200, second.text
    assert strokes_by_hole(second.json()["round"]["hole_scores"]) == front_nine_only([4] * 9)


def test_a_card_whose_rows_cannot_be_split_into_players_is_refused_without_a_choice(api):
    alice = api.user("alice@example.com")
    card = nine_hole_card(("", [5] * 9), ("", [6, 6, 6] + [None] * 6), ("", [7] * 9))

    refused = scan_ocr_text(api, alice, "no putts recorded", card=card)

    assert refused.status_code == 422, refused.text
    assert refused.json() == scan_failure("SEVERAL_PLAYERS_ENTER_NAME", SEVERAL_PLAYERS_ENTER_NAME)


def test_a_golfer_who_left_holes_blank_is_offered_and_keeps_everyone_elses_number(api):
    alice = api.user("alice@example.com")
    blanks = [6, None, None, None, 6, 6, 6, 6, 6]
    card = nine_hole_card(("", [5] * 9), ("", blanks), ("", [7] * 9))

    asked = scan_ocr_text(api, alice, "no putts recorded", card=card)
    third = scan_ocr_text(api, alice, "no putts recorded. I am player 3", card=card)

    assert asked.status_code == 422, asked.text
    assert offered_players(asked) == [
        (1, front_nine_only([5] * 9)), (2, front_nine_only(blanks)), (3, front_nine_only([7] * 9)),
    ]
    assert third.status_code == 200, third.text
    assert strokes_by_hole(third.json()["round"]["hole_scores"]) == front_nine_only([7] * 9)


def test_a_partly_scored_golfer_at_the_top_is_never_skipped_for_the_next_one(api):
    alice = api.user("alice@example.com")
    card = nine_hole_card(("", [4, 5, 4, None, None, None, None, None, None]), ("", [5] * 9), ("", [7] * 9))

    asked = scan_ocr_text(api, alice, "no putts recorded", card=card)
    first = scan_ocr_text(api, alice, "no putts recorded. I am player 1", card=card)

    assert asked.status_code == 422, asked.text
    assert asked.json() == scan_failure("SEVERAL_PLAYERS_ENTER_NAME", SEVERAL_PLAYERS_ENTER_NAME)
    assert first.status_code == 422, first.text


def test_a_named_golfer_with_no_scores_is_never_skipped_for_the_next_one(api):
    alice = api.user("alice@example.com")
    card = nine_hole_card(("Sam", [5] * 9), ("Pat", [None] * 9), ("Tucker", [7] * 9))

    asked = scan_ocr_text(api, alice, "no putts recorded", card=card)
    second = scan_ocr_text(api, alice, "no putts recorded. I am player 2", card=card)

    assert asked.status_code == 422, asked.text
    assert asked.json() == scan_failure("SEVERAL_PLAYERS_ENTER_NAME", SEVERAL_PLAYERS_ENTER_NAME)
    assert second.status_code == 422, second.text
    assert second.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


def test_a_split_card_whose_back_table_puts_putts_above_the_score_is_refused(api):
    alice = api.user("alice@example.com")
    card = "\n".join([
        card_row("HOLE", [*FRONT_NINE, "OUT"]), card_row("PAR", [4] * 9 + [36]),
        card_row("Sam", [5] * 9 + [45]), card_row("Putts", [2] * 9 + [18]),
        card_row("Tucker", [7] * 9 + [63]), card_row("Putts", [1] * 9 + [9]),
        "",
        card_row("HOLE", [*BACK_NINE, "IN"]), card_row("PAR", [4] * 9 + [36]),
        card_row("Putts", [2] * 9 + [18]), card_row("Sam", [5] * 9 + [45]),
        card_row("Putts", [1] * 9 + [9]), card_row("Tucker", [7] * 9 + [63]),
    ])
    context = "name on score row. row order: score, putts"

    asked = scan_ocr_text(api, alice, context, card=card)
    second = scan_ocr_text(api, alice, f"{context}. I am player 2", card=card)

    assert asked.status_code == 422, asked.text
    assert asked.json() == scan_failure("SEVERAL_PLAYERS_ENTER_NAME", SEVERAL_PLAYERS_ENTER_NAME)
    assert second.status_code == 422, second.text
    assert second.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


def test_a_card_with_its_golfers_names_and_no_name_typed_asks_which_player_you_are(api):
    alice = api.user("alice@example.com")
    card = nine_hole_card(("Sam", [5] * 9), ("Tucker", [7] * 9))

    asked = scan_ocr_text(api, alice, "no putts recorded", card=card)
    second = scan_ocr_text(api, alice, "no putts recorded. i am player 2", card=card)

    assert asked.status_code == 422, asked.text
    assert asked.json()["code"] == "choose_player"
    assert offered_players(asked) == [(1, front_nine_only([5] * 9)), (2, front_nine_only([7] * 9))]
    assert second.status_code == 200, second.text
    assert strokes_by_hole(second.json()["round"]["hole_scores"]) == front_nine_only([7] * 9)


@pytest.mark.parametrize("label", ["Pat", ""])
@pytest.mark.parametrize(("pat", "read"), [
    ([4, 5, 6, 3, 7, 8, 2, 10, 9], [4, 5, 6, 3, 7, 8, 2, 10, 9]),
    ([4, 5, 6, 7, 8, 3, 9, 16, 2], [4, 5, 6, 7, 8, 3, 9, None, 2]),
])
def test_a_golfer_whose_strokes_are_all_different_is_offered_in_their_place(api, label, pat, read):
    alice = api.user("alice@example.com")
    card = nine_hole_card(("Sam", [5] * 9), (label, pat), ("Tucker", [7] * 9))

    asked = scan_ocr_text(api, alice, "no putts recorded", card=card)
    second = scan_ocr_text(api, alice, "no putts recorded. i am player 2", card=card)

    assert asked.status_code == 422, asked.text
    assert [player for player, _ in offered_players(asked)] == [1, 2, 3]
    assert second.status_code == 200, second.text
    assert strokes_by_hole(second.json()["round"]["hole_scores"]) == front_nine_only(read)


def test_a_second_golfer_the_form_reads_as_putts_is_offered_not_merged(api):
    alice = api.user("alice@example.com")
    two_golfers = nine_hole_card(("", [5] * 9), ("", [7] * 9))
    one_golfer = nine_hole_card(("", [5] * 9), ("", [2] * 9))
    context = "row order: score, putts. 9 holes played"

    asked = scan_ocr_text(api, alice, context, card=two_golfers)
    second = scan_ocr_text(api, alice, f"{context}. I am player 2", card=two_golfers)
    alone = scan_ocr_text(api, alice, context, card=one_golfer)

    assert asked.status_code == 422, asked.text
    assert offered_players(asked) == [(1, dict.fromkeys(FRONT_NINE, 5)), (2, dict.fromkeys(FRONT_NINE, 7))]
    assert second.status_code == 200, second.text
    assert strokes_by_hole(second.json()["round"]["hole_scores"]) == dict.fromkeys(FRONT_NINE, 7)
    assert alone.status_code == 200, alone.text
    assert [(h["strokes"], h["putts"]) for h in alone.json()["round"]["hole_scores"]] == [(5, 2)] * 9


def test_a_chosen_players_back_nine_on_a_split_card_is_never_a_neighbours(api):
    alice = api.user("alice@example.com")
    blanks = [4, None, None, None, 4, 4, 4, 4, 4]
    card = "\n".join([
        card_row("HOLE", [*FRONT_NINE, "OUT"]), card_row("PAR", [4] * 9 + [36]),
        card_row("", [5] * 9 + [45]), card_row("", [6] * 9 + [54]),
        "",
        card_row("HOLE", [*BACK_NINE, "IN"]), card_row("PAR", [4] * 9 + [36]),
        card_row("", [*blanks, None]), card_row("", [3] * 9 + [27]),
    ])

    first = scan_ocr_text(api, alice, "no putts recorded. I am player 1", card=card)

    assert first.status_code == 200, first.text
    assert strokes_by_hole(first.json()["round"]["hole_scores"]) == (
        dict.fromkeys(FRONT_NINE, 5) | dict(zip(BACK_NINE, blanks))
    )


def test_a_nine_hole_scan_returns_only_the_nine_played(api):
    alice = api.user("alice@example.com")

    nine = extract_front_nine(api, alice, nine_holes=True)
    eighteen = extract_front_nine(api, alice, nine_holes=False)

    scanned = nine["round"]
    assert {h["hole_number"]: h["strokes"] for h in scanned["hole_scores"]} == FRONT_NINE_STROKES
    assert [h["number"] for h in scanned["course"]["holes"]] == list(FRONT_NINE)
    assert scanned["course"]["par"] == 36
    assert all(set(tee["hole_yardages"]) == {str(n) for n in FRONT_NINE} for tee in scanned["course"]["tees"])
    assert [h["hole_number"] for h in nine["confidence"]["hole_scores"]] == list(FRONT_NINE)
    assert nine["fields_needing_review"] == [SCAN_REVIEW_NOTES["sign_corrected"].format(hole=9)]
    assert nine["confidence"]["level"] == "high"

    assert [h["hole_number"] for h in eighteen["round"]["hole_scores"]] == list(FULL_ROUND)
    assert {h["hole_number"]: h["strokes"] for h in eighteen["round"]["hole_scores"]} == (
        FRONT_NINE_STROKES | dict.fromkeys(BACK_NINE)
    )
    assert eighteen["round"]["course"]["par"] is None
    assert eighteen["fields_needing_review"] == [SCAN_REVIEW_NOTES["sign_corrected"].format(hole=9)] + [
        SCAN_REVIEW_NOTES["strokes_missing"].format(hole=n) for n in BACK_NINE
    ]

    back_card = scan_table([None] * 9 + [PARS[n] + 1 for n in BACK_NINE], PARS.values())
    back = api.client.post("/api/scan/extract", headers=alice["headers"],
                           files={"file": ("card.png", png_bytes(), "image/png")},
                           data={"ocr_text": back_card, "user_context": "no putts recorded. 9 holes played"})
    assert back.status_code == 200, back.text
    assert {h["hole_number"]: h["strokes"] for h in back.json()["round"]["hole_scores"]} == {
        n: PARS[n] + 1 for n in BACK_NINE
    }
    assert [h["number"] for h in back.json()["round"]["course"]["holes"]] == list(BACK_NINE)
    assert back.json()["fields_needing_review"] == []


def test_a_named_golfers_nine_on_an_eighteen_hole_card_is_read_and_the_other_nine_left_blank(api):
    alice = api.user("alice@example.com")
    sam = [PARS[n] + 1 for n in FRONT_NINE]
    tucker = [PARS[n] for n in FRONT_NINE]

    def row(label, values):
        return "| " + " | ".join([label, *[str(v) if v is not None else "" for v in values]]) + " |"

    card = "\n".join([
        row("HOLE", FULL_ROUND), row("PAR", PARS.values()),
        row("Sam", [*sam, *[None] * 9]), row("Tucker", [*tucker, *[None] * 9]),
    ])

    def extract(context):
        return api.client.post("/api/scan/extract", headers=alice["headers"],
                               files={"file": ("card.png", png_bytes(), "image/png")},
                               data={"ocr_text": card, "user_context": context})

    nine = extract("my name is Tucker. no putts recorded. 9 holes played")
    assert nine.status_code == 200, nine.text
    assert {h["hole_number"]: h["strokes"] for h in nine.json()["round"]["hole_scores"]} == dict(zip(FRONT_NINE, tucker))

    eighteen = extract("my name is Tucker. no putts recorded")
    assert eighteen.status_code == 200, eighteen.text
    assert strokes_by_hole(eighteen.json()["round"]["hole_scores"]) == front_nine_only(tucker)


def test_a_scanned_nine_saves_on_a_new_nine_hole_course_as_a_nine_hole_round(api):
    alice = api.user("alice@example.com")
    scanned = extract_front_nine(api, alice, nine_holes=True)["round"]

    saved = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_name": "Friends Links", "tee_box": scanned["course"]["tees"][1]["color"], "date": "2026-10-03",
        "hole_scores": as_saved(scanned["hole_scores"]), "nine": "front", "course_total_holes": 9,
        "course_holes": [{"hole_number": h["number"], "par": h["par"], "handicap": h["handicap"]}
                         for h in scanned["course"]["holes"]],
        "all_tees": [{"color": t["color"], "hole_yardages": t["hole_yardages"]} for t in scanned["course"]["tees"]],
    })

    assert saved.status_code == 200, saved.text
    assert saved.json()["total_score"] == 42
    detail = api.client.get(f"/api/rounds/{saved.json()['id']}", headers=alice["headers"]).json()
    assert (detail["intended_holes"], detail["course"]["total_holes"], detail["par"]) == (list(FRONT_NINE), 9, 36)
    listed = api.client.get(f"/api/rounds/user/{alice['id']}", headers=alice["headers"]).json()
    assert [(row["id"], row["holes"], row["total_score"]) for row in listed] == [(saved.json()["id"], 9, 42)]


def test_an_extracted_nine_saved_without_a_course_uses_its_played_par_for_the_handicap(api):
    alice = api.user("alice@example.com")
    api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"handicap": 14.0}).raise_for_status()
    scanned = extract_front_nine(api, alice, nine_holes=True)["round"]
    pars = {h["number"]: h["par"] for h in scanned["course"]["holes"]}

    async def persist_unlinked():
        pool = await asyncpg.create_pool(api.url, min_size=1, max_size=1)
        try:
            return await DatabaseManager(pool).rounds.create_round(Round(
                date=datetime.now(timezone.utc), intended_holes=FRONT_NINE, course_name_played="Unknown Links",
                hole_scores=[HoleScore(**{**h, "par_played": pars[h["hole_number"]]}) for h in scanned["hole_scores"]],
            ), alice["id"])
        finally:
            await pool.close()

    saved = asyncio.run(persist_unlinked())
    detail = api.client.get(f"/api/rounds/{saved.id}", headers=alice["headers"]).json()
    assert (detail["course"], detail["tee_box"], detail["par"], detail["total_score"]) == (None, None, 36, 42)
    analytics = api.client.get(f"/api/stats/analytics/{alice['id']}", headers=alice["headers"]).json()
    assert analytics["handicap_trend"][0]["differential"] == 14.5
    dashboard = api.client.get(f"/api/stats/dashboard/{alice['id']}", headers=alice["headers"]).json()
    details = dashboard["whs"]["rows"][0]["nine_details"]
    assert (details["estimate_index"], details["expected"]) == (14, 8.5)
    assert (details["course_rating"], details["par"], details["nine_differential"]) == (None, 36, 6)


def test_a_scanned_nine_on_an_18_hole_course_counts_as_a_nine_with_the_nines_course_handicap(api):
    alice = api.user("alice@example.com")
    assert api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"],
                            json={"handicap": 14.0}).status_code == 200
    [course_id] = asyncio.run(_create_master_courses(api.url, [Course(
        name="Rated Links", total_holes=18,
        holes=[Hole(number=n, par=p, handicap=n) for n, p in PARS.items()],
        tees=[Tee(color="Blue", hole_yardages={n: 400 for n in PARS}, ratings=[
            TeeRating(hole_numbers=FULL_ROUND, course_rating=72.0, slope_rating=113),
            TeeRating(hole_numbers=FRONT_NINE, course_rating=36.0, slope_rating=113),
            TeeRating(hole_numbers=BACK_NINE, course_rating=37.0, slope_rating=113),
        ])],
    )]))
    scanned = extract_front_nine(api, alice, nine_holes=True, course_id=course_id)["round"]
    assert [h["hole_number"] for h in scanned["hole_scores"]] == list(FRONT_NINE)
    assert [(t["course_rating"], t["slope_rating"], t["course_handicap"]) for t in scanned["course"]["tees"]] == [
        (36.0, 113.0, 7)
    ]
    assert scanned["course"]["par"] == 36
    assert [sorted(map(int, t["hole_yardages"])) for t in scanned["course"]["tees"]] == [list(FRONT_NINE)]

    def save(**extra):
        return api.client.post("/api/scan/save", headers=alice["headers"], json={
            "course_id": course_id, "tee_box": "Blue", "date": "2026-10-04", **extra,
        })

    outside = save(hole_scores=[*as_saved(scanned["hole_scores"]), {"hole_number": 12, "strokes": 4}], nine="front")
    assert outside.status_code == 422, outside.text
    assert "front nine" in outside.json()["detail"]
    saved = save(hole_scores=as_saved(scanned["hole_scores"]), nine="front")

    assert saved.status_code == 200, saved.text
    detail = api.client.get(f"/api/rounds/{saved.json()['id']}", headers=alice["headers"]).json()
    blue = detail["course"]["tees"][0]
    assert (blue["course_handicap"], blue["front_nine_course_handicap"], blue["back_nine_course_handicap"]) == (14, 7, 8)
    assert (detail["intended_holes"], detail["course_handicap"], detail["net_score"]) == (list(FRONT_NINE), 7, 35)
    listed = api.client.get(f"/api/rounds/user/{alice['id']}", headers=alice["headers"]).json()
    assert [row["holes"] for row in listed] == [9]
    analytics = api.client.get(f"/api/stats/analytics/{alice['id']}", headers=alice["headers"]).json()
    assert (analytics["kpis"]["scoring_average_nine"], analytics["kpis"]["scoring_average"]) == (42.0, None)


def test_saving_a_nine_on_your_own_18_hole_course_leaves_its_ratings_alone(api):
    alice = api.user("alice@example.com")
    assert api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"],
                            json={"handicap": 14.0}).status_code == 200
    course_id = custom_course(api, alice)

    def tees():
        return api.client.get(f"/api/courses/{course_id}", headers=alice["headers"]).json()["tees"]

    before = tees()
    scanned = extract_front_nine(api, alice, nine_holes=True, course_id=course_id)["round"]
    assert [(t["course_rating"], t["slope_rating"], t["course_handicap"]) for t in scanned["course"]["tees"]] == [
        (35.6, 125, 7)
    ]
    saved = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": course_id, "tee_box": "Blue", "date": "2026-10-05", "nine": "front",
        "tee_course_rating": 71.2, "tee_slope_rating": 125,
        "course_holes": [{"hole_number": n, "par": PARS[n], "handicap": n} for n in FRONT_NINE],
        "hole_scores": [{"hole_number": n, "strokes": PARS[n] + 1} for n in FRONT_NINE],
    })

    assert saved.status_code == 200, saved.text
    assert tees() == before
    assert [(t["course_rating"], t["slope_rating"], t["ratings"]) for t in before] == [(71.2, 125, [])]
    assert (before[0]["front_nine_course_handicap"], before[0]["back_nine_course_handicap"]) == (7, 7)
    detail = api.client.get(f"/api/rounds/{saved.json()['id']}", headers=alice["headers"]).json()
    assert (detail["course_handicap"], detail["net_score"]) == (7, 38)


def test_a_nine_on_a_tee_rated_only_for_18_holes_counts_with_a_rating_derived_from_its_yardage(api):
    alice = api.user("alice@example.com")
    api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"handicap": 14.0}).raise_for_status()
    short_front = {n: 355 for n in range(1, 9)} | {9: 360}
    [course_id] = asyncio.run(_create_master_courses(api.url, [Course(
        name="Split Links", total_holes=18,
        holes=[Hole(number=n, par=p, handicap=n) for n, p in PARS.items()],
        tees=[Tee(color="Blue", hole_yardages=short_front | {n: 400 for n in BACK_NINE},
                  ratings=[TeeRating(hole_numbers=FULL_ROUND, course_rating=72.0, slope_rating=113)])],
    )]))
    get = lambda path: api.client.get(path, headers=alice["headers"]).json()
    before = get(f"/api/courses/{course_id}")["tees"]
    front_rating = 36.0 - 200 / 220

    blue, = before
    assert (blue["course_handicap"], blue["front_nine_course_handicap"], blue["back_nine_course_handicap"]) == (14, 6, 8)
    scanned = extract_front_nine(api, alice, nine_holes=True, course_id=course_id)["round"]
    [(rating, slope, strokes)] = [(t["course_rating"], t["slope_rating"], t["course_handicap"]) for t in scanned["course"]["tees"]]
    assert (rating, slope, strokes) == (pytest.approx(front_rating), 113, 6)
    saved = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": course_id, "tee_box": "Blue", "nine": "front", "date": "2026-10-05",
        "hole_scores": _card(NINE_PARS, [1, 1, 1, 1, 0, 0, 0, 0, 0], [2]),
        "all_tees": [{"color": t["color"], "course_rating": t["course_rating"], "slope_rating": t["slope_rating"],
                      "hole_yardages": t["hole_yardages"]} for t in scanned["course"]["tees"]],
    })
    assert saved.status_code == 200, saved.text

    def published(tees):
        return [(t["course_rating"], t["slope_rating"], t["rating_holes"], t["ratings"]) for t in tees]

    assert published(get(f"/api/courses/{course_id}")["tees"]) == published(before)
    detail = get(f"/api/rounds/{saved.json()['id']}")
    assert (detail["total_score"], detail["course_handicap"], detail["net_score"]) == (40, 6, 34)
    row, = get(f"/api/stats/dashboard/{alice['id']}")["whs"]["rows"]
    assert (row["differential"], row["score"], row["course_rating"]) == (13.4, None, None)
    assert row["nine_details"] == {
        "score": 40, "par": 36, "course_rating": pytest.approx(front_rating), "slope_rating": 113,
        "nine_differential": pytest.approx(40 - front_rating), "estimate_index": 14.0, "expected": 8.5,
    }


BACK_NINE_STROKES = {n: PARS[n] + 1 for n in BACK_NINE}


def printed_nine_card(holes) -> str:
    return "\n".join([
        card_row("Hole", [*holes, "Total"]), "|---|" + "---|" * 10,
        card_row("Par", [*(PARS[n] for n in BACK_NINE), 36]), card_row("Blue", [400] * 9 + [3600]),
        card_row("Tucker", [*BACK_NINE_STROKES.values(), 45]),
    ])


def scan_printed_nine(api, golfer, holes=BACK_NINE, course_id: str | None = None) -> dict:
    response = scan_ocr_text(api, golfer, "my name is Tucker. no putts recorded. 9 holes played",
                             card=printed_nine_card(holes), course_id=course_id)
    assert response.status_code == 200, response.text
    return response.json()["round"]


def rated_links(api) -> str:
    [course_id] = asyncio.run(_create_master_courses(api.url, [Course(
        name="Rated Links", total_holes=18,
        holes=[Hole(number=n, par=p, handicap=n) for n, p in PARS.items()],
        tees=[Tee(color="Blue", hole_yardages={n: 300 + n for n in PARS}, ratings=[
            TeeRating(hole_numbers=FULL_ROUND, course_rating=72.0, slope_rating=113),
            TeeRating(hole_numbers=FRONT_NINE, course_rating=36.0, slope_rating=113),
            TeeRating(hole_numbers=BACK_NINE, course_rating=37.0, slope_rating=113),
        ])],
    )]))
    return course_id


def count_courses(api) -> int:
    async def count():
        conn = await asyncpg.connect(api.url)
        try:
            return await conn.fetchval("SELECT count(*) FROM courses.courses")
        finally:
            await conn.close()

    return asyncio.run(count())


def test_a_back_nine_card_returns_holes_10_to_18_and_saves_on_a_known_18_hole_course(api):
    alice = api.user("alice@example.com")
    api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"handicap": 14.0}).raise_for_status()
    course_id = rated_links(api)

    front = scan_printed_nine(api, alice, holes=FRONT_NINE)
    unknown = scan_printed_nine(api, alice)
    known = scan_printed_nine(api, alice, course_id=course_id)

    assert strokes_by_hole(front["hole_scores"]) == dict(zip(FRONT_NINE, BACK_NINE_STROKES.values()))
    assert strokes_by_hole(unknown["hole_scores"]) == BACK_NINE_STROKES
    assert [(h["number"], h["par"]) for h in unknown["course"]["holes"]] == [(n, PARS[n]) for n in BACK_NINE]
    assert unknown["course"]["tees"][0]["hole_yardages"] == {str(n): 400 for n in BACK_NINE}
    assert strokes_by_hole(known["hole_scores"]) == BACK_NINE_STROKES
    assert [(t["course_rating"], t["course_handicap"], t["hole_yardages"]) for t in known["course"]["tees"]] == [
        (37.0, 8, {str(n): 300 + n for n in BACK_NINE})
    ]

    saved = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": course_id, "tee_box": "Blue", "date": "2026-10-06", "nine": "back",
        "hole_scores": as_saved(known["hole_scores"]),
    })

    assert saved.status_code == 200, saved.text
    detail = api.client.get(f"/api/rounds/{saved.json()['id']}", headers=alice["headers"]).json()
    assert (detail["intended_holes"], detail["total_score"], detail["par"]) == (list(BACK_NINE), 45, 36)
    assert [h["hole_number"] for h in detail["hole_scores"]] == list(BACK_NINE)
    assert (detail["course_handicap"], detail["net_score"]) == (8, 37)
    listed = api.client.get(f"/api/rounds/user/{alice['id']}", headers=alice["headers"]).json()
    assert [row["holes"] for row in listed] == [9]


def test_a_back_nine_on_an_unknown_course_makes_the_golfers_own_eighteen_with_only_that_nine_known(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"handicap": 14.0}).raise_for_status()
    scanned = scan_printed_nine(api, alice)
    front_nobody_reviewed = [{"hole_number": n, "par": 4} for n in FRONT_NINE]

    saved = save_scan(api, alice, scanned, course_name="Back Links", course_holes=[
        *front_nobody_reviewed, *({"hole_number": h["number"], "par": h["par"]} for h in scanned["course"]["holes"]),
    ], all_tees=[{"color": "Blue", "hole_yardages": {str(n): 400 for n in FULL_ROUND}}])

    assert saved.status_code == 200, saved.text
    detail = read(api, alice, f"rounds/{saved.json()['id']}")
    course = read(api, alice, f"courses/{detail['course']['id']}")
    assert (course["name"], course["user_id"], course["total_holes"]) == ("Back Links", alice["id"], 18)
    assert (course["par"], course["front_nine_par"], course["back_nine_par"]) == (None, None, 36)
    assert layout_of(course) == {n: (PARS[n], None) for n in BACK_NINE}
    assert yards_of(course) == {"Blue": {n: 400 for n in BACK_NINE}}
    assert (detail["course_name_played"], detail["tee_box"]) == (None, "Blue")
    assert (detail["intended_holes"], detail["total_score"], detail["par"]) == (list(BACK_NINE), 45, 36)
    assert {h["hole_number"]: (h["par"], h["yardage"]) for h in detail["hole_scores"]} == {
        n: (PARS[n], 400) for n in BACK_NINE
    }
    assert [(row["holes"], row["course_name"], row["tee_box"]) for row in read(api, alice, f"rounds/user/{alice['id']}")] == [
        (9, "Back Links", "Blue")
    ]
    listed = lambda golfer: [(c["name"], c["total_holes"]) for c in read(api, golfer, f"courses?user_id={golfer['id']}")]
    assert (listed(alice), listed(bob)) == ([("Back Links", 18)], [])
    analytics = read(api, alice, f"stats/analytics/{alice['id']}")
    assert analytics["handicap_trend"][0]["differential"] == 17.5


def save_named(api, golfer, holes, *, name="Nine Links", pars=PARS, date="2026-10-20", **fields):
    return api.client.post("/api/scan/save", headers=golfer["headers"], json={
        "course_name": name, "tee_box": "Blue", "date": date,
        "hole_scores": [{"hole_number": n, "strokes": pars[n] + 1} for n in holes],
        "course_holes": [{"hole_number": n, "par": pars[n], "handicap": n} for n in holes],
        "tee_yardages": {str(n): 400 for n in holes},
    } | fields)


def online_course(monkeypatch, holes: int, *, unread_back=(), error: Exception | None = None) -> list:
    listed = [{"par": PARS.get(n, 4), "yardage": 400} for n in range(1, holes + 1)]
    asked = []
    for hole in listed[9:]:
        for fact in unread_back:
            hole[fact] = None

    async def details(self, external_course_id):
        asked.append(external_course_id)
        if error is not None:
            raise error
        return self._parse_course_tees({"course": {"tees": {"male": [{"tee_name": "Blue", "holes": listed}]}}})

    monkeypatch.setattr(GolfCourseAPIService, "get_course_details", details)
    return asked


@pytest.mark.parametrize("unread_back", [(), ("par",), ("yardage",), ("par", "yardage")])
def test_a_front_nine_at_an_online_eighteen_never_makes_a_shared_nine_hole_course(api, monkeypatch, unread_back):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    online_course(monkeypatch, 18, unread_back=unread_back)

    nine = save_named(api, alice, FRONT_NINE, name="Online Links", nine="front", external_course_id="ext-18")
    eighteen = save_named(api, bob, FULL_ROUND, name="Online Links", external_course_id="ext-18")

    assert (nine.status_code, eighteen.status_code) == (200, 200), (nine.text, eighteen.text)
    hers, his = (
        api.client.get(f"/api/rounds/{saved.json()['id']}", headers=golfer["headers"]).json()["course"]
        for golfer, saved in ((alice, nine), (bob, eighteen))
    )
    assert (hers["user_id"], hers["total_holes"]) == (alice["id"], 18)
    assert (his["user_id"], his["total_holes"]) == (bob["id"] if unread_back else None, 18)


def test_a_nine_at_an_online_nine_hole_course_still_makes_the_shared_course(api, monkeypatch):
    alice = api.user("alice@example.com")
    online_course(monkeypatch, 9)

    saved = save_named(api, alice, FRONT_NINE, name="Online Nine", nine="front", external_course_id="ext-9")

    assert saved.status_code == 200, saved.text
    course = api.client.get(f"/api/rounds/{saved.json()['id']}", headers=alice["headers"]).json()["course"]
    assert (course["user_id"], course["total_holes"]) == (None, 9)


def nine_links(api, golfer) -> tuple[str, str]:
    course_id = nine_hole_course(api, golfer)
    earlier = api.client.post("/api/scan/save", headers=golfer["headers"], json={
        "course_id": course_id, "tee_box": "Blue", "date": "2026-10-10",
        "hole_scores": [{"hole_number": n, "strokes": p + 1} for n, p in NINE_PARS.items()],
    })
    assert earlier.status_code == 200, earlier.text
    return course_id, earlier.json()["id"]


@pytest.mark.parametrize("linked", [False, True])
def test_an_eighteen_at_a_course_first_saved_as_a_nine_grows_the_course(api, linked):
    alice = api.user("alice@example.com")
    api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"handicap": 14.0}).raise_for_status()
    pars = PARS | NINE_PARS
    course_id, earlier = nine_links(api, alice)

    def round_at(round_id: str) -> dict:
        return api.client.get(f"/api/rounds/{round_id}", headers=alice["headers"]).json()

    before = round_at(earlier)
    link = {"course_id": course_id} if linked else {}
    saved = save_named(api, alice, FULL_ROUND, pars=pars, tee_slope_rating=120, tee_course_rating=71.0, **link)

    assert saved.status_code == 200, saved.text
    eighteen, after = round_at(saved.json()["id"]), round_at(earlier)
    course = eighteen["course"]
    assert (course["id"], course["total_holes"], course["par"]) == (course_id, 18, sum(pars.values()))
    assert [(h["number"], h["par"], h["handicap"]) for h in course["holes"]] == [(n, pars[n], n) for n in FULL_ROUND]
    [blue] = course["tees"]
    assert (blue["course_rating"], blue["slope_rating"], blue["total_yardage"]) == (71.0, 120, 7200)
    assert (eighteen["intended_holes"], eighteen["total_score"]) == (list(FULL_ROUND), sum(pars.values()) + 18)
    assert after["intended_holes"] == list(FRONT_NINE)
    kept = ("total_score", "par", "to_par", "course_handicap", "net_score")
    assert before["course_handicap"] is not None
    assert {key: after[key] for key in kept} == {key: before[key] for key in kept}
    listed = api.client.get(f"/api/rounds/user/{alice['id']}", headers=alice["headers"]).json()
    assert [row["holes"] for row in listed] == [18, 9]


def test_a_back_nine_at_a_course_first_saved_as_a_nine_fills_in_the_other_nine(api):
    alice = api.user("alice@example.com")
    course_id, earlier = nine_links(api, alice)

    saved = save_named(api, alice, BACK_NINE, nine="back")

    assert saved.status_code == 200, saved.text
    detail = api.client.get(f"/api/rounds/{saved.json()['id']}", headers=alice["headers"]).json()
    assert (detail["course"]["id"], detail["course"]["total_holes"]) == (course_id, 18)
    assert (detail["intended_holes"], detail["par"]) == (list(BACK_NINE), sum(PARS[n] for n in BACK_NINE))
    first = api.client.get(f"/api/rounds/{earlier}", headers=alice["headers"]).json()
    assert first["intended_holes"] == list(FRONT_NINE)


def test_a_nine_hole_course_does_not_grow_into_a_different_course(api):
    alice = api.user("alice@example.com")
    course_id, _ = nine_links(api, alice)
    pars = PARS | NINE_PARS
    other = pars | {1: 3 if pars[1] != 3 else 4}

    different = save_named(api, alice, FULL_ROUND, pars=other)
    unknown = save_named(api, alice, FULL_ROUND, pars=pars, course_holes=[
        {"hole_number": n, "par": None if n == 12 else pars[n]} for n in FULL_ROUND
    ])

    assert different.status_code == 422, different.text
    assert different.json()["detail"] == (
        "You already have a 9-hole course named 'Nine Links' with different pars. "
        "Check the pars, or give this course another name."
    )
    assert unknown.status_code == 422, unknown.text
    assert unknown.json()["detail"] == (
        "'Nine Links' is saved as a 9-hole course. Add the par for holes 12 to save this round there."
    )
    back = save_named(api, alice, BACK_NINE, nine="back", course_id=course_id)
    assert back.status_code == 422, back.text
    assert back.json()["detail"] == (
        "'Nine Links' is a 9-hole course, so its holes are 1-9. Pick the course again, then save."
    )
    course = api.client.get(f"/api/courses/{course_id}", headers=alice["headers"]).json()
    assert (course["total_holes"], len(course["holes"])) == (9, 9)


INDEXES = {n: 2 * n - 1 if n <= 9 else 2 * (n - 9) for n in FULL_ROUND}
BLUE_YARDS = {n: 300 + 5 * n for n in FULL_ROUND}
BLUE_TEE = {"Blue": BLUE_YARDS}
OTHER_NINE = [pytest.param(FRONT_NINE, BACK_NINE, id="front known"), pytest.param(BACK_NINE, FRONT_NINE, id="back known")]


def half_known_course(api, golfer, known, *, tees=BLUE_TEE, **fields) -> str:
    [course_id] = asyncio.run(_create_master_courses(api.url, [Course(
        name="Oak Links", total_holes=18,
        holes=[Hole(number=n, par=PARS[n], handicap=INDEXES[n]) for n in known],
        tees=[Tee(color=color, hole_yardages={n: yards[n] for n in known if n in yards}) for color, yards in tees.items()],
    ).model_copy(update=fields)], owner=golfer["id"] if golfer else None))
    return course_id


def scan_card(api, golfer, holes, *, pars=PARS, indexes=INDEXES, tees=BLUE_TEE, course_id=None, nine=True):
    card = "\n".join([
        card_row("Hole", holes), "|---|" + "---|" * len(holes), card_row("Handicap", [indexes[n] for n in holes]),
        card_row("Par", [pars[n] for n in holes]),
        *(card_row(color, [yards[n] for n in holes]) for color, yards in tees.items()),
        card_row("Tucker", [PARS[n] + 1 for n in holes]),
    ])
    played = ". 9 holes played" if nine and len(holes) == 9 else ""
    response = scan_ocr_text(api, golfer, f"my name is Tucker. no putts recorded{played}", card=card, course_id=course_id)
    assert response.status_code == 200, response.text
    return response.json()["round"]


def save_scan(api, golfer, scanned, *, date="2026-11-02", **fields):
    holes = [h["hole_number"] for h in scanned["hole_scores"]]
    nine = {FRONT_NINE: {"nine": "front"}, BACK_NINE: {"nine": "back"}}.get(tuple(holes), {})
    return api.client.post("/api/scan/save", headers=golfer["headers"], json={
        "tee_box": "Blue", "date": date, "hole_scores": as_saved(scanned["hole_scores"]),
        "course_holes": [{"hole_number": h["number"], "par": h["par"], "handicap": h["handicap"]}
                         for h in scanned["course"]["holes"]],
        "all_tees": [{key: t[key] for key in ("color", "hole_yardages", "course_rating", "slope_rating")}
                     for t in scanned["course"]["tees"]],
    } | nine | fields)


def played_at(api, golfer, course_id, holes) -> str:
    saved = api.client.post("/api/scan/save", headers=golfer["headers"], json={
        "course_id": course_id, "tee_box": "Blue", "date": "2026-11-01", "nine": "front" if 1 in holes else "back",
        "hole_scores": [{"hole_number": n, "strokes": PARS[n] + 1} for n in holes],
    })
    assert saved.status_code == 200, saved.text
    return saved.json()["id"]


def read(api, golfer, path) -> dict:
    response = api.client.get(f"/api/{path}", headers=golfer["headers"])
    assert response.status_code == 200, response.text
    return response.json()


def layout_of(course: dict) -> dict:
    return {h["number"]: (h["par"], h["handicap"]) for h in course["holes"]}


def yards_of(course: dict) -> dict:
    return {t["color"]: {int(n): yards for n, yards in t["hole_yardages"].items()} for t in course["tees"]}


def own_facts(round_: dict) -> dict:
    played = {nine: facts for nine, facts in round_["nines"].items() if facts["to_par"] is not None}
    return {key: value for key, value in round_.items() if key != "course"} | {"nines": played}


@pytest.mark.parametrize("picked", ["before", "after"])
@pytest.mark.parametrize("known, other", OTHER_NINE)
def test_scanning_the_other_nine_completes_the_course_and_leaves_the_earlier_round_alone(api, known, other, picked):
    alice = api.user("alice@example.com")
    api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"handicap": 14.0}).raise_for_status()
    first_differential = lambda: read(api, alice, f"stats/analytics/{alice['id']}")["handicap_trend"][0]["differential"]
    course_id = half_known_course(api, alice, known)
    earlier = played_at(api, alice, course_id, known)
    before, differential = read(api, alice, f"rounds/{earlier}"), first_differential()

    scanned = scan_card(api, alice, other, course_id=course_id if picked == "before" else None)
    saved = save_scan(api, alice, scanned, course_id=course_id)

    assert saved.status_code == 200, saved.text
    course = read(api, alice, f"courses/{course_id}")
    assert layout_of(course) == {n: (PARS[n], INDEXES[n]) for n in FULL_ROUND}
    assert yards_of(course) == {"Blue": BLUE_YARDS}
    assert (course["total_holes"], course["par"], course["tees"][0]["total_yardage"]) == (18, 72, sum(BLUE_YARDS.values()))
    assert own_facts(read(api, alice, f"rounds/{earlier}")) == own_facts(before)
    assert first_differential() == differential is not None
    detail = read(api, alice, f"rounds/{saved.json()['id']}")
    assert (detail["course"]["id"], detail["tee_box"], detail["total_score"], detail["par"]) == (course_id, "Blue", 45, 36)
    assert count_courses(api) == 1


def test_a_full_card_adds_the_yardages_and_tees_a_picked_course_never_had_and_keeps_its_pars(api):
    alice = api.user("alice@example.com")
    course_id = half_known_course(api, alice, BACK_NINE, tees={})
    disagrees = PARS | {12: 5}

    scanned = scan_card(api, alice, FULL_ROUND, pars=disagrees, course_id=course_id)
    saved = save_scan(api, alice, scanned, course_id=course_id)

    assert scanned["course"]["par"] == 72
    assert saved.status_code == 200, saved.text
    course = read(api, alice, f"courses/{course_id}")
    assert layout_of(course) == {n: (PARS[n], INDEXES[n]) for n in FULL_ROUND}
    assert yards_of(course) == {"BLUE": BLUE_YARDS}
    detail = read(api, alice, f"rounds/{saved.json()['id']}")
    assert (detail["tee_box"], detail["par"], detail["total_score"]) == ("BLUE", 72, 90)


def test_each_missing_fact_is_filled_alone_and_never_with_one_the_course_already_uses(api):
    alice = api.user("alice@example.com")
    holes = [Hole(number=n, par=None if n == 4 else PARS[n], handicap=None if n in (5, 6) else INDEXES[n]) for n in FULL_ROUND]
    yards = {n: y for n, y in BLUE_YARDS.items() if n != 7}
    course_id = half_known_course(api, alice, FULL_ROUND, holes=holes, tees={"Blue": yards})
    card = {"pars": PARS | {1: 5}, "indexes": INDEXES | {6: INDEXES[1], 1: INDEXES[6]},
            "tees": {"Blue": BLUE_YARDS | {8: 499}}}

    scanned = scan_card(api, alice, FULL_ROUND, course_id=course_id, **card)
    saved = save_scan(api, alice, scanned, course_id=course_id)

    expected = {n: (PARS[n], None if n == 6 else INDEXES[n]) for n in FULL_ROUND}
    assert saved.status_code == 200, saved.text
    assert (layout_of(scanned["course"]), yards_of(scanned["course"])) == (expected, {"Blue": BLUE_YARDS})
    course = read(api, alice, f"courses/{course_id}")
    assert (layout_of(course), yards_of(course)) == (expected, {"Blue": BLUE_YARDS})


@pytest.mark.parametrize("known, other", OTHER_NINE)
def test_an_eighteen_with_a_rating_completes_the_course_and_gives_each_nine_its_share(api, known, other):
    alice = api.user("alice@example.com")
    api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"handicap": 14.0}).raise_for_status()
    course_id = half_known_course(api, alice, known, tees={"Blue": dict.fromkeys(FULL_ROUND, 400)})
    earlier = played_at(api, alice, course_id, known)
    before = read(api, alice, f"rounds/{earlier}")
    assert (before["course_handicap"], before["net_score"]) == (None, None)

    scanned = scan_card(api, alice, FULL_ROUND, course_id=course_id, tees={"Blue": dict.fromkeys(FULL_ROUND, 400)})
    rated = [{"color": "Blue", "hole_yardages": scanned["course"]["tees"][0]["hole_yardages"],
              "course_rating": 72.0, "slope_rating": 113}]
    saved = save_scan(api, alice, scanned, course_id=course_id, all_tees=rated)

    assert saved.status_code == 200, saved.text
    eighteen, nine = (read(api, alice, f"rounds/{round_id}") for round_id in (saved.json()["id"], earlier))
    assert (eighteen["par"], eighteen["course_handicap"], eighteen["net_score"]) == (72, 14, 76)
    assert (nine["course_handicap"], nine["net_score"]) == (7, 38)
    kept = ("total_score", "par", "to_par", "intended_holes", "hole_scores", "tee_box")
    assert {key: nine[key] for key in kept} == {key: before[key] for key in kept}


NINE_NAMES = {FRONT_NINE: "front", BACK_NINE: "back"}
EITHER_NINE = pytest.mark.parametrize("nine", [FRONT_NINE, BACK_NINE], ids=["front", "back"])


def first_nine(api, golfer, holes, *, name="Oak Links", date="2026-11-01", **fields) -> dict:
    saved = save_named(api, golfer, holes, name=name, date=date, nine=NINE_NAMES[holes], **{
        "course_holes": [{"hole_number": n, "par": PARS[n], "handicap": INDEXES[n]} for n in holes],
        "tee_yardages": {str(n): BLUE_YARDS[n] for n in holes},
    } | fields)
    assert saved.status_code == 200, saved.text
    return read(api, golfer, f"rounds/{saved.json()['id']}")


@pytest.mark.parametrize("first, second", OTHER_NINE)
def test_either_nine_then_the_other_by_name_end_in_one_complete_course(api, first, second):
    alice = api.user("alice@example.com")
    earlier = first_nine(api, alice, first)

    later = save_scan(api, alice, scan_card(api, alice, second), course_name="oak links")

    assert later.status_code == 200, later.text
    course = read(api, alice, f"courses/{earlier['course']['id']}")
    assert (course["total_holes"], course["par"]) == (18, 72)
    assert layout_of(course) == {n: (PARS[n], INDEXES[n]) for n in FULL_ROUND}
    assert yards_of(course) == {"Blue": BLUE_YARDS}
    assert read(api, alice, f"rounds/{later.json()['id']}")["course"]["id"] == course["id"]
    assert own_facts(read(api, alice, f"rounds/{earlier['id']}")) == own_facts(earlier)
    assert count_courses(api) == 1


@pytest.mark.parametrize("pick", [{}, {"external_course_id": "ext-18"}], ids=["typed", "online search"])
@pytest.mark.parametrize("unread", [(12,), BACK_NINE], ids=["one par", "every par"])
@pytest.mark.parametrize("nine_hole_course_there", [False, True])
def test_a_back_nine_with_unread_pars_saves_without_a_course(api, nine_hole_course_there, unread, pick):
    alice = api.user("alice@example.com")
    existing = nine_hole_course(api, alice) if nine_hole_course_there else None
    before = existing and read(api, alice, f"courses/{existing}")

    detail = first_nine(api, alice, BACK_NINE, name="Nine Links", course_holes=[
        {"hole_number": n, "par": None if n in unread else PARS[n]} for n in BACK_NINE
    ], **pick)

    assert (detail["course"], detail["course_name_played"], detail["tee_box"]) == (None, "Nine Links", None)
    assert detail["total_score"] == 45
    assert {h["hole_number"]: h["par"] for h in detail["hole_scores"]} == {
        n: None if n in unread else PARS[n] for n in BACK_NINE
    }
    assert count_courses(api) == nine_hole_course_there
    assert before is None or read(api, alice, f"courses/{existing}") == before


@pytest.mark.parametrize("unread", [(4,), FRONT_NINE], ids=["one par", "every par"])
@pytest.mark.parametrize("sent, pick", [
    (18, {}), (None, {}), (18, {"external_course_id": "ext-18"}), (9, {"external_course_id": "ext-18"}),
], ids=["typed 18", "typed", "online 18", "online 9"])
def test_a_front_nine_with_unread_pars_at_an_eighteen_saves_without_a_course(api, monkeypatch, sent, pick, unread):
    alice = api.user("alice@example.com")
    online_course(monkeypatch, 18)

    detail = first_nine(api, alice, FRONT_NINE, course_total_holes=sent, course_holes=[
        {"hole_number": n, "par": None if n in unread else PARS[n]} for n in FRONT_NINE
    ], **pick)

    assert (detail["course"], detail["course_name_played"], detail["tee_box"]) == (None, "Oak Links", None)
    assert (detail["intended_holes"], detail["total_score"]) == (list(FRONT_NINE), 45)
    assert {h["hole_number"]: h["par"] for h in detail["hole_scores"]} == {
        n: None if n in unread else PARS[n] for n in FRONT_NINE
    }
    assert count_courses(api) == 0


@EITHER_NINE
@pytest.mark.parametrize("unread", [(5, 14), FULL_ROUND], ids=["one yardage", "every yardage"])
def test_a_nine_with_unread_yardages_makes_the_course_without_that_tee_and_an_eighteen_adds_it(api, unread, nine):
    alice = api.user("alice@example.com")
    white = {n: yards - 10 for n, yards in BLUE_YARDS.items()}
    partly_read = {str(n): white[n] for n in nine if n not in unread}

    half = first_nine(api, alice, nine, tee_box="Blue/White", tee_yardages=None, all_tees=[
        {"color": "Blue", "hole_yardages": {str(n): BLUE_YARDS[n] for n in nine}},
        {"color": "Blue/White", "hole_yardages": partly_read},
    ])

    assert yards_of(half["course"]) == {"Blue": {n: BLUE_YARDS[n] for n in nine}}
    assert (half["tee_box"], {h["yardage"] for h in half["hole_scores"]}) == ("Blue/White", {None})

    only_tee = first_nine(api, alice, nine, name="Elm Links", tee_yardages={
        str(n): BLUE_YARDS[n] for n in nine if n not in unread
    })
    assert (only_tee["course"]["tees"], only_tee["tee_box"], only_tee["par"]) == ([], "Blue", 36)

    full = scan_card(api, alice, FULL_ROUND, tees={"Blue": BLUE_YARDS, "Blue/White": white})
    assert save_scan(api, alice, full, course_name="Oak Links").status_code == 200
    assert save_scan(api, alice, full, course_name="Elm Links").status_code == 200

    assert yards_of(read(api, alice, f"courses/{half['course']['id']}")) == {"Blue": BLUE_YARDS, "BLUE/WHITE": white}
    later = lambda round_: {h["hole_number"]: h["yardage"] for h in read(api, alice, f"rounds/{round_['id']}")["hole_scores"]}
    assert later(half) == {n: white[n] for n in nine}
    assert later(only_tee) == {n: BLUE_YARDS[n] for n in nine}


@EITHER_NINE
@pytest.mark.parametrize("shared_since", [False, True])
def test_a_nine_from_the_online_search_is_private_and_a_later_eighteen_completes_it(api, monkeypatch, shared_since, nine):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    online_course(monkeypatch, 18)
    pick = {"name": "Online Links", "external_course_id": "ext-18"}

    half = save_named(api, alice, nine, nine=NINE_NAMES[nine], **pick)

    assert half.status_code == 200, half.text
    course = read(api, alice, f"rounds/{half.json()['id']}")["course"]
    assert (course["user_id"], course["total_holes"], course[f"{NINE_NAMES[nine]}_nine_par"]) == (alice["id"], 18, 36)
    if shared_since:
        assert save_named(api, bob, FULL_ROUND, **pick).status_code == 200
        [(name, owner)] = [(c["name"], read(api, bob, f"courses/{c['id']}")["user_id"])
                           for c in read(api, bob, f"courses?user_id={bob['id']}")]
        assert (name, owner) == ("Online Links", None)

    eighteen = save_named(api, alice, FULL_ROUND, date="2026-10-21", **pick)

    assert eighteen.status_code == 200, eighteen.text
    whole = read(api, alice, f"rounds/{eighteen.json()['id']}")["course"]
    assert (whole["id"], whole["user_id"], whole["par"]) == (course["id"], alice["id"], 72)
    assert whole["tees"][0]["total_yardage"] == 7200
    assert count_courses(api) == 1 + shared_since


@pytest.mark.parametrize("known, holes", [(BACK_NINE, BACK_NINE), (FRONT_NINE, FRONT_NINE), (BACK_NINE, FULL_ROUND)])
def test_an_online_pick_with_other_pars_never_touches_the_golfers_half_known_course_of_that_name(
    api, monkeypatch, known, holes
):
    alice = api.user("alice@example.com")
    online_course(monkeypatch, 18)
    changed = {known[0]: 5}
    mine = first_nine(api, alice, known, course_holes=[
        {"hole_number": n, "par": (PARS | changed)[n]} for n in known
    ])["course"]["id"]
    before = read(api, alice, f"courses/{mine}")

    saved = save_named(api, alice, holes, name="Oak Links", external_course_id="ext-18",
                       **({"nine": NINE_NAMES[holes]} if holes in NINE_NAMES else {}))

    assert saved.status_code == 200, saved.text
    course = read(api, alice, f"rounds/{saved.json()['id']}")["course"]
    assert course is None if holes in NINE_NAMES else (course["user_id"], course["par"]) == (None, 72)
    assert read(api, alice, f"courses/{mine}") == before


@pytest.mark.parametrize("known", [FRONT_NINE, FULL_ROUND], ids=["nine", "eighteen"])
def test_one_misread_par_never_unlinks_an_online_front_nine_from_the_golfers_own_complete_course(api, monkeypatch, known):
    alice = api.user("alice@example.com")
    online_course(monkeypatch, 18)
    course_id = half_known_course(api, alice, known, total_holes=len(known))
    before = read(api, alice, f"courses/{course_id}")

    detail = first_nine(api, alice, FRONT_NINE, external_course_id="ext-18", course_holes=[
        {"hole_number": n, "par": PARS[n] + 1 if n == 4 else PARS[n]} for n in FRONT_NINE
    ])

    assert detail["course"] and detail["course"]["id"] == course_id
    assert read(api, alice, f"courses/{course_id}") == before


def test_a_back_nine_from_the_online_search_grows_the_golfers_own_nine_hole_course(api, monkeypatch):
    alice = api.user("alice@example.com")
    online_course(monkeypatch, 18)
    course_id, _earlier = nine_links(api, alice)

    detail = first_nine(api, alice, BACK_NINE, name="Nine Links", external_course_id="ext-18")

    assert (detail["course"]["id"], detail["course"]["total_holes"], detail["par"]) == (course_id, 18, 36)
    assert count_courses(api) == 1


@pytest.mark.parametrize("sent, size", [(18, 18), (None, 18), (9, 9)])
def test_a_front_nine_at_a_new_course_makes_the_golfers_own_course_of_the_size_sent(api, sent, size):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")

    front = first_nine(api, alice, FRONT_NINE, course_total_holes=sent, tee_yardages=BLUE_YARDS, course_holes=[
        {"hole_number": n, "par": PARS[n], "handicap": INDEXES[n]} for n in FULL_ROUND
    ])

    course = read(api, alice, f"courses/{front['course']['id']}")
    assert (course["user_id"], course["total_holes"], course["par"]) == (alice["id"], size, 36 if size == 9 else None)
    assert (course["front_nine_par"], course["back_nine_par"]) == (36, None)
    assert layout_of(course) == {n: (PARS[n], INDEXES[n]) for n in FRONT_NINE}
    assert yards_of(course) == {"Blue": {n: BLUE_YARDS[n] for n in FRONT_NINE}}
    assert (front["intended_holes"], front["total_score"], front["par"], front["tee_box"]) == (list(FRONT_NINE), 45, 36, "Blue")
    assert {h["hole_number"]: h["yardage"] for h in front["hole_scores"]} == {n: BLUE_YARDS[n] for n in FRONT_NINE}
    listed = lambda golfer: [(c["name"], c["total_holes"]) for c in read(api, golfer, f"courses?user_id={golfer['id']}")]
    assert (listed(alice), listed(bob)) == ([("Oak Links", size)], [])


@pytest.mark.parametrize("sent", [18, None])
def test_a_back_nine_picked_from_the_list_completes_an_eighteen_made_from_a_front_nine(api, sent):
    alice = api.user("alice@example.com")
    api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"handicap": 14.0}).raise_for_status()
    differential = lambda: read(api, alice, f"stats/analytics/{alice['id']}")["handicap_trend"][0]["differential"]
    front = first_nine(api, alice, FRONT_NINE, course_total_holes=sent)
    course_id, before = front["course"]["id"], differential()

    saved = save_scan(api, alice, scan_card(api, alice, BACK_NINE, course_id=course_id), course_id=course_id)

    assert saved.status_code == 200, saved.text
    back, course = read(api, alice, f"rounds/{saved.json()['id']}"), read(api, alice, f"courses/{course_id}")
    assert (back["course"]["id"], back["intended_holes"], back["par"]) == (course_id, list(BACK_NINE), 36)
    assert (course["total_holes"], course["par"], yards_of(course)) == (18, 72, {"Blue": BLUE_YARDS})
    assert layout_of(course) == {n: (PARS[n], INDEXES[n]) for n in FULL_ROUND}
    assert own_facts(read(api, alice, f"rounds/{front['id']}")) == own_facts(front)
    assert differential() == before is not None
    assert count_courses(api) == 1


@pytest.mark.parametrize("online, sent, size, shared", [
    (18, None, 18, False), (18, 9, 18, False), (18, 18, 18, False),
    (9, None, 9, True), (9, 9, 9, True), (9, 18, 18, False),
    (27, None, 18, False), (27, 9, 9, False),
    (CourseProviderUnavailable("down"), None, 18, False), (CourseProviderUnavailable("down"), 9, 9, False),
    (CourseProviderNotFound("ext-1"), None, 18, False), (CourseProviderNotFound("ext-1"), 9, 9, False),
], ids=str)
def test_the_online_hole_count_beats_a_golfers_nine_but_not_a_card_that_shows_eighteen(
    api, monkeypatch, online, sent, size, shared
):
    alice = api.user("alice@example.com")
    known = isinstance(online, int)
    asked = online_course(monkeypatch, online if known else 18, error=None if known else online)

    saved = save_named(api, alice, FRONT_NINE, nine="front", external_course_id="ext-1", course_total_holes=sent)

    assert saved.status_code == 200, saved.text
    course = read(api, alice, f"rounds/{saved.json()['id']}")["course"]
    assert (course["total_holes"], course["user_id"]) == (size, None if shared else alice["id"])
    assert layout_of(course) == {n: (PARS[n], n) for n in FRONT_NINE}
    assert asked == ([] if sent == 18 else ["ext-1"])


@pytest.mark.parametrize("pick", [{}, {"external_course_id": "ext-1"}], ids=["typed", "online search"])
def test_a_real_nine_hole_course_still_needs_every_par(api, monkeypatch, pick):
    alice = api.user("alice@example.com")
    online_course(monkeypatch, 9)

    refused = save_named(api, alice, FRONT_NINE, nine="front", course_total_holes=9, course_holes=[
        {"hole_number": n, "par": None if n == 4 else PARS[n]} for n in FRONT_NINE
    ], **pick)

    assert (refused.status_code, refused.json()["detail"]) == (
        422, "Course data is incomplete. Missing par for holes 4."
    )
    assert (count_courses(api), read(api, alice, f"rounds/user/{alice['id']}")) == (0, [])


@pytest.mark.parametrize("pick", [{}, {"external_course_id": "ext-1"}], ids=["typed", "online search"])
@pytest.mark.parametrize("online, sent", [(18, 18), (18, None), (9, 9)])
@pytest.mark.parametrize("known", [FRONT_NINE, FULL_ROUND], ids=["nine", "eighteen"])
def test_a_front_nine_never_changes_the_size_of_a_course_the_golfer_already_has(api, monkeypatch, known, online, sent, pick):
    alice = api.user("alice@example.com")
    online_course(monkeypatch, online)
    course_id = half_known_course(api, alice, known, total_holes=len(known))
    before = read(api, alice, f"courses/{course_id}")

    detail = first_nine(api, alice, FRONT_NINE, course_total_holes=sent, **pick)

    assert (detail["course"]["id"], detail["intended_holes"], detail["par"]) == (course_id, list(FRONT_NINE), 36)
    assert read(api, alice, f"courses/{course_id}") == before
    assert count_courses(api) == 1


@pytest.mark.parametrize("holes, shared", [(BACK_NINE, False), (FULL_ROUND, True)])
def test_a_back_nine_or_an_eighteen_is_at_an_eighteen_whatever_size_is_sent(api, monkeypatch, holes, shared):
    alice = api.user("alice@example.com")
    online_course(monkeypatch, 18)
    nine = {"nine": "back"} if holes == BACK_NINE else {}

    for name, pick in (("Typed Links", {}), ("Online Links", {"external_course_id": "ext-1"})):
        for sent in (9, 18):
            saved = save_named(api, alice, holes, name=f"{name} {sent}", course_total_holes=sent, **nine, **pick)
            assert saved.status_code == 200, saved.text
            course = read(api, alice, f"rounds/{saved.json()['id']}")["course"]
            assert (course["total_holes"], course["user_id"]) == (18, None if shared and pick else alice["id"])


def test_a_front_nine_counts_the_same_at_a_new_eighteen_as_at_a_nine_hole_course(api):
    def figures(golfer, round_id):
        detail = read(api, golfer, f"rounds/{round_id}")
        row = read(api, golfer, f"stats/dashboard/{golfer['id']}")["whs"]["rows"][-1]
        return [detail[key] for key in ("total_score", "par", "to_par", "course_handicap", "net_score", "intended_holes")], [
            row[key] for key in ("differential", "score", "course_rating", "slope_rating", "nine_details")
        ]

    counted = {}
    for size in (9, 18):
        golfer = api.user(f"golfer{size}@example.com")
        api.client.patch(f"/api/users/{golfer['id']}", headers=golfer["headers"], json={"handicap": 14.0}).raise_for_status()
        front = first_nine(
            api, golfer, FRONT_NINE, course_total_holes=size, tee_course_rating=35.2, tee_slope_rating=118,
            hole_scores=[{"hole_number": n, "strokes": PARS[n]} for n in FRONT_NINE],
        )
        assert front["course"]["total_holes"] == size
        counted[size] = figures(golfer, front["id"])

    assert counted[9] == counted[18]
    (round_figures, handicap_row) = counted[18]
    assert round_figures == [36, 36, 0, None, None, list(FRONT_NINE)]
    assert handicap_row[0] == 8.5


@pytest.mark.parametrize("known", [FRONT_NINE, BACK_NINE])
def test_a_typed_name_never_mixes_two_courses_but_a_picked_course_is_trusted(api, known):
    alice = api.user("alice@example.com")
    course_id = half_known_course(api, alice, known)
    before = read(api, alice, f"courses/{course_id}")
    changed = known[0]
    scanned = scan_card(api, alice, FULL_ROUND, pars=PARS | {changed: 5 if PARS[changed] != 5 else 4})

    typed = save_scan(api, alice, scanned, course_name="oak links")

    assert typed.status_code == 422, typed.text
    assert typed.json()["detail"] == (
        "You already have a course named 'Oak Links' with different pars. "
        "If it is the same course, pick it from the course list. If not, give this one another name."
    )
    assert read(api, alice, f"courses/{course_id}") == before
    assert read(api, alice, f"rounds/user/{alice['id']}") == []

    picked = save_scan(api, alice, scanned, course_id=course_id)
    assert picked.status_code == 200, picked.text
    course = read(api, alice, f"courses/{course_id}")
    assert {n: par for n, (par, _index) in layout_of(course).items()} == PARS


def test_a_misread_par_never_blocks_a_round_at_a_course_whose_pars_are_all_known(api):
    alice = api.user("alice@example.com")
    course_id = half_known_course(api, alice, FULL_ROUND)
    before = read(api, alice, f"courses/{course_id}")
    scanned = scan_card(api, alice, FULL_ROUND, pars=PARS | {1: 5 if PARS[1] != 5 else 4})

    typed = save_scan(api, alice, scanned, course_name="oak links")

    assert typed.status_code == 200, typed.text
    assert read(api, alice, f"courses/{course_id}") == before
    detail = read(api, alice, f"rounds/{typed.json()['id']}")
    assert (detail["course"]["id"], detail["par"]) == (course_id, 72)


@pytest.mark.parametrize("table", [True, False], ids=["table", "no table"])
def test_a_back_nine_card_scanned_as_eighteen_holes_stays_on_the_back_nine_without_a_course(api, table):
    alice = api.user("alice@example.com")
    rows = [("Hole", BACK_NINE), ("Par", [PARS[n] for n in BACK_NINE]), ("Tucker", [PARS[n] + 1 for n in BACK_NINE])]
    text = "\n".join(" ".join([name, *map(str, values)]) for name, values in rows)
    card = "\n".join(card_row(*row) for row in rows) if table else text

    response = scan_ocr_text(api, alice, "my name is Tucker. no putts recorded", card=card)

    assert response.status_code == 200, response.text
    scanned = response.json()["round"]
    assert {h["number"]: h["par"] for h in scanned["course"]["holes"]} == {
        n: PARS[n] if n in BACK_NINE else None for n in FULL_ROUND
    }
    assert strokes_by_hole(scanned["hole_scores"]) == {n: PARS[n] + 1 if n in BACK_NINE else None for n in FULL_ROUND}


def test_front_nine_scores_stay_put_when_only_the_back_nines_hole_numbers_are_read(api):
    alice = api.user("alice@example.com")
    lines = [
        ("Par", [PARS[n] for n in FRONT_NINE]), ("Tucker", [5] * 9),
        ("Hole", BACK_NINE), ("Par", [PARS[n] for n in BACK_NINE]), ("Tucker", [6] * 9),
    ]
    card = "\n".join(" ".join([name, *map(str, values)]) for name, values in lines)

    response = scan_ocr_text(api, alice, "my name is Tucker. no putts recorded", card=card)

    assert response.status_code == 200, response.text
    scanned = response.json()["round"]
    assert strokes_by_hole(scanned["hole_scores"]) == dict.fromkeys(FRONT_NINE, 5) | dict.fromkeys(BACK_NINE)
    assert {h["number"]: h["par"] for h in scanned["course"]["holes"]} == {
        n: PARS[n] if n in FRONT_NINE else None for n in FULL_ROUND
    }


@pytest.mark.parametrize("picked", ["before", "after"])
@pytest.mark.parametrize("known, other", OTHER_NINE)
def test_the_other_nines_tee_joins_the_only_tee_of_its_color(api, known, other, picked):
    alice = api.user("alice@example.com")
    white = {n: yards - 60 for n, yards in BLUE_YARDS.items()}
    course_id = half_known_course(api, alice, known, tees={"Blue": BLUE_YARDS, "White": white})

    scanned = scan_card(api, alice, other, tees={"Blue Tees": BLUE_YARDS, "White 69.1/123": white},
                        course_id=course_id if picked == "before" else None)
    saved = save_scan(api, alice, scanned, course_id=course_id, tee_box="BLUE TEES" if picked == "after" else "Blue")

    assert saved.status_code == 200, saved.text
    assert yards_of(read(api, alice, f"courses/{course_id}")) == {"Blue": BLUE_YARDS, "White": white}
    detail = read(api, alice, f"rounds/{saved.json()['id']}")
    assert detail["tee_box"] == "Blue"
    assert {h["hole_number"]: h["yardage"] for h in detail["hole_scores"]} == {n: BLUE_YARDS[n] for n in other}


@pytest.mark.parametrize("picked", ["before", "after"])
@pytest.mark.parametrize("holes", [BACK_NINE, FULL_ROUND])
@pytest.mark.parametrize("names", [("Blue/White Combo", "Blue"), ("Blue Senior", "Blue Tees")])
def test_two_blue_tees_on_the_card_stay_separate(api, names, holes, picked):
    alice = api.user("alice@example.com")
    combo_name, blue_name = names
    combo = {n: yards - (10 if n <= 9 else 40) for n, yards in BLUE_YARDS.items()}
    course_id = half_known_course(api, alice, FRONT_NINE)

    scanned = scan_card(api, alice, holes, tees={combo_name: combo, blue_name: BLUE_YARDS},
                        course_id=course_id if picked == "before" else None)
    saved = save_scan(api, alice, scanned, course_id=course_id, tee_box=combo_name.upper())

    assert saved.status_code == 200, saved.text
    yards = yards_of(read(api, alice, f"courses/{course_id}"))
    assert yards[combo_name.upper()] == {n: combo[n] for n in holes}
    detail = read(api, alice, f"rounds/{saved.json()['id']}")
    assert {h["hole_number"]: h["yardage"] for h in detail["hole_scores"]} == {n: combo[n] for n in holes}
    stored_blue = {n: y for name, tee in yards.items() if name != combo_name.upper() for n, y in tee.items()}
    assert stored_blue == BLUE_YARDS


def test_a_complete_course_or_a_shared_one_scans_as_itself_whatever_the_card_says(api):
    alice = api.user("alice@example.com")
    complete = half_known_course(api, alice, FULL_ROUND)
    shared = half_known_course(api, None, FRONT_NINE)
    card = {"pars": dict.fromkeys(FULL_ROUND, 5), "indexes": {n: 19 - n for n in FULL_ROUND},
            "tees": {"Blue": dict.fromkeys(FULL_ROUND, 500), "White": dict.fromkeys(FULL_ROUND, 450)}}

    whole = scan_card(api, alice, FULL_ROUND, course_id=complete, **card)["course"]
    half = scan_card(api, alice, FULL_ROUND, course_id=shared, **card)

    assert layout_of(whole) == {n: (PARS[n], INDEXES[n]) for n in FULL_ROUND}
    assert (whole["par"], yards_of(whole)) == (72, {"Blue": BLUE_YARDS})
    assert {n: index for n, (_par, index) in layout_of(half["course"]).items()} == {
        n: INDEXES[n] if n in FRONT_NINE else None for n in FULL_ROUND
    }
    assert yards_of(half["course"]) == {"Blue": {n: BLUE_YARDS[n] for n in FRONT_NINE}}
    before = read(api, alice, f"courses/{shared}")
    assert save_scan(api, alice, half, course_id=shared).status_code == 200
    assert read(api, alice, f"courses/{shared}") == before


def test_a_back_nine_card_scanned_as_eighteen_holes_never_fills_the_front_nine(api):
    alice = api.user("alice@example.com")
    course_id = half_known_course(api, alice, BACK_NINE)

    course = scan_card(api, alice, BACK_NINE, course_id=course_id, nine=False)["course"]

    assert {n: facts for n, facts in layout_of(course).items() if n in FRONT_NINE} == dict.fromkeys(FRONT_NINE, (None, None))
    assert yards_of(course) == {"Blue": {n: BLUE_YARDS[n] for n in BACK_NINE}}


def test_holes_without_a_par_or_stroke_index_are_not_stored(api):
    alice = api.user("alice@example.com")
    course_id = half_known_course(api, alice, FRONT_NINE)

    saved = save_named(api, alice, BACK_NINE, name="Oak Links", nine="back", tee_yardages=None, course_holes=[
        {"hole_number": n, "handicap": 1 if n == 10 else 2 if n == 11 else None} for n in BACK_NINE
    ])

    assert saved.status_code == 200, saved.text
    course = read(api, alice, f"courses/{course_id}")
    assert layout_of(course) == {n: (PARS[n], INDEXES[n]) for n in FRONT_NINE} | {11: (None, 2)}


def test_switching_the_nine_saves_the_holes_on_the_nine_chosen(api):
    alice = api.user("alice@example.com")
    course_id = rated_links(api)
    front = scan_printed_nine(api, alice, holes=FRONT_NINE, course_id=course_id)

    def save(nine: str, holes) -> dict:
        renumbered = [{**h, "hole_number": n} for h, n in zip(as_saved(front["hole_scores"]), holes)]
        response = api.client.post("/api/scan/save", headers=alice["headers"], json={
            "course_id": course_id, "tee_box": "Blue", "date": "2026-10-09", "nine": nine, "hole_scores": renumbered,
        })
        assert response.status_code == 200, response.text
        return api.client.get(f"/api/rounds/{response.json()['id']}", headers=alice["headers"]).json()

    back = save("back", BACK_NINE)
    again = save("front", FRONT_NINE)

    assert back["intended_holes"] == list(BACK_NINE)
    assert {h["hole_number"]: (h["strokes"], h["par"], h["yardage"]) for h in back["hole_scores"]} == {
        n: (BACK_NINE_STROKES[n], PARS[n], 300 + n) for n in BACK_NINE
    }
    assert again["intended_holes"] == list(FRONT_NINE)
    assert [h["hole_number"] for h in again["hole_scores"]] == list(FRONT_NINE)


def test_a_round_entered_by_hand_on_a_nine_hole_course_without_choosing_nine_holes_is_a_nine(api):
    alice = api.user("alice@example.com")
    api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"handicap": 14.0}).raise_for_status()
    course_id = nine_hole_course(api, alice)

    saved = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": course_id, "tee_box": "Blue", "date": "2026-10-10",
        "hole_scores": [{"hole_number": n, "strokes": p + 1} for n, p in NINE_PARS.items()],
    })

    assert saved.status_code == 200, saved.text
    detail = api.client.get(f"/api/rounds/{saved.json()['id']}", headers=alice["headers"]).json()
    blue = detail["course"]["tees"][0]
    assert (detail["intended_holes"], detail["course_handicap"]) == (list(FRONT_NINE), blue["course_handicap"])
    assert detail["course_handicap"] is not None
    eighteen = api.client.get(f"/api/rounds/{save_round(api, alice, custom_course(api, alice))}",
                              headers=alice["headers"]).json()
    assert eighteen["intended_holes"] == list(FULL_ROUND)


GOLFER_ROWS = {"G": range(5, 8), "T": range(9, 12)}


def friends_card(*, blanks: dict | None = None, names: bool = True, first_hole: int = 1) -> str:
    lines = FRONT_NINE_CARD.splitlines()
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[:14]]
    rows[0][1:10] = [str(n) for n in range(first_hole, first_hole + 9)]
    for golfer, (shots_row, _, score_row) in GOLFER_ROWS.items():
        if names:
            rows[shots_row][0] = golfer
        for hole in (blanks or {}).get(golfer, []):
            rows[score_row][hole] = ""
    return "\n".join(card_row(row[0], row[1:]) for row in rows)


def friends_scan(api, card: str, name: str = "G"):
    context = FRONT_NINE_CONTEXT.format(holes="9 holes played. ")
    return scan_ocr_text(api, api.user(f"{uuid.uuid4()}@example.com"), f"my name is {name}. {context}", card=card)


@pytest.mark.parametrize(("golfer", "first_hole", "hole"), [("G", 1, 7), ("T", 1, 3), ("G", 1, 9), ("G", 10, 16)])
def test_one_unread_score_with_its_shots_and_putts_is_filled_in_and_marked(api, golfer, first_hole, hole):
    row = {golfer: [hole - first_hole + 1]}
    opened = friends_scan(api, friends_card(blanks=row, first_hole=first_hole), golfer)
    neighbour = friends_scan(api, friends_card(blanks=row, first_hole=first_hole), "T" if golfer == "G" else "G")
    everyone = friends_scan(api, friends_card(first_hole=first_hole), golfer)

    assert opened.status_code == 200, opened.text
    complete = strokes_by_hole(everyone.json()["round"]["hole_scores"])
    assert strokes_by_hole(opened.json()["round"]["hole_scores"]) == complete
    assert marked(opened) == {hole: ["strokes"]}
    assert review_messages(opened)[hole, "strokes"] == WORKED_OUT
    assert marked(neighbour) == marked(everyone) == {}


def test_several_unread_scores_with_their_shots_and_putts_are_each_filled_in_and_marked(api):
    opened = friends_scan(api, friends_card(blanks={"G": [2, 7], "T": [4]}))

    assert opened.status_code == 200, opened.text
    assert strokes_by_hole(opened.json()["round"]["hole_scores"]) == FRONT_NINE_STROKES
    assert marked(opened) == {2: ["strokes"], 7: ["strokes"]}


@pytest.mark.parametrize("holes", [FRONT_NINE, BACK_NINE])
@pytest.mark.parametrize("read", [
    [5, 6, None, 4, 5, 6, 4, 5, 6],
    [None, 6, None, 4, None, 6, None, 5, 6],
    [5, None, 4, None, 5, None, 4, None, 6],
    [None] * 8 + [6],
], ids=["one blank", "four blanks", "five of nine", "one score"])
def test_a_nine_with_blank_holes_is_reviewed_saved_and_reopened_with_the_same_holes_blank(api, holes, read):
    alice = api.user("alice@example.com")
    pars = [PARS[n] for n in holes]
    card = "\n".join([card_row("HOLE", holes), card_row("PAR", pars), card_row("Sam", [7] * 9), card_row("Tucker", read)])
    scanned = scan_ocr_text(api, alice, "my name is Tucker. no putts recorded. 9 holes played", card=card)

    assert scanned.status_code == 200, scanned.text
    hole_scores = scanned.json()["round"]["hole_scores"]
    assert strokes_by_hole(hole_scores) == dict(zip(holes, read))

    saved = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": custom_course(api, alice), "tee_box": "Blue", "date": "2026-10-10",
        "hole_scores": [{"hole_number": hole["hole_number"], "strokes": hole["strokes"]} for hole in hole_scores],
    })
    assert saved.status_code == 200, saved.text
    reopened = api.client.get(f"/api/rounds/{saved.json()['id']}", headers=alice["headers"]).json()
    assert strokes_by_hole(reopened["hole_scores"]) == dict(zip(holes, read))


ROWS_BELOW_THE_NAME = (
    "my name is Tucker. name on shots to green row. row order: shots to green, putts, score. nine holes played"
)


@pytest.mark.parametrize(("label", "accepted"), [
    ("Sam", False), ("S", False), ("Sam score", False), ("Total Sam", False), ("Sam putts", False),
    ("Tucker", True), ("Tucker score", True), ("", True), ("Score", True), ("Gross score", True), ("To par", True),
])
def test_a_complete_score_row_with_another_golfers_label_is_refused(api, label, accepted):
    shots, putts, scores = [3, 2, 3, 4, 1, 3, 2, 3, 5], [2, 1, 2, 2, 2, None, 2, 1, 2], [5, 3, 5, 6, 3, 7, 4, 4, 7]
    card = nine_hole_card(("Tucker", shots), ("", putts), (label, scores))

    scanned = scan_ocr_text(api, api.user("alice@example.com"), ROWS_BELOW_THE_NAME, card=card)

    if not accepted:
        assert scanned.status_code == 422, scanned.text
        assert scanned.json() == scan_failure("DIFFERENT_NAME_ON_SCORES", DIFFERENT_NAME_ON_SCORES)
        return
    assert scanned.status_code == 200, scanned.text
    assert [hole["strokes"] for hole in scanned.json()["round"]["hole_scores"]] == scores


@pytest.mark.parametrize(("golfer", "missing", "accepted"), [
    ("Sam", None, False), ("Sam", 7, False), ("Tucker", None, True), ("", None, True), ("", 7, True),
])
def test_a_score_row_with_the_golfer_and_the_word_score_in_separate_columns_belongs_to_that_golfer(
    api, golfer, missing, accepted
):
    scores = [None if hole == missing else 5 for hole in FRONT_NINE]
    rows = [("", "HOLE", FRONT_NINE), ("", "PAR", [4] * 9), ("Tucker", "Shots to green", [3] * 9),
            ("", "Putts", [2] * 9), (golfer, "Score", scores)]
    card = "\n".join(f"| {name} {card_row(label, values)}" for name, label, values in rows)

    scanned = scan_ocr_text(api, api.user("alice@example.com"), ROWS_BELOW_THE_NAME, card=card)

    if not accepted:
        assert scanned.json() == scan_failure("DIFFERENT_NAME_ON_SCORES", DIFFERENT_NAME_ON_SCORES)
        return
    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0] == [5] * 9


@pytest.mark.parametrize(("second", "putts"), [("Pat putts", [2] * 9), ("Sam putts", [None] * 9)])
def test_a_golfer_picked_by_number_keeps_the_putts_row_with_their_own_name(api, second, putts):
    card = nine_hole_card(("Sam score", [6] * 9), ("Sam putts", [1] * 9), ("Pat score", [5] * 9), (second, [2] * 9))

    scanned = scan_ocr_text(
        api, api.user("alice@example.com"),
        "I am player 2. name on score row. row order: score, putts. nine holes played", card=card,
    )

    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0] == [5] * 9
    assert [hole["putts"] for hole in scanned.json()["round"]["hole_scores"]] == putts


@pytest.mark.parametrize("below", ["Sam", "Sam putts"])
@pytest.mark.parametrize("read", [[5] * 9, [5] * 6 + [None] + [5] * 2])
def test_the_golfers_own_scores_are_kept_without_the_row_of_the_golfer_below(api, read, below):
    card = nine_hole_card(("Tucker", read), (below, [4] * 9))

    scanned = scan_ocr_text(
        api, api.user("alice@example.com"),
        "my name is Tucker. name on score row. row order: score, putts. nine holes played", card=card,
    )

    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0] == read
    assert stitched_rows(scanned)[2] == [None] * 9


@pytest.mark.parametrize("golfers", [
    [("Tucker", [3] * 9), ("", [2] * 9), ("", [9] * 3 + [None] * 3 + [9] * 3)],
    [("Tucker", [3] * 9), ("", [2] * 9)],
], ids=["the rows do not add up", "the score row is missing"])
def test_a_golfer_on_the_card_is_never_swapped_for_the_one_without_a_name(api, golfers):
    pars = card_row("PAR", [4] * 9)
    card = "\n".join([nine_hole_card(("", [4] * 9), ("", [1] * 9), ("", [5] * 9)), pars, *(card_row(*row) for row in golfers)])

    refused = scan_ocr_text(api, api.user("alice@example.com"), ROWS_BELOW_THE_NAME, card=card)

    assert refused.status_code == 422, refused.text
    assert refused.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


def test_a_card_with_no_scores_to_read_says_so_whether_or_not_a_name_was_typed(api):
    everyone = {"G": range(1, 10), "T": range(1, 10)}
    lines = friends_card(blanks=everyone).splitlines()
    for rows in GOLFER_ROWS.values():
        for row in rows:
            lines[row] = card_row("", [None] * 10)
    blank = "\n".join(lines)

    named = friends_scan(api, blank)
    nameless = scan_ocr_text(api, api.user("alice@example.com"), "no putts recorded", card=blank)
    not_a_card = friends_scan(api, "Thank you for shopping with us")

    for failed in (named, nameless, not_a_card):
        assert failed.status_code == 422, failed.text
        assert failed.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


STITCH_CONTEXT = "my name is Golfer. scores written as raw strokes. name on score row. row order: score, shots to green, putts"
STITCH_SHOTS = [3, 2, 3, 4, 1, 3, 2, 3, 5, 2, 3, 1, 4, 3, 2, 3, 4, 2]
STITCH_PUTTS = [2, 1, 2, 2, 2, 3, 2, 1, 2, 2, 2, 1, 2, 3, 2, 2, 1, 2]
STITCH_SCORES = [shots + putts for shots, putts in zip(STITCH_SHOTS, STITCH_PUTTS)]


def stitch_card(scores=STITCH_SCORES, shots=STITCH_SHOTS, putts=STITCH_PUTTS, name="Golfer") -> str:
    def row(label, values):
        cells = ["" if value is None else value for value in values]
        front, back = cells[:9], cells[9:]
        return card_row(label, [*front, "", *back, "", ""])

    header = card_row("HOLE", [*FRONT_NINE, "OUT", *BACK_NINE, "IN", "TOT"])
    return "\n".join([header, row("PAR", [4] * 18), row(name, scores), row("", shots), row("", putts)])


SPLIT_SCORES = "my name is Tucker. no putts recorded"
SPLIT_ROWS = "my name is Tucker. name on shots to green row. row order: shots to green, putts, score"
SAM_FRONT, SAM_BACK = [6, 5, 6, 7, 5, 6, 5, 6, 7], [7, 6, 5, 6, 7, 5, 6, 5, 6]
TUCKER_FRONT, TUCKER_BACK = [4, 5, 3, 5, 4, 5, 3, 6, 4], [5, 3, 4, 4, 5, 6, 4, 3, 5]
NO_SCORES = [None] * 9


def split_card(front: list, back: list) -> str:
    def nine(holes, total, rows):
        return [card_row("HOLE", [*holes, total]), card_row("PAR", [4] * 9 + [36]), *(card_row(name, [*row, None][:10]) for name, row in rows)]
    return "\n".join([*nine(FRONT_NINE, "OUT", front), "", *nine(BACK_NINE, "IN", back)])


def three_rows(name: str, scores: list) -> list:
    return [
        (name, [None if score is None else score - 2 for score in scores]),
        ("", [None if score is None else 2 for score in scores]),
        ("", scores),
    ]


def scan_split(api, front: list, back: list, context: str = SPLIT_SCORES):
    return scan_ocr_text(api, api.user(f"{uuid.uuid4()}@example.com"), context, card=split_card(front, back))


def scanned_strokes(response) -> list:
    assert response.status_code == 200, response.text
    return [hole["strokes"] for hole in response.json()["round"]["hole_scores"]]


@pytest.mark.parametrize("missing", [(7,), (12,), (7, 12), (2, 3, 7), (10, 13, 17), (2, 4, 6, 11, 13, 15)])
@pytest.mark.parametrize("back_name", ["Tucker", ""])
def test_a_split_card_with_unread_holes_opens_the_review_with_only_those_holes_blank(api, back_name, missing):
    read = [None if hole in missing else score for hole, score in zip(FULL_ROUND, TUCKER_FRONT + TUCKER_BACK)]

    opened = scan_split(
        api, [("Sam", SAM_FRONT), ("Tucker", read[:9])], [("Sam" if back_name else "", SAM_BACK), (back_name, read[9:])]
    )

    assert scanned_strokes(opened) == read
    assert {hole for (hole, _), message in review_messages(opened).items() if message == NO_SCORE} == set(missing)


@pytest.mark.parametrize("context", [SPLIT_SCORES, "no putts recorded", "no putts recorded. I am player 2"])
@pytest.mark.parametrize(("front", "back"), [
    ([("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)], [("", SAM_BACK)]),
    ([("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)], [("", SAM_BACK), ("", TUCKER_BACK), ("", SAM_BACK)]),
    ([("Tucker", TUCKER_FRONT)], [("Tucker", TUCKER_BACK), ("Sam", SAM_BACK)]),
    ([("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)], [("Sam", SAM_BACK), ("Tucker", NO_SCORES)]),
], ids=["a row is missing", "a row too many", "names do not excuse it", "the golfer's own row is empty"])
def test_a_split_card_whose_nines_have_a_different_number_of_score_rows_is_refused(api, gemini, front, back, context):
    gemini["answer"] = stitch_card(scores=TUCKER_FRONT + SAM_BACK, name="Tucker")

    refused = scan_split(api, front, back, context)

    assert refused.status_code == 422, refused.text
    assert refused.json() == scan_failure("UNEVEN_NINES", UNEVEN_NINES)
    assert gemini["calls"] == []


@pytest.mark.parametrize("rows_on_the_back", [4, 5])
def test_two_golfers_with_three_rows_each_need_all_six_on_the_back(api, rows_on_the_back):
    front = three_rows("Sam", SAM_FRONT) + three_rows("Tucker", TUCKER_FRONT)
    back = three_rows("", SAM_BACK) + three_rows("", TUCKER_BACK)

    refused = scan_split(api, front, back[:rows_on_the_back], SPLIT_ROWS)

    assert refused.json() == scan_failure("UNEVEN_NINES", UNEVEN_NINES)
    assert scanned_strokes(scan_split(api, front, back, SPLIT_ROWS)) == TUCKER_FRONT + TUCKER_BACK


def test_empty_golfer_rows_do_not_count_as_score_rows(api):
    front = [("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT), ("Lee", NO_SCORES), ("", ["-"] * 9)]

    scanned = scan_split(api, front, [("", SAM_BACK), ("", TUCKER_BACK)])

    assert scanned_strokes(scanned) == TUCKER_FRONT + TUCKER_BACK


@pytest.mark.parametrize(("front", "back", "read"), [
    ([("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)], [("", SAM_BACK)], TUCKER_FRONT),
    ([("Tucker", TUCKER_FRONT)], [("Tucker", NO_SCORES)], TUCKER_FRONT),
    ([("Sam", SAM_FRONT), ("Tucker", [None] * 8 + [4])], [("Sam", NO_SCORES), ("Tucker", TUCKER_BACK)], TUCKER_BACK),
    ([("Tucker", NO_SCORES)], [("", TUCKER_BACK)], TUCKER_BACK),
], ids=["front with a row less on the back", "front alone", "back by name", "back of the only golfer on the card"])
def test_a_nine_hole_round_is_never_refused_for_its_other_nine(api, front, back, read):
    assert scanned_strokes(scan_split(api, front, back, f"{SPLIT_SCORES}. 9 holes played")) == read


@pytest.mark.parametrize("front", [[("Sam", NO_SCORES), ("Tucker", NO_SCORES)], [("Sam", SAM_FRONT), ("Tucker", NO_SCORES)]])
def test_a_nine_hole_round_never_takes_the_only_scores_on_the_back_when_the_front_names_two_golfers(api, front):
    refused = scan_split(api, front, [("", SAM_BACK)], f"{SPLIT_SCORES}. 9 holes played")

    assert refused.status_code == 422, refused.text


@pytest.mark.parametrize("par_label", ["PAR", ""])
@pytest.mark.parametrize("context", [SPLIT_SCORES, "no putts recorded. I am player 2"])
def test_the_back_nine_of_a_two_golfer_split_card_belongs_to_the_golfer_not_the_row_at_the_same_height(api, context, par_label):
    yardages = [380, 410, 165, 390, 505, 420, 150, 370, 540]
    card = "\n".join([
        card_row("HOLE", [*FRONT_NINE, "OUT", ""]), card_row("Blue", [*yardages, 3330, ""]),
        card_row("White", [*yardages, 3330, ""]), card_row("PAR", [4] * 9 + [36, ""]),
        card_row("Sam", [*SAM_FRONT, 53, ""]), card_row("Tucker", [*TUCKER_FRONT, 39, ""]), "",
        card_row("HOLE", [*BACK_NINE, "IN", "TOT"]), card_row("Blue", [*yardages, 3330, 6660]),
        card_row("", [*SAM_BACK, 53, 106]), card_row("", [*TUCKER_BACK, 39, 78]),
        card_row(par_label, [4] * 9 + [36, 72]),
    ])

    scanned = scan_ocr_text(api, api.user("alice@example.com"), context, card=card)

    assert scanned_strokes(scanned) == TUCKER_FRONT + TUCKER_BACK


@pytest.mark.parametrize("unread", [["NR"], ["NR", "XX", "NR"], ["illegible"], ["NR"] * 9, ["illegible"] * 9],
                         ids=["one", "three", "a long word", "every hole", "long words in every hole"])
@pytest.mark.parametrize("golfer", ["Sam", "Tucker"])
def test_text_in_different_golfers_rows_never_gives_a_golfer_the_others_back_nine(api, golfer, unread):
    count = len(unread)
    front = [("Sam", [*unread, *SAM_FRONT[count:]]), ("Tucker", TUCKER_FRONT)]
    back = [("", SAM_BACK), ("", [TUCKER_BACK[0], *unread, *TUCKER_BACK[count + 1:]][:9])]
    others = SAM_BACK if golfer == "Tucker" else TUCKER_BACK

    scanned = scan_split(api, front, back, f"my name is {golfer}. no putts recorded")

    assert scanned.status_code in (200, 422), scanned.text
    if scanned.status_code == 200:
        own = TUCKER_BACK if golfer == "Tucker" else SAM_BACK
        read = scanned_strokes(scanned)[9:]
        assert all(strokes in (None, mine) for strokes, mine in zip(read, own)), (read, others)


@pytest.mark.parametrize("golfer", ["Sam", "Tucker"])
@pytest.mark.parametrize("lost", [
    ["illegible", *[None] * 8], [*[None] * 4, "illegible", *[None] * 4], [*[None] * 4, "NR", *[None] * 4],
    [*[None] * 4, 66, *[None] * 4], [44, 55, 66, 55, 44, 77, 55, 66, 44], [17, 12, 3, 5, 11, *[None] * 4],
], ids=["a word first", "a word", "NR", "one big number", "doubled scores", "handicap-like"])
@pytest.mark.parametrize("sam_fails_on_the_front", [True, False])
def test_a_row_misread_as_print_never_gives_a_golfer_the_others_back_nine(api, golfer, lost, sam_fails_on_the_front):
    front = [("Sam", lost if sam_fails_on_the_front else SAM_FRONT), ("Tucker", TUCKER_FRONT if sam_fails_on_the_front else lost)]
    back = [("", SAM_BACK if sam_fails_on_the_front else lost), ("", lost if sam_fails_on_the_front else TUCKER_BACK)]

    scanned = scan_split(api, front, back, f"my name is {golfer}. no putts recorded")

    if scanned.status_code != 422:
        own = TUCKER_BACK if golfer == "Tucker" else SAM_BACK
        assert all(strokes in (None, mine) for strokes, mine in zip(scanned_strokes(scanned)[9:], own))


def test_text_in_one_hole_of_each_golfers_split_rows_leaves_only_that_hole_blank(api):
    front = [("Sam", ["NR", *SAM_FRONT[1:]]), ("Tucker", TUCKER_FRONT)]
    back = [("", SAM_BACK), ("", [TUCKER_BACK[0], "NR", *TUCKER_BACK[2:]])]

    scanned = scan_split(api, front, back, "my name is Tucker. no putts recorded")

    assert scanned_strokes(scanned) == [*TUCKER_FRONT, TUCKER_BACK[0], None, *TUCKER_BACK[2:]]


def test_a_printed_line_of_words_on_one_half_is_not_a_score_row(api):
    front = [("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT), ("COURSE RULES", ["ETIQUETTE", *[""] * 8])]
    back = [("", SAM_BACK), ("", TUCKER_BACK)]

    scanned = scan_split(api, front, back, "my name is Tucker. no putts recorded")

    assert scanned_strokes(scanned) == TUCKER_FRONT + TUCKER_BACK


def test_hole_names_printed_on_both_halves_leave_the_golfers_matched(api):
    names = ["Ocean", "Cliff", "Dunes", "Cypress", "Lagoon", "Harbor", "Ridge", "Meadow", "Beach"]
    front = [("", names), ("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)]
    back = [("", names[::-1]), ("", SAM_BACK), ("", TUCKER_BACK)]

    scanned = scan_split(api, front, back, "my name is Tucker. no putts recorded")

    assert scanned_strokes(scanned) == TUCKER_FRONT + TUCKER_BACK


GOLFERS_OUT_OF_ORDER = [
    ([("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)], [("Tucker", TUCKER_BACK), ("Sam", SAM_BACK)]),
    ([("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)], [("", TUCKER_BACK), ("Sam", SAM_BACK)]),
    ([("", SAM_FRONT), ("Tucker", TUCKER_FRONT)], [("Tucker", TUCKER_BACK), ("", SAM_BACK)]),
    ([("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)], [("Lee", TUCKER_BACK), ("", SAM_BACK)]),
    ([("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT), ("Lee", NO_SCORES)],
     [("", NO_SCORES), ("", TUCKER_BACK), ("", SAM_BACK)]),
]
OUT_OF_ORDER_IDS = [
    "the golfers changed places", "the row has another name", "the name is on another row", "another golfer changed",
    "other rows are empty",
]


@pytest.mark.parametrize("player", [1, 2])
@pytest.mark.parametrize(("front", "back"), GOLFERS_OUT_OF_ORDER, ids=OUT_OF_ORDER_IDS)
def test_a_player_chosen_by_number_never_gets_another_golfers_back_nine(api, front, back, player):
    refused = scan_split(api, front, back, f"no putts recorded. I am player {player}")

    assert refused.status_code == 422, refused.text


@pytest.mark.parametrize(("front", "back", "read"), [
    ([("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)], [("", NO_SCORES)] * 2, TUCKER_FRONT),
    ([("Sam", NO_SCORES), ("Tucker", NO_SCORES)], [("", SAM_BACK), ("", TUCKER_BACK)], TUCKER_BACK),
], ids=["front", "back"])
def test_a_player_chosen_by_number_for_nine_holes_needs_only_the_nine_that_was_played(api, front, back, read):
    scanned = scan_split(api, front, back, "no putts recorded. I am player 2. 9 holes played")

    assert scanned_strokes(scanned) == read


def test_a_front_nine_that_may_have_slid_is_left_blank_and_the_back_nine_is_kept(api):
    front = [("Sam", SAM_FRONT), ("Tucker", [*TUCKER_FRONT[:6], None, 6, None])]

    scanned = scan_split(api, front, [("", SAM_BACK), ("", TUCKER_BACK)])

    assert scanned_strokes(scanned) == NO_SCORES + TUCKER_BACK


def test_a_back_nine_whose_par_row_cannot_be_told_from_a_golfers_is_left_blank(api):
    card = split_card([("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)], [("", SAM_BACK), ("", TUCKER_BACK)])
    front, back = card.split("\n\n")

    scanned = scan_ocr_text(
        api, api.user("alice@example.com"), SPLIT_SCORES, card="\n\n".join([front, back.replace("PAR", "")])
    )

    assert scanned_strokes(scanned) == TUCKER_FRONT + NO_SCORES


@pytest.mark.parametrize(("front", "back"), GOLFERS_OUT_OF_ORDER, ids=OUT_OF_ORDER_IDS)
def test_a_back_nine_that_may_be_another_golfers_is_left_blank_and_never_sent_to_gemini(api, gemini, front, back):
    gemini["answer"] = stitch_card(scores=TUCKER_FRONT + SAM_BACK, name="Tucker")

    scanned = scan_split(api, front, back)

    assert scanned_strokes(scanned) == TUCKER_FRONT + NO_SCORES
    assert {hole for (hole, _), message in review_messages(scanned).items() if message == NO_SCORE} == set(BACK_NINE)
    assert [hole["par"] for hole in scanned.json()["round"]["course"]["holes"]] == [4] * 18
    assert gemini["calls"] == []


@pytest.mark.parametrize(("name", "read"), [("", NO_SCORES), ("Tucker", SAM_BACK)])
def test_back_nine_rows_that_do_not_add_up_are_used_only_when_they_have_the_golfers_name(api, gemini, name, read):
    front = [*three_rows("Sam", SAM_FRONT), *three_rows("Tucker", TUCKER_FRONT)]
    back = [*three_rows("", TUCKER_FRONT), *three_rows(name, TUCKER_BACK)[:2], ("", SAM_BACK)]

    scanned = scan_split(api, front, back, SPLIT_ROWS)

    assert scanned_strokes(scanned) == TUCKER_FRONT + read
    assert len(gemini["calls"]) == bool(name)


@pytest.mark.parametrize(("front_blank", "back_blank", "back_kept"), [
    (None, None, True), (3, None, False), (None, 3, False),
], ids=["complete", "a blank on the front", "a blank on the back"])
def test_a_golfer_found_without_a_name_keeps_the_front_but_a_blank_costs_the_back(
    api, gemini, front_blank, back_blank, back_kept
):
    front = [None if n == front_blank else score for n, score in enumerate(TUCKER_FRONT)]
    back = [None if n == back_blank else score for n, score in enumerate(TUCKER_BACK)]

    scanned = scan_split(
        api, [*three_rows("Sam", SAM_FRONT), *three_rows("", TUCKER_FRONT)[:2], ("", front)],
        [*three_rows("", SAM_BACK), *three_rows("", TUCKER_BACK)[:2], ("", back)], SPLIT_ROWS,
    )

    assert scanned_strokes(scanned) == TUCKER_FRONT + (back if back_kept else NO_SCORES)
    assert PLAYER_NAME_NOT_READ in scanned.json()["fields_needing_review"]
    assert gemini["calls"] == []


@pytest.mark.parametrize(("front", "back"), [
    ([("Sam", SAM_FRONT), ("", TUCKER_FRONT)], [("Sam", SAM_BACK), ("Lee", TUCKER_BACK)]),
    ([("Sam", SAM_FRONT), ("", TUCKER_FRONT)], [("Tucker", TUCKER_BACK), ("Sam", SAM_BACK)]),
    ([("Sam", [6, 5, *[None] * 7]), ("", TUCKER_FRONT), ("Lee", SAM_FRONT)], [("", SAM_BACK), ("", TUCKER_BACK), ("", SAM_BACK)]),
], ids=["the row is Lee's on the back", "the name is on another row on the back", "another golfer's row is sparse"])
def test_the_only_row_without_a_name_is_refused_when_the_card_does_not_agree(api, gemini, front, back):
    gemini["answer"] = stitch_card(scores=TUCKER_FRONT + TUCKER_BACK, name="Tucker")

    refused = scan_split(api, front, back)

    assert refused.status_code == 422, refused.text
    assert gemini["calls"] == []


def test_a_friends_misread_name_does_not_cost_a_back_nine_with_the_golfers_own_name(api):
    scanned = scan_split(api, [("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)], [("Sann", SAM_BACK), ("Tucker", TUCKER_BACK)])

    assert scanned_strokes(scanned) == TUCKER_FRONT + TUCKER_BACK


@pytest.mark.parametrize("rows", [
    [*three_rows("Sam", SAM_FRONT)[:2], *three_rows("", TUCKER_FRONT)],
    [*three_rows("Sam", SAM_FRONT)[:2], *three_rows("", TUCKER_FRONT), ("", SAM_BACK)],
    [*three_rows("Sam", SAM_FRONT)[:2], *three_rows("", TUCKER_FRONT), ("", TUCKER_FRONT), ("", [2] * 9)],
    [*three_rows("", TUCKER_FRONT), *three_rows("Sam", SAM_FRONT)[:2]],
])
def test_the_only_golfer_without_a_name_is_not_guessed_when_another_golfer_lacks_a_row(api, rows):
    card = nine_hole_card(*rows)

    refused = scan_ocr_text(api, api.user("alice@example.com"), f"{SPLIT_ROWS}. 9 holes played", card=card)

    assert refused.status_code == 422, refused.text


def test_one_blank_hole_is_kept_for_the_only_golfer_without_a_name_on_a_single_table(api):
    read = [*TUCKER_FRONT[:6], None, *TUCKER_FRONT[7:]]
    card = nine_hole_card(("Sam", SAM_FRONT), ("", read))

    scanned = scan_ocr_text(api, api.user("alice@example.com"), f"{SPLIT_SCORES}. 9 holes played", card=card)

    assert scanned_strokes(scanned) == read
    assert PLAYER_NAME_NOT_READ in scanned.json()["fields_needing_review"]


@pytest.mark.parametrize(("answer", "back"), [
    (stitch_card(scores=TUCKER_FRONT + TUCKER_BACK, name="Tucker"), TUCKER_BACK),
    (stitch_card(scores=TUCKER_FRONT + SAM_BACK, name="Tucker"), NO_SCORES),
    (stitch_card(scores=[9, *TUCKER_FRONT[1:], *TUCKER_BACK], name="Tucker"), NO_SCORES),
], ids=["it is filled in", "another golfer's row is refused", "a score that was read is never changed"])
def test_a_back_nine_with_only_its_total_read_is_sent_to_gemini_once(api, gemini, answer, back):
    gemini["answer"] = "\n".join(answer.splitlines()[:3])

    scanned = scan_split(
        api, [("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)], [("Sam", SAM_BACK), ("Tucker", [*NO_SCORES, 39])]
    )

    assert len(gemini["calls"]) == 1
    assert scanned_strokes(scanned) == TUCKER_FRONT + back


FRONT_TABLES = {
    "blue_rock_round": {0}, "rancho_solano": {0, 2, 4}, "ko_olina": {0}, "franklin_canyon": {0, 1, 2},
    "corica_park_south": {0}, "boundary_oaks": {0, 1, 2, 3}, "blue_rock_springs_west": {0, 1, 2}, "bay_view": {0, 1, 2},
}
TEE_TABLE = "\n".join([card_row("Tee", ["Rating", "Slope"]), card_row("Blue", [71.2, 130]), card_row("White", [69.8, 126])])


def only_tables(kept):
    return lambda tables: [table.clear() for n, table in enumerate(tables) if not kept(n)]


def cut_between_out_and_ten(text: str) -> tuple[str, str]:
    rows = [split_pipe_row(line) for line in text.splitlines()]
    header = next(cells for cells in rows if {str(hole) for hole in FULL_ROUND} <= set(cells))
    one, after_out = header.index("1"), header.index("9") + 2
    front = [card_row(cells[0], cells[1:after_out]) for cells in rows if cells]
    back = [card_row(cells[0], cells[1:one] + cells[after_out:]) for cells in rows if cells]
    return "\n".join(front), "\n".join(back)


def with_its_own_hole_table(text: str) -> str:
    lines = text.splitlines()
    at = next(n for n, line in enumerate(lines) if {"1", "9"} <= set(split_pipe_row(line)) or {"10", "18"} <= set(split_pipe_row(line)))
    return "\n".join([*lines[:at + 1], "", *lines[at + 1:]])


def scan_two(api, first: str | None, second: str, context: str = SPLIT_SCORES, *, golfer: dict | None = None, **fields):
    golfer = golfer or api.user(f"{uuid.uuid4()}@example.com")
    return api.client.post(
        "/api/scan/extract", headers=golfer["headers"], files={"file": ("card.png", png_bytes(), "image/png")},
        data={"second_ocr_text": second, "user_context": context} | ({} if first is None else {"ocr_text": first}) | fields,
    )


def two_halves(front: list, back: list) -> tuple[str, str]:
    first, second = split_card(front, back).split("\n\n")
    return first, second


PAIR_MESSAGES = {
    "HOLE_NUMBERS_NOT_FOUND": "The hole numbers couldn't be found. Take the photo again with the whole row of hole numbers in it.",
    "TOO_MANY_HOLES": "These photos show more than 18 holes. If one photo has the whole card, remove the other.",
    "TWO_FRONT_NINES": "Both photos show holes 1 to 9. Replace one with the other side of the card.",
    "TWO_BACK_NINES": "Both photos show holes 10 to 18. Replace one with the other side of the card.",
    "GOLFERS_DONT_MATCH": (
        "These photos don't go together: the golfers' names or rows don't match. Use the two sides of the same card."
    ),
    "UNEVEN_NINES": UNEVEN_NINES,
    "HOLES_NOT_READ": HOLES_NOT_READ,
    "OCR_TEXT_TOO_LONG": OCR_TEXT_TOO_LONG,
}


def pair_failure(reason: str, photos: list, holes: list | None = None) -> dict:
    failed = scan_failure(reason, PAIR_MESSAGES[reason], holes)
    return failed | {"failure": failed["failure"] | {"photos": photos}}


TWO_GOLFERS_FRONT = [("Sam", SAM_FRONT), ("Tucker", TUCKER_FRONT)]
TWO_GOLFERS_BACK = [("", SAM_BACK), ("", TUCKER_BACK)]
FRONT_PHOTO, BACK_PHOTO = two_halves(TWO_GOLFERS_FRONT, TWO_GOLFERS_BACK)
WHOLE_CARD = stitch_card()
NO_HOLE_NUMBERS = "\n".join(BACK_PHOTO.splitlines()[1:])


@pytest.mark.parametrize("case_id", sorted(FIXTURE_MINIMUMS))
def test_a_card_photographed_in_two_halves_reads_like_one_photo(api, mistral_capture, case_id):
    case = EVAL_CASES[case_id]
    image = mistral_capture["image"] = case.image.rsplit(".", 1)[0]
    alice = api.user("alice@example.com")

    def photo_text(kept=lambda table: True) -> str:
        mistral_capture["damage"] = only_tables(kept)
        read = api.client.post("/api/scan/ocr", headers=alice["headers"], files=upload(case.image))
        assert read.status_code == 200, read.text
        return read.json()["ocr_text"]

    whole = photo_text()
    front_tables = FRONT_TABLES.get(image)
    front, back = cut_between_out_and_ten(whole) if front_tables is None else (
        photo_text(lambda table: table in front_tables), photo_text(lambda table: table not in front_tables)
    )
    one_photo = scan_ocr_text(api, alice, case.user_context, card=whole)
    assert one_photo.status_code == 200, one_photo.text

    for first, second in [
        (front, back), (back, front), (front, f"{TEE_TABLE}\n\n{back}"), (f"{TEE_TABLE}\n\n{back}", front),
        (f"{TEE_TABLE}\n\n{front}", f"{TEE_TABLE}\n\n{back}"),
        (with_its_own_hole_table(front), with_its_own_hole_table(back)),
    ]:
        both = scan_two(api, first, second, case.user_context, golfer=alice)
        assert both.status_code == 200, both.text
        read, expected = both.json()["round"], one_photo.json()["round"]
        assert read["hole_scores"] == expected["hole_scores"]
        assert [hole["par"] for hole in read["course"]["holes"]] == [hole["par"] for hole in expected["course"]["holes"]]


@pytest.mark.parametrize(("first", "second", "reason", "photos"), [
    (FRONT_PHOTO, NO_HOLE_NUMBERS, "HOLE_NUMBERS_NOT_FOUND", [2]),
    (NO_HOLE_NUMBERS, FRONT_PHOTO, "HOLE_NUMBERS_NOT_FOUND", [1]),
    (FRONT_PHOTO.replace("| 9 | OUT", "|  | OUT"), BACK_PHOTO, "HOLE_NUMBERS_NOT_FOUND", [1]),
    (NO_HOLE_NUMBERS, NO_HOLE_NUMBERS, "HOLE_NUMBERS_NOT_FOUND", [1, 2]),
    (WHOLE_CARD, NO_HOLE_NUMBERS, "HOLE_NUMBERS_NOT_FOUND", [2]),
    (FRONT_PHOTO, "", "HOLE_NUMBERS_NOT_FOUND", [2]),
    (FRONT_PHOTO, " \n ", "HOLE_NUMBERS_NOT_FOUND", [2]),
    (WHOLE_CARD, "", "HOLE_NUMBERS_NOT_FOUND", [2]),
    (WHOLE_CARD, BACK_PHOTO, "TOO_MANY_HOLES", [1, 2]),
    (FRONT_PHOTO, WHOLE_CARD, "TOO_MANY_HOLES", [1, 2]),
    (WHOLE_CARD, WHOLE_CARD, "TOO_MANY_HOLES", [1, 2]),
    (FRONT_PHOTO, FRONT_PHOTO, "TWO_FRONT_NINES", [1, 2]),
    (BACK_PHOTO, BACK_PHOTO, "TWO_BACK_NINES", [1, 2]),
], ids=[
    "no numbers on photo 2", "no numbers on photo 1", "eight numbers on photo 1", "no numbers on either", "whole card and no numbers", "empty second text",
    "blank second text", "whole card and empty second text", "whole card and back", "front and whole card",
    "whole card twice", "front twice", "back twice",
])
def test_two_photos_that_are_not_two_sides_of_a_card_are_refused_before_parsing(
    api, gemini, monkeypatch, first, second, reason, photos
):
    monkeypatch.setattr(scan, "parse_mistral_scorecard_rows", Mock(side_effect=AssertionError("the pair was parsed")))

    refused = scan_two(api, first, second)

    assert (refused.status_code, refused.json()) == (422, pair_failure(reason, photos))
    assert gemini["calls"] == []


@pytest.mark.parametrize("back_first", [False, True])
@pytest.mark.parametrize("context", [SPLIT_SCORES, "no putts recorded", "no putts recorded. I am player 2"])
def test_two_photos_with_a_different_number_of_score_rows_are_refused(api, gemini, context, back_first):
    photos = two_halves(TWO_GOLFERS_FRONT, [("Tucker", TUCKER_BACK)])

    refused = scan_two(api, *(photos[::-1] if back_first else photos), context)

    assert (refused.status_code, refused.json()) == (422, pair_failure("UNEVEN_NINES", [1, 2]))
    assert gemini["calls"] == []


@pytest.mark.parametrize("back_first", [False, True])
@pytest.mark.parametrize("context", [SPLIT_SCORES, "no putts recorded", "no putts recorded. I am player 2"])
@pytest.mark.parametrize(("front", "back"), [
    *GOLFERS_OUT_OF_ORDER,
    (TWO_GOLFERS_FRONT, [("Sann", SAM_BACK), ("Tucker", TUCKER_BACK)]),
    ([("Tucker", TUCKER_FRONT)], [("Sam", SAM_BACK)]),
], ids=[*OUT_OF_ORDER_IDS, "a friend's name differs", "two golfers' cards"])
def test_two_photos_whose_golfers_do_not_match_are_refused_and_never_open_a_blank_back_nine(
    api, gemini, front, back, context, back_first
):
    gemini["answer"] = stitch_card(scores=TUCKER_FRONT + TUCKER_BACK, name="Tucker")
    photos = two_halves(front, back)

    refused = scan_two(api, *(photos[::-1] if back_first else photos), context)

    assert (refused.status_code, refused.json()) == (422, pair_failure("GOLFERS_DONT_MATCH", [1, 2]))
    assert gemini["calls"] == []


@pytest.mark.parametrize("back_name", ["Tucker", ""])
@pytest.mark.parametrize("missing", [(7, 12), (3,), (10, 17), (2, 4, 6, 11, 13, 15)])
def test_blank_holes_on_two_photos_stay_blank_and_move_no_other_score(api, back_name, missing):
    read = [None if hole in missing else score for hole, score in zip(FULL_ROUND, TUCKER_FRONT + TUCKER_BACK)]
    front, back = two_halves(
        [("Sam", SAM_FRONT), ("Tucker", read[:9])], [("Sam" if back_name else "", SAM_BACK), (back_name, read[9:])]
    )

    for first, second in [(front, back), (back, front)]:
        opened = scan_two(api, first, second)
        assert scanned_strokes(opened) == read
        assert {hole for (hole, _), message in review_messages(opened).items() if message == NO_SCORE} == set(missing)


@pytest.mark.parametrize("back_first", [False, True])
@pytest.mark.parametrize(("front", "back", "unread", "calls"), [
    (TUCKER_FRONT, [*NO_SCORES, 39], BACK_NINE, 1),
    ([*NO_SCORES, 39], TUCKER_BACK, FRONT_NINE, 1),
    (TUCKER_FRONT, [*TUCKER_BACK[:8], None], BACK_NINE, 0),
], ids=["only the back's total", "only the front's total", "a back row that may have slid"])
def test_a_side_with_no_score_left_is_refused_and_names_only_its_photo(api, gemini, front, back, unread, calls, back_first):
    photos = two_halves([("Tucker", front)], [("Tucker", back)])

    refused = scan_two(api, *(photos[::-1] if back_first else photos))

    unread_photo = 1 if (unread == FRONT_NINE) != back_first else 2
    assert (refused.status_code, refused.json()) == (422, pair_failure("HOLES_NOT_READ", [unread_photo], list(unread)))
    assert len(gemini["calls"]) == calls


def test_a_side_scored_to_par_without_its_pars_opens_with_blank_scores_and_says_why(api):
    front, back = two_halves([("Tucker", [0, 1, -1] * 3)], [("Tucker", [1, 0, -1] * 3)])
    back = "\n".join(line for line in back.splitlines() if "PAR" not in line)

    opened = scan_two(api, front, back, f"{SPLIT_SCORES}. scores written to par")

    assert scanned_strokes(opened) == [4, 5, 3] * 3 + NO_SCORES
    no_par = SCAN_REVIEW_REASONS["to_par_without_par"]
    assert {hole for (hole, _), message in review_messages(opened).items() if message == no_par} == set(BACK_NINE)


@pytest.mark.parametrize(("answer", "front_putts"), [
    (stitch_card(), STITCH_PUTTS[:9]),
    (stitch_card(scores=[9] * 18), [None, None, *STITCH_PUTTS[2:9]]),
    (RuntimeError("Gemini is down"), [None, None, *STITCH_PUTTS[2:9]]),
], ids=["a good answer is used", "a bad answer is ignored", "a failure is ignored"])
@pytest.mark.parametrize("back_first", [False, True])
def test_a_broken_side_asks_gemini_once_with_both_nines(api, gemini, answer, front_putts, back_first):
    gemini["answer"] = answer

    def rows(name, nine, putts, scores):
        return [(name, scores), ("", STITCH_SHOTS[nine]), ("", putts)]

    front = rows("Golfer", slice(0, 9), [None, None, *STITCH_PUTTS[2:9]], [None, None, *STITCH_SCORES[2:9]])
    photos = two_halves(front, rows("", slice(9, 18), STITCH_PUTTS[9:], STITCH_SCORES[9:]))

    scanned = scan_two(api, *(photos[::-1] if back_first else photos), STITCH_CONTEXT)

    assert scanned.status_code == 200, scanned.text
    [prompt] = gemini["calls"]
    sent = prompt.split("DATA TO MERGE:")[1]
    assert sent.index(photos[0]) < sent.index(photos[1])
    holes = scanned.json()["round"]["hole_scores"]
    assert [hole["putts"] for hole in holes] == [*front_putts, *STITCH_PUTTS[9:]]
    assert [hole["strokes"] for hole in holes][2:] == STITCH_SCORES[2:]
    assert [hole["strokes"] for hole in holes][:2] in ([None, None], STITCH_SCORES[:2])


@pytest.mark.parametrize("back_first", [False, True])
def test_two_photos_without_a_typed_name_ask_which_player_and_then_read_both_sides(api, back_first):
    alice = api.user("alice@example.com")
    photos = (BACK_PHOTO, FRONT_PHOTO) if back_first else (FRONT_PHOTO, BACK_PHOTO)

    asked = scan_two(api, *photos, "no putts recorded", golfer=alice)

    assert (asked.status_code, asked.json()["code"]) == (422, "choose_player")
    assert [[hole["strokes"] for hole in player["hole_scores"]] for player in asked.json()["players"]] == [
        SAM_FRONT + SAM_BACK, TUCKER_FRONT + TUCKER_BACK,
    ]
    chosen = scan_two(api, *photos, "no putts recorded. I am player 2", golfer=alice)
    assert scanned_strokes(chosen) == TUCKER_FRONT + TUCKER_BACK


def test_a_par_row_on_only_one_photo_keeps_the_scores_and_leaves_the_other_pars_blank(api):
    back = "\n".join(line for line in BACK_PHOTO.splitlines() if "PAR" not in line)

    scanned = scan_two(api, FRONT_PHOTO, back)

    assert scanned_strokes(scanned) == TUCKER_FRONT + TUCKER_BACK
    course = scanned.json()["round"]["course"]
    assert ([hole["par"] for hole in course["holes"]], course["par"]) == ([4] * 9 + [None] * 9, None)


@pytest.mark.parametrize("back_first", [False, True])
def test_a_back_nine_photo_without_a_label_column_needs_its_totals_to_tell_par_from_a_score_row(api, back_first):
    rows = [[*BACK_NINE, "IN", "TOT"], [*SAM_BACK, 53, 106], [*TUCKER_BACK, 39, 78], [4] * 9 + [36, 72]]
    with_totals = "\n".join(card_row(str(cells[0]), cells[1:]) for cells in rows)
    without_totals = "\n".join(card_row(str(cells[0]), cells[1:-1]) for cells in rows)
    order = -1 if back_first else 1

    read = scan_two(api, *(FRONT_PHOTO, with_totals)[::order])
    refused = scan_two(api, *(FRONT_PHOTO, without_totals)[::order])

    assert scanned_strokes(read) == TUCKER_FRONT + TUCKER_BACK
    assert (refused.status_code, refused.json()) == (422, pair_failure("GOLFERS_DONT_MATCH", [1, 2]))


@pytest.mark.parametrize("back_first", [False, True])
@pytest.mark.parametrize("label_column", [True, False])
def test_a_back_nine_photo_without_any_label_still_asks_which_player_and_names_no_tee_after_a_yardage(
    api, label_column, back_first
):
    alice = api.user("alice@example.com")
    yards = [410, 380, 170, 520, 390, 400, 160, 370, 510]
    header, *printed = FRONT_PHOTO.splitlines()
    front = "\n".join([header, card_row("Blue", [*yards, sum(yards)]), *printed])
    rows = [[*BACK_NINE, "IN", "TOT"], [*yards, sum(yards), 2 * sum(yards)], [4] * 9 + [36, 72], [*SAM_BACK, 53, 106], [*TUCKER_BACK, 39, 78]]
    back = "\n".join(card_row("", cells) if label_column else card_row(str(cells[0]), cells[1:]) for cells in rows)
    photos = (back, front) if back_first else (front, back)

    asked = scan_two(api, *photos, "no putts recorded", golfer=alice)
    assert (asked.status_code, asked.json()["code"]) == (422, "choose_player")
    assert [[hole["strokes"] for hole in player["hole_scores"]] for player in asked.json()["players"]] == [
        SAM_FRONT + SAM_BACK, TUCKER_FRONT + TUCKER_BACK,
    ]
    for player, scores in ((1, SAM_FRONT + SAM_BACK), (2, TUCKER_FRONT + TUCKER_BACK)):
        chosen = scan_two(api, *photos, f"no putts recorded. I am player {player}", golfer=alice)
        assert scanned_strokes(chosen) == scores
        assert [tee["color"] for tee in chosen.json()["round"]["course"]["tees"]] == ["BLUE"]


@pytest.mark.parametrize("indexes", [[4, 9, 8, 14, 11, 12, 10, 13, 3], [1, 2, 3, 5, 4, 7, 6, 9, 8]])
@pytest.mark.parametrize("context", ["no putts recorded. I am player 1", "no putts recorded. I am player 2", SPLIT_SCORES])
def test_a_handicap_row_without_a_label_never_stands_in_for_a_golfers_missing_row(api, context, indexes):
    rows = [[*BACK_NINE, "IN", "TOT"], [4] * 9 + [36, 72], [*indexes, None, None], [*TUCKER_BACK, 39, 78]]

    refused = scan_two(api, FRONT_PHOTO, "\n".join(card_row("", cells) for cells in rows), context)

    assert (refused.status_code, refused.json()) == (422, pair_failure("UNEVEN_NINES", [1, 2]))


def test_a_golfer_with_nine_different_scores_on_an_unlabeled_back_is_told_from_the_handicap_row_by_their_total(api):
    different = [4, 5, 6, 3, 7, 8, 2, 10, 9]
    rows = [[*BACK_NINE, "IN", "TOT"], [4] * 9 + [36, 72], [*SAM_BACK, 53, 106], [*different, 54, 93]]
    with_totals, without = (
        "\n".join(card_row("", cells) for cells in [*rows[:-1], last]) for last in (rows[-1], [*different, None, None])
    )

    assert scanned_strokes(scan_two(api, FRONT_PHOTO, with_totals)) == TUCKER_FRONT + different
    refused = scan_two(api, FRONT_PHOTO, without)
    assert (refused.status_code, refused.json()) == (422, pair_failure("UNEVEN_NINES", [1, 2]))


@pytest.mark.parametrize("second", ["the other side", ""])
def test_two_photos_are_always_eighteen_holes(api, gemini, monkeypatch, second):
    front, back = two_halves([("Tucker", TUCKER_FRONT)], [("Tucker", replaced(TUCKER_BACK, 3, None))])
    alice = api.user("alice@example.com")
    assert scanned_strokes(scan_two(api, front, back, golfer=alice)) == TUCKER_FRONT + replaced(TUCKER_BACK, 3, None)
    monkeypatch.setattr(scan, "parse_mistral_scorecard_rows", Mock(side_effect=AssertionError("the pair was parsed")))
    refusal = (422, {"detail": "Two photos make 18 holes. Remove one to scan 9 holes."})

    for said in ("9 holes played", "played nine holes", "９ holes played"):
        refused = scan_two(api, front, second and back, f"{SPLIT_SCORES}. {said}", golfer=alice)
        assert (refused.status_code, refused.json()) == refusal
    on_nine_holes = scan_two(api, front, second and back, golfer=alice, course_id=nine_hole_course(api, alice))
    assert (on_nine_holes.status_code, on_nine_holes.json()["detail"]) == (422, refusal[1]["detail"])
    assert "photos" not in on_nine_holes.json()["failure"]
    assert gemini["calls"] == []


@pytest.mark.parametrize("second", [BACK_PHOTO, "", "  "], ids=["back nine", "empty", "blank"])
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-real-token"}], ids=["no session", "junk token"])
def test_a_guest_can_not_scan_two_photos(api, scan_providers, monkeypatch, second, headers):
    monkeypatch.setattr(scan, "parse_mistral_scorecard_rows", Mock(side_effect=AssertionError("the pair was parsed")))

    for first in (FRONT_PHOTO, None):
        refused = scan_two(api, first, second, golfer={"headers": headers})
        assert (refused.status_code, refused.json()) == (401, {"detail": "Sign in to scan two photos."})
    assert scan_providers["ocr"] == []


def test_the_text_limit_covers_both_photos_together(api):
    alice = api.user("alice@example.com")
    half = scan_ocr.MAX_OCR_TEXT_CHARS // 2
    fits = scan_two(api, FRONT_PHOTO.ljust(half), BACK_PHOTO.ljust(half), golfer=alice)
    assert scanned_strokes(fits) == TUCKER_FRONT + TUCKER_BACK

    refused = scan_two(api, FRONT_PHOTO.ljust(half), BACK_PHOTO.ljust(half + 1), golfer=alice)

    too_long = pair_failure("OCR_TEXT_TOO_LONG", [1, 2])
    assert (refused.status_code, refused.json()) == (422, too_long | {"failure": too_long["failure"] | {"stage": "ocr"}})
    not_text = scan_two(api, FRONT_PHOTO, "\x00", golfer=alice)
    assert (not_text.status_code, not_text.json()) == (
        422, {"detail": "second_ocr_text must be plain text of at most 300000 characters."}
    )


def test_the_first_photo_is_read_once_when_only_the_second_text_is_sent(api, monkeypatch):
    reads = []

    async def read_front(self, file_path, **kwargs):
        reads.append(file_path)
        return {"pages": [{"markdown": FRONT_PHOTO}]}

    monkeypatch.setattr(scan_ocr.MistralOCRService, "ocr_file", read_front)

    scanned = scan_two(api, None, BACK_PHOTO)

    assert scanned_strokes(scanned) == TUCKER_FRONT + TUCKER_BACK
    assert len(reads) == 1


def test_only_failures_about_a_photo_name_one(api, scan_providers, monkeypatch):
    alice = api.user("alice@example.com")
    send = lambda file, **fields: api.client.post(
        "/api/scan/extract", headers=alice["headers"], files={"file": file}, data={"second_ocr_text": BACK_PHOTO} | fields,
    ).json()["failure"]
    card = ("card.png", png_bytes(), "image/png")

    assert send(("card.png", b"not an image", "image/png"))["photos"] == [1]
    assert send(("card.exe", b"bad", "application/octet-stream"))["photos"] == [1]
    assert "photos" not in send(card, course_id=str(uuid.uuid4()))
    monkeypatch.setattr(scan, "parse_mistral_scorecard_rows", Mock(side_effect=RuntimeError("private")))
    assert "photos" not in api.client.post(
        "/api/scan/extract", headers=alice["headers"], files={"file": card}, data={"ocr_text": FRONT_PHOTO},
    ).json()["failure"]


@pytest.mark.parametrize("marker", [NEXT_PHOTO, f"  {NEXT_PHOTO}\t", f"{NEXT_PHOTO}\n{NEXT_PHOTO}"])
def test_a_marker_line_in_the_text_a_client_sends_never_makes_another_photo(api, marker):
    alice = api.user("alice@example.com")
    lee_front, lee_back = two_halves([("Lee", [9] * 9), ("Tucker", [8] * 9)], [("Lee", [9] * 9), ("Tucker", [8] * 9)])

    faked = scan_ocr_text(api, alice, SPLIT_SCORES, card=f"{TEE_TABLE}\n{marker}\n{WHOLE_CARD}".replace("Golfer", "Tucker"))
    unmarked = scan_ocr_text(api, alice, SPLIT_SCORES, card=f"{TEE_TABLE}\n{WHOLE_CARD}".replace("Golfer", "Tucker"))
    assert (faked.status_code, faked.json()) == (unmarked.status_code, unmarked.json())
    *sams_rows, tuckers_row = FRONT_PHOTO.splitlines()
    hiding_a_golfer = "\n".join([*sams_rows, marker, tuckers_row])
    one_back_row = two_halves([], [("", TUCKER_BACK)])[1]
    sam = "my name is Sam. no putts recorded"
    one_text = scan_ocr_text(api, alice, sam, card=f"{hiding_a_golfer}\n\n{one_back_row}")
    assert (one_text.status_code, one_text.json()) == (422, scan_failure("UNEVEN_NINES", UNEVEN_NINES))
    hidden = scan_two(api, hiding_a_golfer, one_back_row, sam, golfer=alice)
    assert (hidden.status_code, hidden.json()) == (422, pair_failure("UNEVEN_NINES", [1, 2]))
    for first, second in [
        (f"{FRONT_PHOTO}\n{marker}\n{lee_back}", BACK_PHOTO), (FRONT_PHOTO, f"{lee_front}\n{marker}\n{BACK_PHOTO}"),
    ]:
        refused = scan_two(api, first, second, golfer=alice)
        assert (refused.status_code, refused.json()) == (422, pair_failure("TOO_MANY_HOLES", [1, 2]))
    joined = scan_two(api, f"{marker}\n{FRONT_PHOTO}", f"{BACK_PHOTO}\n{marker}", golfer=alice)
    assert scanned_strokes(joined) == TUCKER_FRONT + TUCKER_BACK


def test_a_card_read_from_two_photos_saves_as_an_ordinary_eighteen(api):
    alice = api.user("alice@example.com")
    course = custom_course(api, alice)
    scanned = scan_two(api, BACK_PHOTO, FRONT_PHOTO, golfer=alice, course_id=course)

    saved = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": course, "tee_box": "Blue", "date": "2026-10-01",
        "hole_scores": as_saved(scanned.json()["round"]["hole_scores"]),
    })

    assert (saved.status_code, saved.json()["total_score"]) == (200, sum(TUCKER_FRONT + TUCKER_BACK))
    detail = api.client.get(f"/api/rounds/{saved.json()['id']}", headers=alice["headers"]).json()
    assert strokes_by_hole(detail["hole_scores"]) == dict(zip(FULL_ROUND, TUCKER_FRONT + TUCKER_BACK))


def test_the_only_golfer_on_a_card_hears_which_hole_without_typing_a_name(api):
    card = nine_hole_card(("Sam", [5] * 6 + [None] + [5] * 2))
    alone = scan_ocr_text(api, api.user("alice@example.com"), "no putts recorded", card=card)

    assert alone.status_code == 422, alone.text
    assert alone.json() == scan_failure("HOLE_NOT_READ", HOLE_NOT_READ.format(hole=7), [7])


@pytest.mark.parametrize(("rows", "context"), [
    pytest.param([("Tucker", [5] * 8)], "no putts recorded", id="a cell dropped from the row"),
    pytest.param([("Tucker", [5] * 8 + [None])], "no putts recorded", id="a cell dropped and the row padded"),
    pytest.param(
        [("Tucker", [4, None, 6, 4, 7, 3, 5, 6, None])], "no putts recorded",
        id="a cell dropped and the row padded beside a blank hole",
    ),
    pytest.param([("Tucker", [5] * 8 + [40])], "no putts recorded", id="the total slid under hole 9"),
    pytest.param(
        [("Tucker", [5] * 3 + [None] + [5] * 5), ("Tucker", [6] * 4 + [None] + [6] * 4)], "no putts recorded", id="two rows match",
    ),
    pytest.param(
        [("Tucker", [2] * 9), ("Sam", [5] * 7 + [None, 5])],
        "name on putts row. row order: putts, score", id="the score row is a neighbour's",
    ),
    pytest.param(
        [("Tucker", [5] * 9), ("", [6] * 9), ("", [7] * 7 + [None, 7])],
        "name on shots to green row. row order: shots to green, putts, score", id="the rows don't add up to one golfer",
    ),
    pytest.param(
        [("Tucker", [3] * 9), ("", [2] * 9), ("Sam", [5] * 7 + [None, 5])],
        "name on shots to green row. row order: shots to green, putts, score", id="a neighbour's row that happens to add up",
    ),
    pytest.param(
        [("Tucker", [3] * 9), ("", [2] * 9), ("", [5] * 3 + [6] * 4 + [None, 6])],
        "name on shots to green row. row order: shots to green, putts, score", id="only a few holes add up",
    ),
    pytest.param(
        [
            ("Tucker", [None] * 3 + [3] * 6), ("", [5] * 3 + [2] * 2 + [None] * 3 + [2]),
            ("", [5] * 5 + [None] * 3 + [5]),
        ],
        "name on shots to green row. row order: shots to green, putts, score",
        id="half the holes only add up if unread shots to green count as zero",
    ),
    pytest.param(
        [("Tucker", [5, 5, None, 5, 5, 5, 5, 5, 40])], "no putts recorded", id="a hole blank and the total slid under hole 9",
    ),
])
def test_no_hole_is_named_unless_the_row_is_surely_the_golfers(api, rows, context):
    failed = scan_ocr_text(
        api, api.user("alice@example.com"), f"my name is Tucker. {context}", card=nine_hole_card(*rows)
    )

    assert failed.status_code == 422, failed.text
    reason, message = (
        ("DIFFERENT_NAME_ON_SCORES", DIFFERENT_NAME_ON_SCORES) if any(name == "Sam" for name, _ in rows)
        else ("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)
    )
    assert failed.json() == scan_failure(reason, message)


@pytest.mark.parametrize(("shots", "scores", "opened"), [
    ([3] * 9, [1, *[None] * 7, 1], False),
    ([3] * 9, [1, None, None, None, 1, None, None, None, 1], True),
    ([1] * 5 + [3] * 4, [1] * 5 + [None, 1, 1, 1], True),
], ids=["two holes add up", "three holes add up", "birdies written without a minus"])
def test_blank_holes_need_three_holes_that_add_up_to_the_golfers_shots_and_putts(api, shots, scores, opened):
    card = nine_hole_card(("Tucker", shots), ("", [2] * 9), ("", scores))

    scanned = scan_ocr_text(
        api, api.user("alice@example.com"), f"{ROWS_BELOW_THE_NAME}. scores written to par", card=card
    )

    if not opened:
        assert scanned.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)
        return
    assert scanned.status_code == 200, scanned.text
    strokes = [shots_to_green + 2 for shots_to_green in shots]
    assert strokes_by_hole(scanned.json()["round"]["hole_scores"]) == dict(zip(FRONT_NINE, strokes))
    assert set(marked(scanned)) == {hole for hole, score in zip(FRONT_NINE, scores) if score is None}


def test_a_golfer_named_on_the_card_is_not_told_to_enter_their_name(api):
    front = nine_hole_card(("Tucker", [5] * 5), ("Sam", [6] * 9))
    back = "\n".join([card_row("HOLE", BACK_NINE), card_row("PAR", [4] * 9), card_row("Tucker", [5] * 5), card_row("Sam", [6] * 9)])
    failed = scan_ocr_text(
        api, api.user("alice@example.com"), "my name is Tucker. no putts recorded", card=f"{front}\n\n{back}"
    )

    assert failed.status_code == 422, failed.text
    assert failed.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


def test_scores_to_par_on_a_card_without_pars_are_not_blamed_on_the_name(api):
    card = "\n".join([card_row("HOLE", FRONT_NINE), card_row("", [1, 0, 1, 2, 1, 0, 1, 1, 2])])
    failed = scan_ocr_text(
        api, api.user("alice@example.com"), "my name is Tucker. scores written to par. no putts recorded", card=card
    )

    assert failed.status_code == 422, failed.text
    assert failed.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


@pytest.mark.parametrize("strokes", [[5] * 8, [5] * 17, [5] * 10])
def test_a_card_without_a_table_is_read_only_with_one_score_for_every_hole(api, strokes):
    lines = [" ".join(["HOLE", *map(str, FULL_ROUND)]), " ".join(["PAR"] + ["4"] * 18)]
    card = lambda scores: "\n".join([*lines, " ".join(["Tucker", *map(str, scores)]), " ".join(["Sam"] + ["7"] * 18)])
    scan = lambda scores: scan_ocr_text(
        api, api.user(f"{uuid.uuid4()}@example.com"), "my name is Tucker. no putts recorded", card=card(scores)
    )

    assert stitched_rows(scan([5] * 18))[0] == [5] * 18
    assert scan(strokes).json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


@pytest.mark.parametrize(("putts", "label", "scores", "read"), [
    ([2] * 9, "", [0, 1, 0, 1, 0, 1, 0, 1, 0, 4], [4, 5, 4, 5, 4, 5, 4, 5, 4]),
    ([2] * 9, "", [0, 1, 0, 1, 0, 1, 0, 1, 0, 6], None),
    ([2] * 8, "", [0, 1, 0, 1, 0, 1, 0, 1, 0], None),
    ([2] * 9, "Sam", [0, 1, 0, 1, 0, 1, 0, 1, 0], None),
], ids=["the total is the sum", "a tenth value", "a putt is missing", "another golfer's score"])
def test_rows_without_a_table_are_read_only_when_each_one_is_complete_and_the_golfers(api, putts, label, scores, read):
    lines = [("HOLE", FRONT_NINE), ("PAR", [4] * 9), ("Tucker", [2] * 9), ("", putts), (label, scores)]
    card = "\n".join(" ".join([name, *map(str, values)]).strip() for name, values in lines)

    scanned = scan_ocr_text(
        api, api.user("alice@example.com"), f"{ROWS_BELOW_THE_NAME}. scores written to par", card=card
    )

    if read is None:
        failure = ("DIFFERENT_NAME_ON_SCORES", DIFFERENT_NAME_ON_SCORES) if label else (
            "UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)
        assert scanned.json() == scan_failure(*failure)
        return
    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0] == read


@pytest.mark.parametrize("table", [True, False], ids=["table", "no table"])
@pytest.mark.parametrize(("below", "putts"), [
    ([("Sam putts", [4] * 9)], [None] * 9),
    ([("Sam", [4] * 9), ("", [1] * 9)], [None] * 9),
    ([("Sam", [7] * 3), ("", [1] * 9)], [None] * 9),
    ([("Sam", []), ("", [1] * 9)], [None] * 9),
    ([("Sam", []), ("Putts", [1] * 9)], [None] * 9),
    ([("Sam", [4] * 9), ("Putts", [1] * 9)], [None] * 9),
    ([("", [2] * 9), ("Sam", [4] * 9)], [2] * 9),
    ([("Putts", [2] * 9)], [2] * 9),
    ([("Tucker putts", [2] * 9)], [2] * 9),
], ids=["another golfer's putts", "another golfer's two rows", "another golfer's sparse row", "another golfer's name alone", "putts label under another golfer's name", "putts label under another golfer's scores", "own putts first", "a putts label", "own name again"])
def test_putts_are_never_taken_from_another_golfer_when_the_form_has_no_row_order(api, table, below, putts):
    rows = [("Tucker", [5] * 9), *below]
    lines = [("HOLE", FRONT_NINE), ("PAR", [4] * 9), *rows]
    text = "\n".join(" ".join([name, *map(str, values)]).strip() for name, values in lines)

    scanned = scan_ocr_text(
        api, api.user("alice@example.com"), "my name is Tucker. nine holes played",
        card=nine_hole_card(*rows) if table else text,
    )

    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0] == [5] * 9
    assert [hole["putts"] for hole in scanned.json()["round"]["hole_scores"]] == putts


def test_a_score_row_below_another_golfers_name_is_refused(api):
    card = nine_hole_card(("Tucker", [3] * 9), ("", [2] * 9), ("Sam", []), ("", [5] * 9))

    refused = scan_ocr_text(api, api.user("alice@example.com"), ROWS_BELOW_THE_NAME, card=card)

    assert refused.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


def test_a_card_without_a_table_also_says_the_score_row_has_a_different_name(api):
    card = "\n".join(["HOLE 1 2 3 4 5 6 7 8 9", "PAR 4 4 4 4 4 4 4 4 4", "Tucker 3 3 3 3 3 3 3 3 3",
                      "2 2 2 2 2 2 2 2 2", "Sam 5 5 5 5 5 5 5 5 5"])

    refused = scan_ocr_text(api, api.user("alice@example.com"), ROWS_BELOW_THE_NAME, card=card)

    assert refused.json() == scan_failure("DIFFERENT_NAME_ON_SCORES", DIFFERENT_NAME_ON_SCORES)


def test_another_name_on_the_putts_row_is_not_blamed_on_the_score_row(api):
    card = nine_hole_card(("Tucker", [3] * 9), ("Sam putts", [2] * 9), ("", [5] * 9))

    refused = scan_ocr_text(api, api.user("alice@example.com"), ROWS_BELOW_THE_NAME, card=card)

    assert refused.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


def test_a_blank_score_is_not_joined_by_another_golfers_putts(api):
    read = [5] * 6 + [None] + [5] * 2
    card = nine_hole_card(("Tucker", read), ("Sam putts", [4] * 9))

    scanned = scan_ocr_text(api, api.user("alice@example.com"), "my name is Tucker. 9 holes played", card=card)

    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0] == read
    assert [hole["putts"] for hole in scanned.json()["round"]["hole_scores"]] == [None] * 9


@pytest.mark.parametrize(("rows", "context"), [
    (["Tucker", "Sam 6 6 6 6 6 6 6 6 6"], "no putts recorded"),
    (["Sam 6 6 6 6 6 6 6 6 6", "2 2 2 2 2 2 2 2 2", "Tucker"], "no putts recorded"),
    (["Tucker 3 3 3 3 3 3 3 3 3", "2 2 2 2 2 2 2 2 2", "Sam 5 5 5 5 5 5 5 5 5"],
     "first row is shots to green, second row is putts, third row is score"),
    (["Tucker"], "no putts recorded"),
    (["Tucker", "Sam", "6 6 6 6 6 6 6 6 6"], "no putts recorded"),
    (["Tucker", "Sam 7 7 7", "6 6 6 6 6 6 6 6 6"], "no putts recorded"),
    (["Tucker", "Sam", "Score 6 6 6 6 6 6 6 6 6"], "no putts recorded"),
    (["Tucker", "Sam", "Score 6 6 6 6 6 6 6 6 6"], "putts recorded"),
    (["Tucker 3 3 3 3 3 3 3 3 3", "2 2 2 2 2 2 2 2 2", "5 5", "Sam 6 6 6 6 6 6 6 6 6"],
     "name on shots to green row. row order: shots to green, putts, score"),
    (["Tucker 3 3 3 3 3 3 3 3 3", "2 2 2 2 2 2 2 2 2", "5 5"],
     "name on shots to green row. row order: shots to green, putts, score"),
], ids=["the next line", "the lines above", "the third row", "only the par row", "a name on its own line", "a name with three scores", "a score label under another name", "a score label when putts are recorded", "past an unread score row", "putts beside an unread score row"])
def test_text_without_a_table_never_gives_a_golfer_scores_from_a_row_that_is_not_theirs(api, rows, context):
    card = "\n".join(["HOLE 1 2 3 4 5 6 7 8 9", "PAR 4 4 4 4 4 4 4 4 4", *rows])

    refused = scan_ocr_text(
        api, api.user("alice@example.com"), f"my name is Tucker. {context}. nine holes played", card=card
    )

    assert refused.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


def test_a_number_beside_the_name_above_the_scores_does_not_cost_the_card(api):
    card = nine_hole_card(("Tucker", [None] * 8 + [3]), ("Tucker", [5] * 9))

    opened = scan_ocr_text(api, api.user("alice@example.com"), "my name is Tucker. no putts recorded", card=card)

    assert opened.status_code == 200, opened.text
    assert strokes_by_hole(opened.json()["round"]["hole_scores"]) == front_nine_only([5] * 9)


def test_shots_to_green_with_a_blank_are_not_read_as_scores_when_the_form_has_no_score_row(api):
    card = nine_hole_card(("Tucker", [3] * 6 + [None] + [3] * 2))

    refused = scan_ocr_text(
        api, api.user("alice@example.com"),
        "my name is Tucker. name on shots to green row. row order: shots to green. no putts recorded", card=card,
    )

    assert refused.json() == scan_failure("HOLE_NOT_READ", HOLE_NOT_READ.format(hole=7), [7])


def test_a_golfers_name_signed_below_the_scores_does_not_cost_the_card(api):
    signed = nine_hole_card(("Tucker", [5] * 6 + [None] + [5] * 2)) + "\n| Tucker |\n" + card_row("Tucker", [None] * 9)
    opened = scan_ocr_text(api, api.user("alice@example.com"), "my name is Tucker. no putts recorded", card=signed)

    assert opened.status_code == 200, opened.text
    assert strokes_by_hole(opened.json()["round"]["hole_scores"]) == front_nine_only([5] * 6 + [None] + [5] * 2)


@pytest.mark.parametrize("short", ["score", "putts"])
@pytest.mark.parametrize(("label", "accepted"), [("Sam", False), ("Tucker", True), ("", True)])
def test_a_dropped_cell_is_never_repaired_with_another_golfers_row(api, short, label, accepted):
    shots, putts, scores = [3, 2, 3, 4, 1, 3, 2, 3, 5], [2, 1, 2, 2, 2, None, 2, 1, 2], [5, 3, 5, 6, 3, 7, 4, 4, 7]
    card = nine_hole_card(
        ("Tucker", shots),
        ("", putts[:3] + putts[4:] if short == "putts" else putts),
        (label, scores[:3] + scores[4:] if short == "score" else scores),
    )

    scanned = scan_ocr_text(
        api, api.user("alice@example.com"),
        "my name is Tucker. name on shots to green row. row order: shots to green, putts, score. nine holes played",
        card=card,
    )

    if not accepted:
        assert scanned.status_code == 422, scanned.text
        assert scanned.json() == scan_failure("DIFFERENT_NAME_ON_SCORES", DIFFERENT_NAME_ON_SCORES)
        return
    assert scanned.status_code == 200, scanned.text
    assert [hole["strokes"] for hole in scanned.json()["round"]["hole_scores"]] == scores


def test_an_unread_hole_in_another_golfers_row_is_never_named(api):
    card = nine_hole_card(("Sam", [5] * 7 + [None, 5]))
    failed = scan_ocr_text(api, api.user("alice@example.com"), "my name is Tucker. no putts recorded", card=card)

    assert failed.status_code == 422, failed.text
    assert failed.json() == scan_failure("PLAYER_NAME_NOT_FOUND", PLAYER_NAME_NOT_FOUND)


def test_a_named_golfers_nine_on_a_split_out_in_card_is_read(api, scan_providers):
    alice = api.user("alice@example.com")

    def split_card(tucker_front, tucker_back):
        def row(label, values):
            return "| " + " | ".join([label, *values]) + " |"
        pars = ["4", "4", "3", "5", "4", "4", "3", "5", "4", "36"]
        blank = [""] * 10
        return "\n".join([
            row("Hole", [*map(str, range(1, 10)), "Out"]), "|---|" + "---|" * 10, row("Par", pars),
            row("Sam", blank), row("Tucker", tucker_front), "",
            row("Hole", [*map(str, range(10, 19)), "In"]), "|---|" + "---|" * 10, row("Par", pars),
            row("Sam", blank), row("Tucker", tucker_back),
        ])

    def extract(card: str, context: str):
        return api.client.post("/api/scan/extract", headers=alice["headers"], files=upload(),
                               data={"ocr_text": card, "user_context": context})

    nine = ["4", "5", "3", "5", "4", "5", "3", "6", "4", "39"]
    strokes = [4, 5, 3, 5, 4, 5, 3, 6, 4]
    played = "my name is Tucker. no putts recorded. 9 holes played"

    front = extract(split_card(nine, [""] * 10), played)
    assert front.status_code == 200, front.text
    assert [(h["hole_number"], h["strokes"]) for h in front.json()["round"]["hole_scores"]] == list(zip(range(1, 10), strokes))

    back = extract(split_card([""] * 10, nine), played)
    assert back.status_code == 200, back.text
    assert [(h["hole_number"], h["strokes"]) for h in back.json()["round"]["hole_scores"]] == list(zip(range(10, 19), strokes))

    eighteen = extract(split_card(nine, [""] * 10), "my name is Tucker. no putts recorded")
    assert eighteen.json() == scan_failure("UNEVEN_NINES", UNEVEN_NINES)


def test_scan_error_message_matches_what_was_detected(api, scan_providers):
    alice = api.user("alice@example.com")

    def extract(ocr_text: str, name: str):
        return api.client.post(
            "/api/scan/extract", headers=alice["headers"], files=upload(),
            data={"ocr_text": ocr_text, "user_context": f"my name is {name}. no putts recorded"},
        )

    nobody = extract(EAGLE_VINES_WITH_INITIALS, "Zed")
    assert nobody.status_code == 422, nobody.text
    assert nobody.json() == scan_failure("PLAYER_NAME_NOT_FOUND", PLAYER_NAME_NOT_FOUND)

    unreadable = extract(INCOMPLETE_FULL_ROW, "Tucker")
    assert unreadable.status_code == 422, unreadable.text
    assert unreadable.json() == scan_failure("UNREADABLE_SCORE_ROWS", UNREADABLE_SCORE_ROWS)


def scores_only_card(scores=STITCH_SCORES) -> str:
    return "\n".join(stitch_card(scores=scores).splitlines()[:3])


def dropped(values, index: int) -> list:
    return [*values[:index], *values[index + 1:], None]


def replaced(values, index: int, value) -> list:
    return [*values[:index], value, *values[index + 1:]]


def stitched_rows(response) -> tuple:
    holes = response.json()["round"]["hole_scores"]
    return tuple([hole[field] for hole in holes] for field in ("strokes", "shots_to_green", "putts"))


@pytest.mark.parametrize(("under_18", "under_in", "back"), [
    ("", 44, [*STITCH_SCORES[9:17], None]),
    ("", "", [None] * 9),
    ("", 4, [None] * 9),
    (18, 36, [None] * 9),
], ids=["the total is under IN", "no total", "a score is under IN", "both totals are one column early"])
def test_a_blank_last_hole_keeps_its_nine_only_when_a_printed_total_shows_the_row_did_not_slide(
    api, gemini, under_18, under_in, back
):
    lines = scores_only_card(replaced(STITCH_SCORES, 17, None)).splitlines()
    cells = lines[2].split("|")
    cells[-4:-2] = [str(under_18), str(under_in)]
    card = "\n".join([*lines[:2], "|".join(cells)])

    scanned = scan_ocr_text(api, api.user("alice@example.com"), "my name is Golfer. no putts recorded", card=card)

    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0] == STITCH_SCORES[:9] + back
    blank = {hole for hole, score in zip(BACK_NINE, back) if score is None}
    assert {hole for (hole, _), message in review_messages(scanned).items() if message == NO_SCORE} == blank
    assert gemini["calls"] == []


@pytest.mark.parametrize(("front", "back", "kept"), [
    ([None, 5, *STITCH_SCORES[2:9]], STITCH_SCORES[9:], False),
    (replaced([6, 4, *STITCH_SCORES[2:9]], 7, None), STITCH_SCORES[9:], False),
    (replaced([9, *STITCH_SCORES[1:9]], 7, None), STITCH_SCORES[9:], True),
    ([6, 4, *STITCH_SCORES[2:9]], replaced(STITCH_SCORES[9:], 3, None), True),
], ids=[
    "a score is one hole off", "two scores disagree", "one score disagrees where it is", "the blank is on the other nine",
])
def test_a_blank_that_may_hide_a_moved_score_leaves_its_nine_blank(api, gemini, front, back, kept):
    def filled(scores, start):
        return [STITCH_SCORES[start + n] if score is None else score for n, score in enumerate(scores)]

    gemini["answer"] = ""

    scanned = scan_ocr_text(api, api.user("alice@example.com"), STITCH_CONTEXT, card=stitch_card(scores=front + back))

    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0] == [*(filled(front, 0) if kept else [None] * 9), *filled(back, 9)]


def test_blank_holes_are_refused_when_the_hole_header_is_narrower_than_the_rows(api, gemini):
    header, *rows = scores_only_card().splitlines()
    card = "\n".join([header.replace("| OUT ", ""), *rows])

    refused = scan_ocr_text(api, api.user("alice@example.com"), "my name is Golfer. no putts recorded", card=card)

    assert refused.status_code == 422, refused.text


@pytest.mark.parametrize("first", [
    {"putts": dropped(STITCH_PUTTS, 3)},
    {"scores": [*STITCH_SCORES[:3], *STITCH_SCORES[4:9], 6, *STITCH_SCORES[9:]]},
    {"putts": [*STITCH_PUTTS[:3], *STITCH_PUTTS[4:9], 2, *STITCH_PUTTS[9:]]},
    {"scores": replaced(STITCH_SCORES, 4, 1), "putts": replaced(STITCH_PUTTS, 16, 3)},
], ids=["putts leave a gap", "scores", "putts fill every hole", "a score below its putts"])
def test_a_shifted_row_is_corrected_by_the_stitched_table(api, gemini, first):
    gemini["answer"] = stitch_card()

    scanned = scan_ocr_text(api, api.user("alice@example.com"), STITCH_CONTEXT, card=stitch_card(**first))

    assert scanned.status_code == 200, scanned.text
    assert len(gemini["calls"]) == 1
    assert stitched_rows(scanned) == (STITCH_SCORES, STITCH_SHOTS, STITCH_PUTTS)


@pytest.mark.parametrize("answer", [
    stitch_card(scores=replaced(STITCH_SCORES, 0, STITCH_SCORES[0] + 1)),
    stitch_card(shots=replaced(STITCH_SHOTS, 0, 2), putts=replaced(STITCH_PUTTS, 0, 3)),
    stitch_card(shots=replaced(STITCH_SHOTS, 0, None), putts=replaced(STITCH_PUTTS, 0, None)),
    stitch_card(shots=replaced(STITCH_SHOTS, 16, None), putts=replaced(STITCH_PUTTS, 16, None)),
    stitch_card(scores=replaced(STITCH_SCORES, 8, STITCH_SCORES[8] + 1)),
    stitch_card(putts=replaced(replaced(replaced(STITCH_PUTTS, 11, None), 8, 4), 16, 2)),
    stitch_card(name=""),
    "",
    RuntimeError("provider down"),
], ids=["score changed", "breakdown changed", "settled values lost", "doubtful values lost", "score still wrong", "no fewer doubts", "name lost", "empty", "provider down"])
def test_a_stitched_table_that_changes_settled_holes_is_ignored(api, gemini, answer):
    putts = replaced(replaced(replaced(STITCH_PUTTS, 11, None), 8, 4), 16, 3)
    card, golfer = stitch_card(putts=putts), api.user("alice@example.com")
    alone = scan_ocr_text(api, golfer, STITCH_CONTEXT, card=card)
    gemini["answer"] = answer

    scanned = scan_ocr_text(api, golfer, STITCH_CONTEXT, card=card)

    assert scanned.status_code == 200, scanned.text
    assert len(gemini["calls"]) == 2
    assert scanned.json() == alone.json()
    assert stitched_rows(scanned)[2][11] is None


def test_a_score_is_not_changed_when_the_golfer_was_not_matched_by_name(api, gemini):
    shifted = [*STITCH_SCORES[:3], *STITCH_SCORES[4:9], 6, *STITCH_SCORES[9:]]
    gemini["answer"] = stitch_card()

    scanned = scan_ocr_text(
        api, api.user("alice@example.com"), STITCH_CONTEXT.removeprefix("my name is Golfer. "),
        card=stitch_card(scores=shifted),
    )

    assert scanned.status_code == 200, scanned.text
    assert len(gemini["calls"]) == 1
    assert stitched_rows(scanned)[0] == shifted


def test_a_missing_value_does_not_let_the_stitched_table_change_the_score(api, gemini):
    gaps = [None if index < 10 else putts for index, putts in enumerate(STITCH_PUTTS)]
    gemini["answer"] = stitch_card(
        scores=replaced(STITCH_SCORES, 0, STITCH_SCORES[0] + 1), putts=replaced(STITCH_PUTTS, 0, STITCH_PUTTS[0] + 1),
    )

    scanned = scan_ocr_text(api, api.user("alice@example.com"), STITCH_CONTEXT, card=stitch_card(putts=gaps))

    assert scanned.status_code == 200, scanned.text
    assert len(gemini["calls"]) == 1
    assert stitched_rows(scanned) == (STITCH_SCORES, STITCH_SHOTS, gaps)


def test_a_slow_gemini_leaves_the_first_read(api, gemini, monkeypatch):
    monkeypatch.setattr(gemini_table_merger, "MERGE_TIMEOUT_SECONDS", 0.05)
    gemini.update(answer=stitch_card(), delay=5)
    putts = dropped(STITCH_PUTTS, 3)

    scanned = scan_ocr_text(api, api.user("alice@example.com"), STITCH_CONTEXT, card=stitch_card(putts=putts))

    assert scanned.status_code == 200, scanned.text
    assert len(gemini["calls"]) == 1
    assert stitched_rows(scanned)[2] == putts


def test_a_failed_read_is_rescued_only_by_a_readable_table(api, gemini):
    golfer = api.user("alice@example.com")
    context = "my name is Golfer. scores written as raw strokes. no putts recorded"
    unreadable = scores_only_card([None] * 18)
    still_unread = replaced(replaced(STITCH_SCORES, 8, None), 17, None)
    refusals = []
    for answer in (scores_only_card(still_unread), scores_only_card().replace("Golfer", "")):
        gemini["answer"] = answer
        refusals.append(scan_ocr_text(api, golfer, context, card=unreadable))
    gemini["answer"] = scores_only_card()
    rescued = scan_ocr_text(api, golfer, context, card=unreadable)

    assert [refused.status_code for refused in refusals] == [422, 422]
    assert {refused.json()["failure"]["reason"] for refused in refusals} == {"UNREADABLE_SCORE_ROWS"}
    assert rescued.status_code == 200, rescued.text
    assert stitched_rows(rescued)[0] == STITCH_SCORES
    assert len(gemini["calls"]) == 3


def test_several_blank_holes_ask_gemini_once_and_a_good_answer_fills_them(api, gemini):
    golfer = api.user("alice@example.com")
    context = "my name is Golfer. scores written as raw strokes. no putts recorded"
    blanks = replaced(replaced(STITCH_SCORES, 1, None), 13, None)
    read = []
    for answer in (blanks, replaced(blanks, 1, STITCH_SCORES[1]), replaced(STITCH_SCORES, 0, 9), STITCH_SCORES):
        gemini["answer"] = scores_only_card(answer)
        scanned = scan_ocr_text(api, golfer, context, card=scores_only_card(blanks))
        assert scanned.status_code == 200, scanned.text
        read.append(stitched_rows(scanned)[0])

    assert read == [blanks, replaced(blanks, 1, STITCH_SCORES[1]), blanks, STITCH_SCORES]
    assert len(gemini["calls"]) == 4


def test_a_stitched_table_with_a_row_still_shifted_is_ignored(api, gemini):
    first = [putts + 1 for putts in STITCH_PUTTS]
    gemini["answer"] = stitch_card(putts=[*STITCH_PUTTS[:9], *first[9:]])

    scanned = scan_ocr_text(api, api.user("alice@example.com"), STITCH_CONTEXT, card=stitch_card(putts=first))

    assert scanned.status_code == 200, scanned.text
    assert len(gemini["calls"]) == 1
    assert stitched_rows(scanned)[2] == first


def test_gemini_is_not_called_when_the_golfer_or_one_hole_is_the_problem(api, gemini):
    golfer = api.user("alice@example.com")
    gemini["answer"] = stitch_card()
    two_golfers = stitch_card() + "\n" + "\n".join(
        stitch_card(name="Friend", putts=dropped(STITCH_PUTTS, 3)).splitlines()[2:]
    )
    nameless = STITCH_CONTEXT.removeprefix("my name is Golfer. ")

    choose = scan_ocr_text(api, golfer, nameless, card=two_golfers)
    chosen = scan_ocr_text(api, golfer, f"{nameless}. I am player 2", card=two_golfers)
    absent = scan_ocr_text(api, golfer, "my name is Zed. no putts recorded", card=scores_only_card())
    one_blank = scan_ocr_text(
        api, golfer, "my name is Golfer. no putts recorded", card=scores_only_card(replaced(STITCH_SCORES, 4, None))
    )

    assert choose.json()["code"] == "choose_player"
    assert chosen.status_code == 200, chosen.text
    assert stitched_rows(chosen)[2] == dropped(STITCH_PUTTS, 3)
    assert absent.json()["failure"]["reason"] == "PLAYER_NAME_NOT_FOUND"
    assert one_blank.status_code == 200, one_blank.text
    assert stitched_rows(one_blank)[0] == replaced(STITCH_SCORES, 4, None)
    assert gemini["calls"] == []


def short_row(card: str, line: int, cell: int) -> str:
    lines = card.splitlines()
    cells = lines[line].strip("|").split("|")
    lines[line] = "|" + "|".join(cells[:cell] + cells[cell + 1:]) + "|"
    return "\n".join(lines)


@pytest.mark.parametrize("card", [
    stitch_card(putts=replaced(STITCH_PUTTS, 3, None)),
    stitch_card(putts=replaced(STITCH_PUTTS, 0, STITCH_PUTTS[0] + 1)),
], ids=["the places disagree about one hole", "no place adds up"])
def test_a_nine_whose_dropped_score_fits_several_places_is_blank_and_the_other_is_kept(api, gemini, card):
    scanned = scan_ocr_text(
        api, api.user("alice@example.com"), STITCH_CONTEXT, card=short_row(card, line=2, cell=4)
    )

    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0] == [None] * 9 + STITCH_SCORES[9:]
    assert all(review_messages(scanned)[hole, "strokes"] == NO_SCORE for hole in FRONT_NINE)


@pytest.mark.parametrize(("answer", "front"), [
    (stitch_card(), STITCH_SCORES[:9]),
    (stitch_card(scores=dropped(STITCH_SCORES[:9], 3) + STITCH_SCORES[9:]), [None] * 9),
    (stitch_card(scores=replaced(STITCH_SCORES, 0, STITCH_SCORES[0] + 1)), [None] * 9),
], ids=["the answer adds up", "the answer slides the row", "one hole does not add up"])
def test_a_stitched_table_fills_a_blank_nine_only_when_every_hole_adds_up(api, gemini, answer, front):
    gemini["answer"] = answer
    card = short_row(stitch_card(putts=replaced(STITCH_PUTTS, 3, None)), line=2, cell=4)

    scanned = scan_ocr_text(api, api.user("alice@example.com"), STITCH_CONTEXT, card=card)

    assert scanned.status_code == 200, scanned.text
    assert len(gemini["calls"]) == 1
    assert stitched_rows(scanned)[0] == front + STITCH_SCORES[9:]


def test_a_worked_out_score_neither_blocks_nor_settles_the_stitched_table(api, gemini):
    unread = {"shots": replaced(STITCH_SHOTS, 15, None), "putts": replaced(STITCH_PUTTS, 15, None)}
    card = short_row(stitch_card(**unread), line=2, cell=4)
    printed = replaced(STITCH_SCORES, 3, STITCH_SCORES[3] + 1)
    gemini["answer"] = stitch_card(scores=printed)

    scanned = scan_ocr_text(api, api.user("alice@example.com"), STITCH_CONTEXT, card=card)

    assert scanned.status_code == 200, scanned.text
    assert len(gemini["calls"]) == 1
    assert stitched_rows(scanned)[0] == printed
    assert review_messages(scanned)[4, "strokes"] == BREAKDOWN


CLEAN_CARDS_WORKED_OUT = {
    "franklin_canyon_g": {4: ["shots_to_green"]},
    "half_moon_bay_t": {9: ["putts"], 14: ["shots_to_green"]},
}


@pytest.mark.parametrize("case_id", sorted(FIXTURE_MINIMUMS))
def test_a_clean_card_marks_only_the_values_that_had_to_be_worked_out(api, mistral_capture, case_id):
    _case, extract = extract_case(api, mistral_capture, case_id)

    assert extract.status_code == 200, extract.text
    assert marked(extract) == CLEAN_CARDS_WORKED_OUT.get(case_id, {})


@pytest.mark.parametrize(("hole", "field", "worked_out", "putts_level"), [
    (9, "putts", 3, "medium"), (14, "shots_to_green", 6, "high"),
])
def test_a_misread_score_leaves_the_value_worked_out_from_it_marked_and_ringed(
    api, mistral_capture, hole, field, worked_out, putts_level
):
    cell = hole if hole < 10 else hole + 2

    def one_over(tables):
        score = cell_at(tables, 0, 13, cell)
        score.string = str(int(score.get_text()) + 1)

    mistral_capture["damage"] = one_over
    case, extract = extract_case(api, mistral_capture, "half_moon_bay_t")

    assert extract.status_code == 200, extract.text
    holes = {h["hole_number"]: h for h in extract.json()["round"]["hole_scores"]}
    assert holes[hole]["strokes"] == case.expected["strokes"][hole] + 1
    assert holes[hole][field] == worked_out
    assert marked(extract)[hole] == [field]
    assert strokes_level(extract, hole) != "high"
    assert level_of(extract, hole, "putts") == putts_level
    assert review_messages(extract)[hole, "strokes"] == WORKED_OUT


def scan_stitch(api, context=STITCH_CONTEXT, **rows):
    return scan_ocr_text(api, api.user("alice@example.com"), context, card=stitch_card(**rows))


def test_a_blank_score_is_filled_from_its_shots_and_putts_marked_and_ringed(api, gemini):
    scanned = scan_stitch(api, scores=replaced(STITCH_SCORES, 3, None))

    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0] == STITCH_SCORES
    assert marked(scanned) == {4: ["strokes"]}
    assert strokes_level(scanned, 4) != "high"
    assert review_messages(scanned)[4, "strokes"] == WORKED_OUT
    assert NO_SCORE not in review_messages(scanned).values()
    assert gemini["calls"] == []


def test_a_blank_score_on_a_to_par_card_is_filled_with_the_strokes_not_the_to_par(api, mistral_capture):
    mistral_capture["damage"] = with_blank_cells((0, 13, 2))
    case, extract = extract_case(api, mistral_capture, "half_moon_bay_t")

    assert extract.status_code == 200, extract.text
    assert strokes_by_hole(extract.json()["round"]["hole_scores"]) == case.expected["strokes"]
    assert marked(extract) == CLEAN_CARDS_WORKED_OUT["half_moon_bay_t"] | {2: ["strokes"]}


@pytest.mark.parametrize("rows", [
    {"putts": replaced(STITCH_PUTTS, 3, None)},
    {"shots": replaced(STITCH_SHOTS, 3, None)},
    {"putts": replaced(STITCH_PUTTS, 3, None), "shots": replaced(STITCH_SHOTS, 3, None)},
], ids=["no putts", "no shots", "neither"])
def test_a_score_is_never_filled_from_one_value_alone(api, gemini, rows):
    scanned = scan_stitch(api, scores=replaced(STITCH_SCORES, 3, None), **rows)

    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0][3] is None
    assert marked(scanned) == {}
    assert review_messages(scanned)[4, "strokes"] == NO_SCORE


def test_a_value_worked_out_from_a_score_never_fills_another_score(api, gemini):
    scanned = scan_stitch(
        api, scores=replaced(replaced(STITCH_SCORES, 3, None), 4, None), putts=replaced(STITCH_PUTTS, 4, None),
    )

    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0][3:5] == [STITCH_SCORES[3], None]
    assert marked(scanned) == {4: ["strokes"]}


def test_a_nine_with_no_score_read_is_not_filled_from_rows_that_may_be_another_golfers(api, gemini):
    scanned = scan_stitch(api, scores=[None] * 9 + STITCH_SCORES[9:])

    assert scanned.status_code == 200, scanned.text
    assert stitched_rows(scanned)[0] == [None] * 9 + STITCH_SCORES[9:]
    assert marked(scanned) == {}


@pytest.mark.parametrize("nine", [FRONT_NINE, BACK_NINE])
def test_a_blank_score_on_a_nine_hole_card_is_filled_on_the_holes_printed_on_the_card(api, nine):
    lo = nine[0] - 1
    scores = replaced(STITCH_SCORES[lo:lo + 9], 3, None)
    card = "\n".join([
        card_row("HOLE", nine), card_row("PAR", [4] * 9), card_row("Golfer", scores),
        card_row("", STITCH_SHOTS[lo:lo + 9]), card_row("", STITCH_PUTTS[lo:lo + 9]),
    ])

    scanned = scan_ocr_text(api, api.user("alice@example.com"), f"{STITCH_CONTEXT}. 9 holes played", card=card)

    assert scanned.status_code == 200, scanned.text
    assert strokes_by_hole(scanned.json()["round"]["hole_scores"]) == dict(zip(nine, STITCH_SCORES[lo:lo + 9]))
    assert marked(scanned) == {nine[3]: ["strokes"]}


@pytest.mark.parametrize(("front_blank", "back_blank"), [(2, None), (None, 3), (2, 3)])
def test_a_blank_score_on_a_split_card_is_filled_on_either_half(api, gemini, front_blank, back_blank):
    def read(scores, blank):
        return [None if n == blank else score for n, score in enumerate(scores)]

    front = [("Tucker", [s - 2 for s in TUCKER_FRONT]), ("", [2] * 9), ("", read(TUCKER_FRONT, front_blank))]
    back = [("", [s - 2 for s in TUCKER_BACK]), ("", [2] * 9), ("", read(TUCKER_BACK, back_blank))]

    scanned = scan_split(api, front, back, SPLIT_ROWS)

    assert scanned_strokes(scanned) == TUCKER_FRONT + TUCKER_BACK
    assert marked(scanned) == {
        **({front_blank + 1: ["strokes"]} if front_blank is not None else {}),
        **({back_blank + 10: ["strokes"]} if back_blank is not None else {}),
    }
    assert gemini["calls"] == []


def misread_by_one_with_unread_putts():
    wrong = replaced(STITCH_SCORES, 3, STITCH_SCORES[3] + 1)
    return {
        "scores": wrong, "shots": replaced(STITCH_SHOTS, 15, None),
        "putts": replaced(replaced(STITCH_PUTTS, 15, None), 3, None),
    }


def test_a_score_misread_by_one_is_corrected_by_the_stitched_table_and_its_mark_goes(api, gemini):
    gemini["answer"] = stitch_card()

    scanned = scan_stitch(api, **misread_by_one_with_unread_putts())

    assert scanned.status_code == 200, scanned.text
    assert len(gemini["calls"]) == 1
    assert stitched_rows(scanned) == (STITCH_SCORES, STITCH_SHOTS, STITCH_PUTTS)
    assert marked(scanned) == {}


def test_a_value_worked_out_from_a_misread_score_stays_marked_when_the_stitched_table_leaves_it(api, gemini):
    wrong = replaced(STITCH_SCORES, 3, STITCH_SCORES[3] + 1)
    gemini["answer"] = stitch_card(scores=wrong, putts=replaced(STITCH_PUTTS, 3, None))

    scanned = scan_stitch(api, **misread_by_one_with_unread_putts())

    assert scanned.status_code == 200, scanned.text
    assert len(gemini["calls"]) == 1
    assert stitched_rows(scanned)[0][3] == wrong[3]
    assert marked(scanned) == {4: ["putts"]}
    assert strokes_level(scanned, 4) != "high"


def test_a_save_never_takes_the_marks_that_came_with_the_scan(api):
    alice = api.user("alice@example.com")

    saved = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_name": "Probe Links", "date": "2026-10-01",
        "hole_scores": [{"hole_number": 1, "strokes": 4, "calculated": ["strokes"]}],
    })

    assert saved.status_code == 422, saved.text


@pytest.fixture
def scan_markdown(scan_providers, monkeypatch):
    state = {"text": EAGLE_VINES_WITH_INITIALS}

    async def fake_ocr(self, file_path, **kwargs):
        return {"pages": [{"markdown": state["text"]}]}

    monkeypatch.setattr(scan_ocr.MistralOCRService, "ocr_file", fake_ocr)
    return state


def scan_table(scores, pars):
    def row(label, values):
        return "| " + " | ".join([label, *[str(v) if v is not None else "" for v in values]]) + " |"

    return "\n".join([row("HOLE", range(1, 19)), row("Golfer", scores), row("PAR", pars)])


def test_scan_keeps_hole_identity_and_only_reports_complete_par(api, scan_markdown):
    state = scan_markdown
    alice = api.user("scan-layout@example.com")
    course_id = custom_course(api, alice)

    async def remove_hole_rows():
        conn = await asyncpg.connect(api.url)
        try:
            await conn.execute("DELETE FROM courses.holes WHERE course_id=$1 AND hole_number < 10", uuid.UUID(course_id))
        finally:
            await conn.close()

    asyncio.run(remove_hole_rows())
    state["text"] = scan_table([4] * 18, [4] * 18)
    context = "my name is Golfer. scores written as raw strokes. no putts recorded."
    response = api.client.post("/api/scan/extract", headers=alice["headers"], files=upload(),
                               data={"course_id": course_id, "user_context": context})
    assert response.status_code == 200, response.text
    round_data = response.json()["round"]
    assert [(h["hole_number"], h["strokes"]) for h in round_data["hole_scores"]] == [(n, 4) for n in range(1, 19)]
    assert [h["number"] for h in round_data["course"]["holes"]] == list(range(1, 19))
    assert round_data["course"]["holes"][9]["handicap"] == 10
    assert round_data["course"]["holes"][0]["par"] == 4

    state["text"] = scan_table([4] * 18, [4] * 9 + [None] * 9)
    response = api.client.post("/api/scan/extract", headers=alice["headers"], files=upload(), data={"user_context": context})
    assert response.status_code == 200, response.text
    assert response.json()["round"]["course"]["par"] is None
    assert len(response.json()["round"]["hole_scores"]) == 18


def review_note(hole: int, field: str, reason: str) -> dict:
    return {"hole_number": hole, "field": field, "message": SCAN_REVIEW_REASONS[reason]}


def notes_on_the_front(body: dict) -> list:
    return [note for note in body["review_notes"] if note["hole_number"] in FRONT_NINE]


def test_scan_misread_and_conflicting_scores_are_flagged_for_review(api, scan_markdown):
    state = scan_markdown
    state["text"] = scan_table([-4] + [1] * 17, [4] * 18)
    response = api.client.post("/api/scan/extract", files=upload(),
                               data={"user_context": "my name is Golfer. scores written to par. no putts recorded."})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["round"]["hole_scores"][0]["strokes"] is None
    assert "Hole 1 score couldn't be read; check it" in body["fields_needing_review"]
    assert body["review_notes"] == [review_note(1, "strokes", "strokes_misread")]
    assert body["confidence"]["hole_scores"][0]["fields"]["strokes"]["level"] == "very_low"

    state["text"] = "\n".join([
        "| HOLE | " + " | ".join(map(str, range(1, 10))) + " |",
        "| G | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |",
        "| | 1 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |",
        "| | 2 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 |",
        "| Par | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |",
    ])
    response = api.client.post("/api/scan/extract", files=upload(), data={"user_context": (
        "my name is G. scores written to par. name on score row. row order: score, putts, shots to green"
    )})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["round"]["hole_scores"][0]["strokes"] == 3
    assert "Hole 1 score sign corrected (birdie vs bogey disambiguated)" in body["fields_needing_review"]
    assert notes_on_the_front(body) == [review_note(1, "strokes", "sign_corrected")]
    assert body["confidence"]["hole_scores"][0]["fields"]["strokes"]["level"] == "high"
    assert body["confidence"]["hole_scores"][1]["fields"]["strokes"]["level"] == "high"

    state["text"] = state["text"].replace("| G | 1 |", "| G | 2 |", 1)
    response = api.client.post("/api/scan/extract", files=upload(), data={"user_context": (
        "my name is G. scores written to par. name on score row. row order: score, putts, shots to green"
    )})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["round"]["hole_scores"][0]["strokes"] == 6
    assert "Hole 1 score breakdown conflicts with total strokes" in body["fields_needing_review"]
    assert notes_on_the_front(body) == [review_note(1, "strokes", "breakdown_conflict")]
    assert body["confidence"]["hole_scores"][0]["fields"]["strokes"]["level"] == "medium"


def test_doubtful_putts_and_shots_to_green_come_with_their_own_note(api):
    card = nine_hole_card(
        ("Tucker", [4, 4, 4, 4, 3, 4, 4, 4, 4]), ("", [2, 2, 2, 2, 4, 2, 2, 2, 2]), ("", [2, 2, 5, 2, 1, 2, 2, 2, 2]),
    )
    context = "my name is Tucker. 9 holes played. name on score row. row order: score, putts, shots to green"

    scanned = scan_ocr_text(api, api.user("alice@example.com"), context, card=card)

    assert scanned.status_code == 200, scanned.text
    assert scanned.json()["review_notes"] == [
        review_note(3, "shots_to_green", "shots_exceed_strokes"), review_note(5, "putts", "putts_exceed_strokes"),
    ]


@pytest.mark.parametrize("route", ["ocr", "extract"])
def test_scan_rejects_oversized_ocr_text(api, scan_markdown, route):
    scan_markdown["text"] = "x" * (scan.MAX_OCR_TEXT_CHARS + 1)
    response = api.client.post(f"/api/scan/{route}", files=upload())
    assert response.status_code == 422, response.text[:300]
    expected = {"detail": "This file has more text than a scorecard. Try a photo of just the card."}
    if route == "extract":
        expected["failure"] = {
            "category": "unreadable_scores", "stage": "ocr", "reason": "OCR_TEXT_TOO_LONG", "holes": [],
        }
    assert response.json() == expected


@pytest.mark.parametrize("route", ["ocr", "extract"])
def test_scan_accepts_ocr_exactly_at_the_limit(api, scan_markdown, route):
    state = scan_markdown
    markdown = EAGLE_VINES_WITH_INITIALS + "\n"
    state["text"] = markdown + "x" * (scan.MAX_OCR_TEXT_CHARS - len(markdown))
    response = api.client.post(f"/api/scan/{route}", files=upload(), data={"user_context": EAGLE_VINES["user_context"]})
    assert response.status_code == 200, response.text[:300]
    if route == "ocr":
        assert len(response.json()["ocr_text"]) == scan.MAX_OCR_TEXT_CHARS
    else:
        assert {h["hole_number"]: h["strokes"] for h in response.json()["round"]["hole_scores"]} == EAGLE_VINES_STROKES


def mint_token(user_id: str, *, expires_in: timedelta, secret: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": user_id,
        "iat": now - timedelta(hours=2),
        "exp": now + expires_in,
        "iss": auth_tokens.get_jwt_issuer(),
        "aud": auth_tokens.get_jwt_audience(),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(claims, secret or auth_tokens.get_secret_key(), algorithm=auth_tokens.ALGORITHM)


class _CapturedEvents(Transport):
    def __init__(self):
        super().__init__()
        self.events = []
        self.sent = []

    def capture_envelope(self, envelope):
        self.sent += [item.payload.get_bytes() for item in envelope.items]
        self.events += [item.get_event() for item in envelope.items if item.headers.get("type") == "event"]


@pytest.fixture
def sentry_events(monkeypatch):
    transport = _CapturedEvents()
    monkeypatch.setenv("SENTRY_DSN", "https://public@o0.ingest.sentry.io/0")
    monkeypatch.setattr(api_main, "init_monitoring", lambda: monitoring.init_monitoring(transport=transport))
    yield transport
    sentry_sdk.get_client().close()
    sentry_sdk.get_global_scope().set_client(None)


@pytest.mark.parametrize("error", [RuntimeError, DatabaseFaultError])
def test_an_unhandled_error_reaches_sentry_without_personal_data(sentry_events, api, monkeypatch, error):
    alice = api.user("alice@example.com")
    token = alice["headers"]["Authorization"].removeprefix("Bearer ")
    api.client.cookies.set(auth_utils.get_access_token_cookie_name(), token)

    async def fails(self, user_id, **fields):
        raise error("probe failure 4711")

    monkeypatch.setattr(UserRepositoryDB, "update_user", fails)
    response = api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"scoring_goal": 87})
    not_found = api.client.get(f"/api/rounds/{uuid.uuid4()}", headers=alice["headers"])
    sentry_events = sentry_events.events

    assert (response.status_code, response.json()) == (500, {"detail": UNEXPECTED_ERROR})
    assert not_found.status_code == 404
    assert len(sentry_events) == 1
    event = sentry_events[0]
    raised = event["exception"]["values"][-1]
    assert (raised["type"], raised["value"]) == (error.__name__, "probe failure 4711")
    assert event["request"]["url"].endswith(f"/api/users/{alice['id']}")
    frames = [frame for value in event["exception"]["values"] for frame in value["stacktrace"]["frames"]]
    source_lines = {"pre_context", "context_line", "post_context"}
    sent = json.dumps([event | {"exception": None}, [{k: v for k, v in f.items() if k not in source_lines} for f in frames]], default=str)
    assert token not in sent and "alice@example.com" not in sent and "87" not in event["request"].get("data", "")
    assert event["request"]["headers"]["authorization"] == event["request"]["headers"]["cookie"] == "[Filtered]"
    breadcrumbs = event.get("breadcrumbs", {}).get("values", [])
    assert not event.get("user") and all(b["category"] == "query" and not b.get("data") for b in breadcrumbs)
    assert not any("vars" in frame for frame in frames)


def test_a_failed_ocr_read_is_a_generic_500_reported_to_sentry(sentry_events, api, scan_providers, monkeypatch):
    async def provider_down(self, file_path, **kwargs):
        raise RuntimeError("Mistral OCR failed: 503")

    monkeypatch.setattr(scan_ocr.MistralOCRService, "ocr_file", provider_down)
    response = api.client.post("/api/scan/ocr", files=upload())

    assert (response.status_code, response.json()) == (500, {"detail": UNEXPECTED_ERROR})
    assert [event["exception"]["values"][-1]["value"] for event in sentry_events.events] == ["Mistral OCR failed: 503"]


def test_tokens_in_urls_never_reach_sentry(sentry_events, api, monkeypatch):
    alice = api.user("alice@example.com")
    link_token = "probe-link-token-" + uuid.uuid4().hex
    referer = {"Referer": f"http://localhost:5173/verify-email?token={link_token}"}

    async def fails(self, user_id, **fields):
        raise RuntimeError("probe failure 4711")

    monkeypatch.setattr(UserRepositoryDB, "update_user", fails)
    by_query = api.client.get(f"/api/auth/verify-email?token={link_token}", headers=referer)
    by_body = api.client.post("/api/auth/verify-email", headers=referer, json={"token": link_token})
    crashed = api.client.patch(
        f"/api/users/{alice['id']}?token={link_token}", headers=alice["headers"] | referer, json={"scoring_goal": 87}
    )
    sentry_sdk.flush()

    assert by_query.status_code == by_body.status_code == 400 and crashed.status_code == 500
    assert len(sentry_events.events) == 1
    assert sentry_events.sent, "the requests sent nothing to Sentry, so the test proves nothing"
    assert not any(link_token.encode() in payload for payload in sentry_events.sent)


class _Provider:
    def __init__(self, found=(), down=False):
        self.found, self.down, self.queries = list(found), down, []

    async def search_external_courses(self, query, *, limit=10):
        self.queries.append(query)
        if self.down:
            raise CourseProviderUnavailable("GolfCourseAPI timed out")
        return self.found


def test_course_search_asks_golfcourseapi_only_when_nothing_local_matches(api, monkeypatch):
    bob = api.user("bob@example.com")
    custom_course(api, bob, name="Pebble Local")
    provider = _Provider(found=[
        {"external_course_id": "ext-1", "name": "Pebble Beach", "city": "Monterey", "state": "CA"},
        {"name": "No provider id"},
        {"external_course_id": "ext-2", "name": "Spyglass Hill", "city": "Pebble Beach"},
    ])
    monkeypatch.setattr(courses, "GolfCourseAPIService", lambda: provider)
    search = lambda q: api.client.get(f"/api/courses/search?q={q}&include_external=true", headers=bob["headers"])

    local = search("pebble local")
    external = search("pebble beach")
    monkeypatch.setattr(courses, "GolfCourseAPIService", lambda: _Provider(down=True))
    provider_down = search("pebble beach")

    assert [c["name"] for c in local.json()] == ["Pebble Local"]
    assert [(c["id"], c["external_course_id"], c["name"], c["source"], c["location"]) for c in external.json()] == [
        ("external:ext-1", "ext-1", "Pebble Beach", "external", "Monterey, CA"),
        ("external:ext-2", "ext-2", "Spyglass Hill", "external", "Pebble Beach"),
    ]
    assert provider.queries == ["pebble beach"]
    assert (provider_down.status_code, provider_down.json()) == (200, [])


def test_cloning_a_course_that_does_not_exist_is_not_found(api):
    alice = api.user("alice@example.com")

    response = api.client.post(f"/api/courses/{uuid.uuid4()}/clone", headers=alice["headers"])

    assert (response.status_code, response.json()) == (404, {"detail": SOURCE_COURSE_NOT_FOUND})


def test_creating_a_tee_with_a_taken_name_is_a_conflict(api):
    alice = api.user("alice@example.com")
    tees = f"/api/users/{alice['id']}/tees"

    first = api.client.post(tees, headers=alice["headers"], json={"name": "Gold"})
    again = api.client.post(tees, headers=alice["headers"], json={"name": "Gold"})

    assert first.status_code == 201, first.text
    assert (again.status_code, again.json()) == (409, {"detail": USER_TEE_EXISTS.format(name="Gold")})
    assert [t["name"] for t in api.client.get(tees, headers=alice["headers"]).json()] == ["Gold"]


def test_a_failed_email_send_still_answers_normally_and_keeps_the_account(api, monkeypatch):
    api.user("alice@example.com")
    smtp_down = AsyncMock(side_effect=RuntimeError("email provider down"))
    monkeypatch.setattr(auth, "send_verification_email", smtp_down)
    monkeypatch.setattr(auth, "send_password_reset_email", smtp_down)

    registered = api.client.post("/api/auth/register", json={"name": "Ada", "email": "ada@example.com", "password": PASSWORD})
    reset = api.client.post("/api/auth/forgot-password", json={"email": "alice@example.com"})

    assert (registered.status_code, registered.json()["message"]) == (201, ACCOUNT_CREATED)
    assert (reset.status_code, reset.json()) == (200, {"message": RESET_LINK_SENT_IF_ACCOUNT_EXISTS})
    assert [call.args[0] for call in smtp_down.await_args_list] == ["ada@example.com", "alice@example.com"]
    assert api.login("ada@example.com").json()["code"] == "EMAIL_NOT_VERIFIED"
    assert api.login("alice@example.com").status_code == 200


def test_signing_up_with_another_golfers_private_home_course_is_refused(api):
    alice = api.user("alice@example.com")
    private = custom_course(api, alice)
    signup = lambda home: api.client.post("/api/auth/register", json={
        "name": "Bob", "email": "bob@example.com", "password": PASSWORD, "home_course_id": home,
    })

    refused = signup(private)
    unknown = signup(str(uuid.uuid4()))

    assert (refused.status_code, refused.json()) == (403, {"detail": FORBIDDEN, "code": "FORBIDDEN"})
    assert (unknown.status_code, unknown.json()) == (400, {"detail": HOME_COURSE_NOT_FOUND})
    assert (api.login("bob@example.com").status_code, api.login("bob@example.com").json()) == (
        401, {"detail": INVALID_CREDENTIALS}
    )


def test_a_course_the_database_refuses_answers_without_sql_detail(api, monkeypatch):
    alice = api.user("alice@example.com")
    sql_error = "insert on courses.tees violates constraint courses_tees_course_id_fkey"

    async def refuses(self, course, user_id=None, **kwargs):
        raise IntegrityError(sql_error)

    monkeypatch.setattr(CourseRepositoryDB, "create_course", refuses)
    response = api.client.post("/api/courses", headers=alice["headers"], json={"name": "Refused Links"})

    assert (response.status_code, response.json()) == (422, {"detail": COURSE_DATA_INVALID})


def test_a_new_nine_hole_course_rating_covers_its_nine_holes(api):
    alice = api.user("alice@example.com")
    created = api.client.post("/api/courses", headers=alice["headers"], json={
        "name": "Nine Links", "holes": [{"number": n, "par": 4} for n in range(1, 10)],
        "tees": [{"color": "Blue", "course_rating": 35.2, "slope_rating": 120}],
    })

    course = api.client.get(f"/api/courses/{created.json()['id']}", headers=alice["headers"]).json()

    assert created.status_code == 201, created.text
    assert course["tees"][0]["rating_holes"] == list(range(1, 10))


def test_linking_a_round_to_your_course_fills_its_missing_pars(api):
    alice = api.user("alice@example.com")
    round_id = save_round(api, alice, custom_course(api, alice, name="Scanned Links"))
    bare = api.client.post("/api/courses", headers=alice["headers"], json={
        "name": "Bare Links", "holes": [{"number": n} for n in PARS],
    })

    linked = api.client.post(f"/api/rounds/{round_id}/link-course", headers=alice["headers"], json={"course_id": bare.json()["id"]})
    holes = api.client.get(f"/api/courses/{bare.json()['id']}", headers=alice["headers"]).json()["holes"]

    assert bare.status_code == 201 and linked.status_code == 200, (bare.text, linked.text)
    assert {h["number"]: h["par"] for h in holes} == PARS


def test_a_profile_handicap_update_is_saved(api):
    alice = api.user("alice@example.com")
    url = f"/api/users/{alice['id']}"

    updated = api.client.patch(url, headers=alice["headers"], json={"handicap": 12.4})

    assert (updated.status_code, updated.json()["handicap"]) == (200, 12.4)
    assert api.client.get(url, headers=alice["headers"]).json()["handicap"] == 12.4


def test_a_profile_home_course_update_is_saved(api):
    alice = api.user("alice@example.com")
    home = custom_course(api, alice)
    url = f"/api/users/{alice['id']}"

    updated = api.client.patch(url, headers=alice["headers"], json={"home_course_id": home})

    assert (updated.status_code, updated.json()["home_course_id"]) == (200, home)
    assert api.client.get(url, headers=alice["headers"]).json()["home_course_id"] == home


def test_a_tees_ratings_are_saved_and_read_back(api):
    alice = api.user("alice@example.com")
    tees = f"/api/users/{alice['id']}/tees"

    created = api.client.post(tees, headers=alice["headers"], json={"name": "Gold", "slope_rating": 131, "course_rating": 72.4})
    [listed] = api.client.get(tees, headers=alice["headers"]).json()

    assert created.status_code == 201, created.text
    assert (listed["slope_rating"], listed["course_rating"]) == (131.0, 72.4)


def test_a_friend_request_to_an_unknown_code_is_not_found(api):
    alice = api.user("alice@example.com")

    response = api.client.post("/api/users/me/friends", headers=alice["headers"], json={"addressee_friend_code": "ZZZZZZ"})

    assert (response.status_code, response.json()) == (404, {"detail": FRIEND_CODE_NOT_FOUND})


def test_a_missing_ocr_key_answers_a_generic_scan_failure(api, scan_providers, monkeypatch):
    alice = api.user("alice@example.com")

    async def no_key(self, file_path, **kwargs):
        raise EnvironmentError("MISTRAL_API_KEY is not set")

    monkeypatch.setattr(scan_ocr.MistralOCRService, "ocr_file", no_key)
    response = api.client.post("/api/scan/extract", headers=alice["headers"], files=upload())

    assert (response.status_code, response.json()["detail"]) == (500, SCAN_FAILED)
    assert "MISTRAL_API_KEY" not in response.text


def test_validation_errors_arrive_as_one_readable_message(api):
    alice = api.user("alice@example.com")
    repeated_tees = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_name": "Probe Links", "date": "2026-10-01",
        "hole_scores": [{"hole_number": 1, "strokes": 4}],
        "all_tees": [{"color": "Blue"}, {"color": "blue"}],
    })
    out_of_range = api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"handicap": 99})
    malformed = api.client.patch(
        f"/api/users/{alice['id']}", headers=alice["headers"] | {"Content-Type": "application/json"}, content="{"
    )

    assert (repeated_tees.status_code, repeated_tees.json()) == (422, {"detail": "Each tee needs a different name."})
    assert (out_of_range.status_code, out_of_range.json()) == (422, {"detail": VALUES_INVALID})
    assert (malformed.status_code, malformed.json()) == (422, {"detail": VALUES_INVALID})


@pytest.mark.parametrize(("error", "status", "detail"), [
    (NotFoundError, 404, ITEM_NOT_FOUND), (DuplicateError, 409, ITEM_CONFLICT), (IntegrityError, 422, CHANGES_INVALID),
])
def test_a_database_error_no_route_maps_is_not_a_500(api, monkeypatch, error, status, detail):
    alice = api.user("alice@example.com")

    async def fails(self, user_id, **fields):
        raise error("row changed underneath the request")

    monkeypatch.setattr(UserRepositoryDB, "update_user", fails)
    response = api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"scoring_goal": 80})

    assert (response.status_code, response.json()) == (status, {"detail": detail})


def test_a_rejected_scan_save_is_422_like_every_other_route(api, monkeypatch):
    alice = api.user("alice@example.com")

    async def rejects(self, reviewed):
        raise IntegrityError("hole data conflicts with the course")

    monkeypatch.setattr(scan.ScanService, "save_reviewed_scan", rejects)
    response = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_name": "Probe Links", "date": "2026-10-01", "hole_scores": [{"hole_number": 1, "strokes": 4}],
    })

    assert (response.status_code, response.json()) == (422, {"detail": ROUND_SAVE_FAILED})


async def _run_sql(url: str, sql: str) -> None:
    conn = await asyncpg.connect(url)
    try:
        await conn.execute(sql)
    finally:
        await conn.close()


def test_a_server_side_database_fault_is_a_logged_500_not_a_client_error(api, monkeypatch, caplog):
    alice = api.user("alice@example.com")
    tee = api.client.post(f"/api/users/{alice['id']}/tees", headers=alice["headers"], json={"name": "Gold"})
    assert tee.status_code == 201, tee.text
    api.register("bob@example.com")
    api.verify("bob@example.com")
    monkeypatch.setattr(UserRepositoryDB, "_generate_friend_code", lambda self: "GCTAKEN234")
    api.register("carol@example.com")

    with caplog.at_level(logging.ERROR, logger="api.main"):
        asyncio.run(_run_sql(api.url, """
            ALTER TABLE users.user_tees DROP CONSTRAINT user_tees_hole_yardages_check;
            UPDATE users.user_tees SET hole_yardages = '[]';
        """))
        corrupt_tee = api.client.put(
            f"/api/users/{alice['id']}/tees/{tee.json()['id']}", headers=alice["headers"], json={"name": "Old Gold"}
        )
        no_friend_code = api.client.post(
            "/api/auth/register", json={"name": "Dave", "email": "dave@example.com", "password": PASSWORD}
        )
        asyncio.run(_run_sql(api.url, "ALTER TABLE users.users DROP COLUMN email_verified"))
        missing_column = api.login("bob@example.com")

    for response in (corrupt_tee, no_friend_code, missing_column):
        assert (response.status_code, response.json()) == (500, {"detail": UNEXPECTED_ERROR})
    logged = [record.exc_info[1] for record in caplog.records if record.getMessage().startswith("Unhandled API")]
    assert [(type(error), str(error)) for error in logged] == [
        (DatabaseFaultError, "Invalid stored user tee data"),
        (DatabaseFaultError, "Could not allocate a unique friend code"),
        (DatabaseFaultError, "Authentication schema is unavailable; apply required migrations"),
    ]


def test_expired_and_forged_tokens_are_rejected(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    bearer = lambda token: {"Authorization": f"Bearer {token}"}
    refused = lambda response: (response.status_code, response.json())

    assert refused(api.client.get("/api/auth/me")) == (401, {"detail": NOT_AUTHENTICATED, "code": "NOT_AUTHENTICATED"})
    assert api.client.get("/api/auth/me", headers=alice["headers"]).status_code == 200
    assert refused(api.client.get(f"/api/rounds/user/{alice['id']}", headers=bob["headers"])) == (
        403, {"detail": FORBIDDEN, "code": "FORBIDDEN"}
    )
    without_session = mint_token(alice["id"], expires_in=timedelta(hours=1))
    assert refused(api.client.get("/api/auth/me", headers=bearer(without_session))) == (
        401, {"detail": INVALID_OR_EXPIRED_TOKEN, "code": "INVALID_OR_EXPIRED_TOKEN"}
    )

    expired = mint_token(alice["id"], expires_in=timedelta(hours=-1))
    assert api.client.get("/api/auth/me", headers=bearer(expired)).status_code == 401
    assert api.client.get(f"/api/rounds/user/{alice['id']}", headers=bearer(expired)).status_code == 401
    api.client.cookies.set(auth_utils.get_access_token_cookie_name(), expired)
    assert api.client.get("/api/auth/me").status_code == 401
    api.client.cookies.clear()

    forged = mint_token(alice["id"], expires_in=timedelta(hours=1), secret="some-other-secret-key-0123456789abcdef")
    assert api.client.get("/api/auth/me", headers=bearer(forged)).status_code == 401


def test_compare_goal_report_and_course_analytics_are_owner_only(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    course = custom_course(api, alice)
    round_id = save_round(api, alice, course)
    for user in (alice, bob):
        goal = api.client.patch(f"/api/users/{user['id']}", headers=user["headers"], json={"scoring_goal": 85})
        assert goal.status_code == 200, goal.text
    alices = {
        "compare": f"/api/stats/compare/{alice['id']}/{round_id}",
        "goal": f"/api/stats/{alice['id']}/goal-report",
        "course": f"/api/stats/course-analytics/{alice['id']}/{course}",
    }

    for path in alices.values():
        assert api.client.get(path, headers=alice["headers"]).status_code == 200, path
        assert api.client.get(path, headers=bob["headers"]).status_code == 403, path

    assert api.client.get(f"/api/stats/compare/{bob['id']}/{round_id}", headers=bob["headers"]).status_code == 404
    seen = api.client.get(f"/api/stats/course-analytics/{bob['id']}/{course}", headers=bob["headers"])
    assert seen.status_code == 200
    assert (seen.json()["rounds_played"], seen.json()["score_trend"]) == (0, [])
    assert api.client.get(f"/api/stats/{bob['id']}/goal-report", headers=bob["headers"]).json()["gap"] is None


def test_round_relinks_to_master_and_cloned_courses_with_ownership(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    master = asyncio.run(_create_master_course(api.url))
    round_id = save_round(api, alice, custom_course(api, alice))
    link = lambda user, course: api.client.post(
        f"/api/rounds/{round_id}/link-course", headers=user["headers"], json={"course_id": course})

    assert link(bob, master).status_code == 403
    assert link(alice, custom_course(api, bob, name="Bob's Links")).status_code == 403
    assert link(alice, str(uuid.uuid4())).status_code == 404

    relinked = link(alice, master)
    assert relinked.status_code == 200, relinked.text
    assert relinked.json()["course_id"] == master
    detail = api.client.get(f"/api/rounds/{round_id}", headers=alice["headers"]).json()
    assert detail["course"]["name"] == "Master Links"
    assert sum(h["strokes"] for h in detail["hole_scores"]) == 82

    clone = api.client.post(f"/api/courses/{master}/clone", headers=alice["headers"])
    assert clone.status_code == 201, clone.text
    clone_id = clone.json()["id"]
    assert (clone.json()["total_holes"], clone.json()["tee_count"], clone.json()["par"]) == (18, 1, 72)
    assert api.client.get(f"/api/courses/{clone_id}", headers=alice["headers"]).status_code == 200
    assert api.client.get(f"/api/courses/{clone_id}", headers=bob["headers"]).status_code == 403
    again = api.client.post(f"/api/courses/{master}/clone", headers=alice["headers"])
    assert (again.status_code, again.json()["id"]) == (201, clone_id)
    assert api.client.post(f"/api/courses/{clone_id}/clone", headers=bob["headers"]).status_code == 403

    assert link(alice, clone_id).status_code == 200
    rounds_on = lambda course: api.client.get(
        f"/api/stats/course-analytics/{alice['id']}/{course}", headers=alice["headers"]).json()["rounds_played"]
    assert (rounds_on(clone_id), rounds_on(master)) == (1, 0)


def test_user_tee_update_and_delete(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    tees = f"/api/users/{alice['id']}/tees"
    yardages = lambda y: {str(n): y for n in range(1, 19)}
    gold = api.client.post(tees, headers=alice["headers"], json={"name": "Gold", "hole_yardages": yardages(300)})
    assert gold.status_code == 201, gold.text
    tee = f"{tees}/{gold.json()['id']}"
    assert api.client.post(tees, headers=alice["headers"], json={"name": "Silver"}).status_code == 201

    renamed = api.client.put(tee, headers=alice["headers"], json={"name": "Black", "hole_yardages": yardages(350)})
    assert renamed.status_code == 200, renamed.text
    listed = {t["name"]: t for t in api.client.get(tees, headers=alice["headers"]).json()}
    assert set(listed) == {"Black", "Silver"}
    assert {int(k): v for k, v in listed["Black"]["hole_yardages"].items()} == {n: 350 for n in range(1, 19)}

    assert api.client.put(tee, headers=alice["headers"], json={"name": "Silver"}).status_code == 409
    bobs_url = f"/api/users/{bob['id']}/tees/{gold.json()['id']}"
    assert api.client.put(bobs_url, headers=bob["headers"], json={"name": "Stolen"}).status_code == 404
    assert {t["name"] for t in api.client.get(tees, headers=alice["headers"]).json()} == {"Black", "Silver"}

    assert api.client.delete(tee, headers=alice["headers"]).status_code == 204
    assert [t["name"] for t in api.client.get(tees, headers=alice["headers"]).json()] == ["Silver"]
    assert api.client.delete(tee, headers=alice["headers"]).status_code == 404


def test_user_tee_updates_clear_rate_and_respect_the_course_layout(api):
    alice = api.user("alice@example.com")
    headers = alice["headers"]
    tees = f"/api/users/{alice['id']}/tees"
    course = custom_course(api, alice)
    nine = api.client.post("/api/courses", headers=headers, json={
        "name": "Nine Links", "holes": [{"number": n, "par": 4} for n in range(1, 10)]}).json()["id"]
    edit = lambda tee, body: api.client.put(f"{tees}/{tee}", headers=headers, json=body)

    rated = api.client.post(tees, headers=headers, json={
        "name": "Gold", "course_id": course, "slope_rating": 120, "course_rating": 70.0,
        "hole_yardages": {str(n): 300 for n in range(1, 19)}}).json()
    cleared = edit(rated["id"], {"slope_rating": None, "course_rating": None, "hole_yardages": None})
    assert cleared.status_code == 200, cleared.text
    assert (cleared.json()["slope_rating"], cleared.json()["course_rating"], cleared.json()["hole_yardages"]) == (
        None, None, {})
    assert edit(rated["id"], {"name": None}).status_code == 422
    assert edit(rated["id"], {}).json()["name"] == "Gold"

    later = api.client.post(tees, headers=headers, json={"name": "Silver", "course_id": course}).json()
    rated_later = edit(later["id"], {"slope_rating": 125, "course_rating": 71.0}).json()
    assert rated_later["rating_holes"] == rated["rating_holes"] == list(range(1, 19))

    outside = {"name": "Short", "course_id": nine, "hole_yardages": {"9": 300, "15": 300}}
    refused = api.client.post(tees, headers=headers, json=outside)
    assert (refused.status_code, refused.json()["detail"]) == (422, USER_TEE_OUTSIDE_COURSE)
    short = api.client.post(tees, headers=headers, json={**outside, "hole_yardages": {"9": 300}}).json()
    assert edit(short["id"], {"hole_yardages": {"15": 300}}).status_code == 422
    assert edit(short["id"], {"hole_yardages": {"8": 290}}).json()["hole_yardages"] == {"8": 290}


def test_friendship_lifecycle_is_private_and_reversible(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    code = lambda user: api.client.get(f"/api/users/{user['id']}", headers=user["headers"]).json()["friend_code"]
    send = lambda sender, to: api.client.post(
        "/api/users/me/friends", headers=sender["headers"], json={"addressee_friend_code": code(to)})
    answer = lambda user, friendship, status: api.client.patch(
        f"/api/users/me/friends/{friendship}", headers=user["headers"], json={"status": status})
    remove = lambda user, friendship: api.client.delete(f"/api/users/me/friends/{friendship}", headers=user["headers"])
    listed = lambda user: api.client.get("/api/users/me/friends", headers=user["headers"]).json()
    conflict = lambda response: (response.status_code, response.json()["detail"])

    sent = send(alice, bob)
    assert sent.status_code == 201, sent.text
    friendship = sent.json()["id"]
    rows = [sent.json(), *listed(alice), *listed(bob)]
    assert all(row["requester_email"] is None and row["addressee_email"] is None for row in rows)
    assert conflict(send(alice, bob)) == (409, FRIEND_REQUEST_ALREADY_SENT)
    assert conflict(send(bob, alice)) == (409, FRIEND_REQUEST_AWAITING_YOU)

    assert answer(bob, friendship, "declined").status_code == 200
    assert conflict(send(alice, bob)) == (409, FRIEND_REQUEST_BLOCKED_FOR_THIS_PAIR)
    assert remove(alice, friendship).status_code == 404
    assert answer(alice, friendship, "blocked").status_code == 404
    assert remove(alice, friendship).status_code == 404
    assert conflict(send(alice, bob)) == (409, FRIEND_REQUEST_BLOCKED_FOR_THIS_PAIR)
    from_bob = send(bob, alice)
    assert (from_bob.status_code, from_bob.json()["status"], from_bob.json()["requester_id"]) == (
        201, "pending", bob["id"])
    assert answer(alice, friendship, "accepted").status_code == 200

    assert remove(alice, friendship).status_code == 204
    assert listed(alice) == listed(bob) == []
    friendship = send(bob, alice).json()["id"]
    assert answer(alice, friendship, "accepted").status_code == 200

    assert answer(bob, friendship, "blocked").json()["requester_id"] == bob["id"]
    assert listed(alice) == []
    assert conflict(send(alice, bob)) == (409, FRIEND_REQUEST_BLOCKED_FOR_THIS_PAIR)
    assert remove(alice, friendship).status_code == 404
    assert answer(alice, friendship, "blocked").status_code == 404
    assert conflict(send(bob, alice)) == (409, FRIEND_UNBLOCK_FIRST)
    assert remove(bob, friendship).status_code == 204
    assert send(alice, bob).status_code == 201


def test_stats_endpoints_answer_from_seeded_rounds(api):
    alice = api.user("alice@example.com")
    course = custom_course(api, alice)
    rounds = [save_round(api, alice, course, over=over, date=day)
              for over, day in ((10, "2026-09-01"), (6, "2026-09-08"), (14, "2026-09-15"))]
    assert api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"],
                            json={"scoring_goal": 80}).status_code == 200
    get = lambda path: api.client.get(path, headers=alice["headers"])
    paths = {
        "dashboard": f"/api/stats/dashboard/{alice['id']}",
        "analytics": f"/api/stats/analytics/{alice['id']}",
        "played": f"/api/stats/{alice['id']}/played-courses",
        "goal": f"/api/stats/{alice['id']}/goal-report",
        "compare": f"/api/stats/compare/{alice['id']}/{rounds[1]}",
        "course": f"/api/stats/course-analytics/{alice['id']}/{course}",
    }
    responses = {name: get(path) for name, path in paths.items()}
    assert {name: r.status_code for name, r in responses.items()} == {name: 200 for name in paths}
    body = {name: r.json() for name, r in responses.items()}

    assert (body["dashboard"]["scoring_average"], body["dashboard"]["best_round"]) == (82.0, 78)
    assert body["analytics"]["kpis"]["total_rounds"] == 3
    assert [c["id"] for c in body["played"]] == [course]
    assert (body["goal"]["scoring_average"], body["goal"]["lowest_score"], body["goal"]["gap"],
            body["goal"]["on_track"]) == (82.0, 78, 2.0, False)
    window = body["compare"]["windows"][0]
    selected = next(row for row in window["metrics"] if row["metric"] == "score")
    assert (selected["value"], selected["average"], window["rounds"]) == (78, 82, 1)
    assert body["course"]["rounds_played"] == 3

    benchmark_path = f"/api/stats/{alice['id']}/benchmark?against=handicap&handicap=15"
    benchmark = get(benchmark_path)
    assert benchmark.status_code == 200, benchmark.text
    assert benchmark.json()["benchmark"]["par4_to_par"] == 1.025
    assert get(f"/api/stats/{alice['id']}/benchmark?against=handicap&handicap=13").status_code == 422
    assert get(f"/api/stats/{alice['id']}/benchmark?against=friend").status_code == 422

    nine_course = api.client.post("/api/courses", headers=alice["headers"], json={
        "name": "Nine Links", "holes": [{"number": n, "par": 4} for n in range(1, 10)],
        "tees": [{"color": "Blue", "course_rating": 35.5, "slope_rating": 113,
                  "hole_yardages": {str(n): 300 for n in range(1, 10)}}],
    })
    assert nine_course.status_code == 201, nine_course.text
    nine_id = nine_course.json()["id"]
    saved_nine = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": nine_id, "tee_box": "Blue", "date": "2026-09-02",
        "hole_scores": [{"hole_number": n, "strokes": 5 if n <= 6 else 4, "putts": 2} for n in range(1, 10)],
    })
    assert saved_nine.status_code == 200, saved_nine.text
    partial = api.client.post("/api/scan/save", headers=alice["headers"], json={
        "course_id": course, "date": "2026-09-03", "hole_scores": [{"hole_number": 1, "strokes": 3}],
    })
    assert partial.status_code == 200, partial.text
    assert api.client.patch(f"/api/users/{alice['id']}", headers=alice["headers"], json={"scoring_goal_nine": 44}).status_code == 200
    dashboard = get(paths["dashboard"]).json()
    assert (dashboard["scoring_average"], dashboard["scoring_average_nine"], dashboard["best_round_nine"]) == (82.0, 42.0, 42)
    analytics = get(paths["analytics"]).json()
    assert (analytics["kpis"]["scoring_average"], analytics["kpis"]["scoring_average_nine"]) == (82.0, 42.0)
    assert (analytics["kpis"]["average_putts"], analytics["kpis"]["average_putts_nine"]) == (36.0, 18.0)
    goal = get(paths["goal"]).json()
    assert goal["nine_hole"]["on_track"] is True
    assert {a["round_id"] for a in goal["attempts"]} == set(rounds)
    detail = get(f"/api/rounds/{saved_nine.json()['id']}").json()
    assert detail["nines"]["front"]["putts"] == 18 and detail["nines"]["back"]["putts"] is None
    rated_course = get(f"/api/courses/{nine_id}").json()
    assert rated_course["tees"][0]["course_handicap"] == detail["course_handicap"]

    compared = get(paths["compare"]).json()["windows"][0]
    assert compared["rounds"] == 1
    assert next(m for m in compared["metrics"] if m["metric"] == "score")["average"] == 82
    for day in range(1, 22):
        response = api.client.post("/api/scan/save", headers=alice["headers"], json={
            "course_id": nine_id, "date": f"2026-10-{day:02d}",
            "hole_scores": [{"hole_number": n, "strokes": 4} for n in range(1, 10)],
        })
        assert response.status_code == 200, response.text
    dashboard = get(paths["dashboard"]).json()
    assert dashboard["handicap_index"] == 3.1
    assert dashboard["scoring_average_l5"] == 82.0
    assert dashboard["whs"]["window_size"] == 20
    assert sum(row["used"] for row in dashboard["whs"]["rows"]) == dashboard["whs"]["count_used"] == 8

    edited = api.client.put(f"/api/rounds/{rounds[0]}", headers=alice["headers"],
                            json={"hole_scores": [{"hole_number": 1, "strokes": 5, "putts": 3}]})
    assert edited.status_code == 200, edited.text
    saver = next(row for row in get(paths["goal"]).json()["savers"] if row["type"] == "three_putt_bleed")
    assert (saver["headline"], saver["detail"], saver["strokes_saved"]) == ("Cut out 3-putts", "0.3 a round", 0.33)


def test_course_list_and_search_show_masters_and_only_your_own_courses(api):
    alice, bob = api.user("alice@example.com"), api.user("bob@example.com")
    asyncio.run(_create_master_course(api.url))
    custom_course(api, alice, name="Alice Links")
    custom_course(api, bob, name="Bob Links")
    names = lambda response: [c["name"] for c in response.json()]
    get = lambda path, user=None: api.client.get(path, headers=user["headers"] if user else {})

    assert names(get("/api/courses", bob)) == ["Master Links"]
    assert names(get(f"/api/courses?user_id={bob['id']}", bob)) == ["Bob Links", "Master Links"]
    assert get(f"/api/courses?user_id={alice['id']}", bob).status_code == 403
    assert get(f"/api/courses?user_id={bob['id']}").status_code == 403

    assert names(get("/api/courses/search?q=links", bob)) == ["Bob Links", "Master Links"]
    assert names(get("/api/courses/search?q=links")) == ["Master Links"]
    assert get(f"/api/courses/search?q=links&user_id={alice['id']}", bob).status_code == 403
    assert get("/api/courses/search?q=nowhere&include_external=true").status_code == 401
    unsafe = get("/api/courses/search?q=x%20--", bob)
    assert (unsafe.status_code, unsafe.json()) == (422, {"detail": Q_MUST_BE_PLAIN_TEXT_OF_AT_MOST_120_CHARACTERS})

    custom_course(api, bob, name="Bob_s Links")
    assert names(get("/api/courses/search?q=_", bob)) == ["Bob_s Links"]
    assert names(get("/api/courses/search?q=%25", bob)) == []


def test_course_clone_edit_and_create_rules(api):
    alice = api.user("alice@example.com")
    headers = alice["headers"]
    course = lambda course_id: api.client.get(f"/api/courses/{course_id}", headers=headers).json()
    edit = lambda course_id, body: api.client.put(f"/api/courses/{course_id}", headers=headers, json=body)
    (master,) = asyncio.run(_create_master_courses(api.url, [Course(
        name="Provider Links", external_course_id="ext-1", total_holes=18,
        holes=[Hole(number=n, par=p, handicap=n) for n, p in PARS.items()],
        tees=[Tee(color="Blue", hole_yardages={n: 400 for n in PARS})],
    )]))
    lookalike = custom_course(api, alice, name="Provider Links North")

    clone = api.client.post(f"/api/courses/{master}/clone", headers=headers).json()["id"]
    assert edit(clone, {"name": "My Links"}).status_code == 200
    again = api.client.post(f"/api/courses/{master}/clone", headers=headers)
    assert (again.status_code, again.json()["id"]) == (201, clone)

    other = custom_course(api, alice, name="Other Links")
    provider_taken = edit(other, {"external_course_id": "ext-1"})
    assert (provider_taken.status_code, provider_taken.json()["detail"]) == (409, COURSE_PROVIDER_ID_TAKEN)
    name_taken = edit(other, {"name": "my links"})
    assert (name_taken.status_code, name_taken.json()) == (409, {"detail": COURSE_NAME_TAKEN})

    par_from_holes = edit(lookalike, {"par": 70})
    assert (par_from_holes.status_code, par_from_holes.json()["detail"]) == (422, COURSE_PAR_FROM_HOLES)
    assert course(lookalike)["par"] == 72
    bare = api.client.post("/api/courses", headers=headers, json={"name": "Bare Links"}).json()["id"]
    assert edit(bare, {"par": 70}).status_code == 200
    assert course(bare)["par"] == 70

    nine = lambda yardages: api.client.post("/api/courses", headers=headers, json={
        "name": "Nine Links", "holes": [{"number": n, "par": 4} for n in range(1, 10)],
        "tees": [{"color": "White", "hole_yardages": yardages}],
    })
    assert nine({"9": 380, "15": 400}).status_code == 422
    created = nine({"9": 380})
    assert created.status_code == 201, created.text
    assert course(created.json()["id"])["tees"][0]["hole_yardages"] == {"9": 380}


def test_a_course_with_one_nine_known_is_an_eighteen_everywhere_it_is_shown(api):
    alice = api.user("alice@example.com")
    headers = alice["headers"]
    one_nine = lambda name, numbers: Course(
        name=name, total_holes=18,
        holes=[Hole(number=n, par=PARS[n], handicap=n) for n in numbers],
        tees=[Tee(color="Blue", hole_yardages={n: 400 for n in numbers})],
    )
    mine = asyncio.run(_create_master_courses(api.url, [
        one_nine("Front Links", FRONT_NINE),
        one_nine("Back Links", BACK_NINE),
        Course(name="Nine Links", total_holes=9,
               holes=[Hole(number=n, par=PARS[n], handicap=n) for n in FRONT_NINE],
               tees=[Tee(color="Blue", hole_yardages={n: 400 for n in FRONT_NINE})]),
    ], owner=alice["id"]))
    (shared,) = asyncio.run(_create_master_courses(api.url, [one_nine("Shared Half Links", BACK_NINE)]))
    front, back, nine_hole = mine

    page = lambda course_id: api.client.get(f"/api/courses/{course_id}", headers=headers).json()
    figures = lambda body: (body["total_holes"], body["par"], body["front_nine_par"], body["back_nine_par"],
                            body["tees"][0]["total_yardage"])
    assert figures(page(front)) == (18, None, 36, None, None)
    assert figures(page(back)) == (18, None, None, 36, None)

    listed = lambda path: api.client.get(f"{path}{'&' if '?' in path else '?'}user_id={alice['id']}", headers=headers).json()
    holes = lambda path: {c["name"]: c["total_holes"] for c in listed(path)}
    assert holes("/api/courses") == {
        "Front Links": 18, "Back Links": 18, "Nine Links": 9, "Shared Half Links": 18}
    assert holes("/api/courses/search?q=links") == holes("/api/courses")
    pars = {c["name"]: c["par"] for c in listed("/api/courses")}
    assert pars == {"Front Links": None, "Back Links": None, "Nine Links": 36, "Shared Half Links": None}

    copied = api.client.post(f"/api/courses/{shared}/clone", headers=headers)
    assert copied.status_code == 201, copied.text
    assert (copied.json()["total_holes"], copied.json()["par"]) == (18, None)
    assert figures(page(copied.json()["id"])) == (18, None, None, 36, None)
    assert page(nine_hole)["total_holes"] == 9


@pytest.mark.parametrize("case_id", sorted(FIXTURE_MINIMUMS))
def test_a_card_printing_both_nines_says_the_course_has_18_holes(api, mistral_capture, case_id):
    _case, extract = extract_case(api, mistral_capture, case_id)
    assert extract.status_code == 200, extract.text
    assert extract.json()["round"]["course"]["total_holes"] == 18


@pytest.mark.parametrize("nine_holes", [True, False])
def test_a_card_printing_one_nine_never_says_the_course_has_9_holes(api, nine_holes):
    scan = extract_front_nine(api, api.user("alice@example.com"), nine_holes=nine_holes)
    assert scan["round"]["course"]["total_holes"] is None


def test_a_card_with_a_table_for_each_nine_says_the_course_has_18_holes(api):
    back = "\n".join([card_row("Hole", BACK_NINE), card_row("Par", [PARS[n] for n in BACK_NINE])])
    response = scan_ocr_text(
        api, api.user("alice@example.com"), FRONT_NINE_CONTEXT.format(holes="9 holes played. ") + ". I am player 1",
        card=f"{FRONT_NINE_CARD}\n\n{back}",
    )
    assert response.status_code == 200, response.text
    assert response.json()["round"]["course"]["total_holes"] == 18
    assert strokes_by_hole(response.json()["round"]["hole_scores"]) == FRONT_NINE_STROKES


def test_a_known_course_sends_its_own_hole_count_whatever_the_card_prints(api):
    alice = api.user("alice@example.com")
    one_nine = lambda name, numbers, total: Course(
        name=name, total_holes=total,
        holes=[Hole(number=n, par=PARS[n], handicap=n) for n in numbers],
        tees=[Tee(color="Blue", hole_yardages={n: 400 for n in numbers})],
    )
    front, back, nine_hole = asyncio.run(_create_master_courses(api.url, [
        one_nine("Front Links", FRONT_NINE, 18), one_nine("Back Links", BACK_NINE, 18),
        one_nine("Nine Links", FRONT_NINE, 9),
    ], owner=alice["id"]))
    full = custom_course(api, alice)
    context = FRONT_NINE_CONTEXT.format(holes="9 holes played. ") + ". I am player 1"

    sent = {
        name: scan_ocr_text(api, alice, context, course_id=course_id).json()["round"]["course"]["total_holes"]
        for name, course_id in {"front": front, "back": back, "nine": nine_hole, "full": full}.items()
    }
    assert sent == {"front": 18, "back": 18, "nine": 9, "full": 18}


def test_courses_page_lists_your_played_courses_first_and_pages_stably(api):
    alice = api.user("alice@example.com")
    headers = alice["headers"]
    full = lambda name: Course(
        name=name, total_holes=18,
        holes=[Hole(number=n, par=p, handicap=n) for n, p in PARS.items()],
        tees=[Tee(color="Blue", hole_yardages={n: 400 for n in PARS})],
    )
    ids = asyncio.run(_create_master_courses(
        api.url,
        [Course(name=f"Course {i:02d}", location="CA") for i in range(55)]
        + [Course(name="Twin Oaks", location=f"City {i}") for i in range(4)]
        + [full("Zinfandel Links"), full("Yarrow Links")],
    ))
    zinfandel, yarrow = ids[-2], ids[-1]
    save_round(api, alice, yarrow, date="2026-09-01")
    save_round(api, alice, zinfandel, date="2026-10-01")
    own = custom_course(api, alice, name="Alice Links")
    listed = lambda **params: api.client.get(
        "/api/courses", headers=headers, params={"user_id": alice["id"], **params}).json()

    first_page = [c["id"] for c in listed()]
    assert len(first_page) == 50
    assert first_page[:2] == [zinfandel, yarrow]
    assert first_page[2] == own
    assert first_page[3] == ids[0]

    every = [c["id"] for c in listed(limit=100)]
    assert len(set(every)) == len(every) == 62
    twin_oaks = every[56:62]
    assert {c["name"] for c in listed(limit=4, offset=58)} == {"Twin Oaks"}
    walked = [c["id"] for offset in range(56, 62, 2) for c in listed(limit=2, offset=offset)]
    assert walked == twin_oaks


def test_friends_list_shows_only_your_own_friendships(api):
    alice, bob, carol = (api.user(f"{n}@example.com") for n in ("alice", "bob", "carol"))
    code = api.client.get(f"/api/users/{bob['id']}", headers=bob["headers"]).json()["friend_code"]
    friendship = api.client.post("/api/users/me/friends", headers=alice["headers"],
                                 json={"addressee_friend_code": code}).json()["id"]
    friends = lambda user, query="": api.client.get(f"/api/users/me/friends{query}", headers=user["headers"])
    rows = lambda user, query="": [(f["id"], f["requester_id"], f["addressee_id"], f["status"])
                                   for f in friends(user, query).json()]

    pending = [(friendship, alice["id"], bob["id"], "pending")]
    assert rows(alice) == rows(bob) == pending
    assert rows(carol) == []
    assert rows(bob, "?status=accepted") == []
    assert api.client.patch(f"/api/users/me/friends/{friendship}", headers=bob["headers"],
                            json={"status": "accepted"}).status_code == 200
    assert rows(bob, "?status=accepted") == [(friendship, alice["id"], bob["id"], "accepted")]
    assert rows(carol, "?status=accepted") == []
    assert friends(bob, "?status=bogus").status_code == 422


async def _sql(url: str, query: str, *args) -> None:
    conn = await asyncpg.connect(url)
    try:
        await conn.execute(query, *args)
    finally:
        await conn.close()


def backdate_tokens(api: Api, email: str, column: str) -> None:
    asyncio.run(_sql(api.url, f"""UPDATE users.auth_tokens
                                    SET {column} = (now() AT TIME ZONE 'UTC') - interval '2 minutes'
                                    WHERE user_id = (SELECT id FROM users.users WHERE email = $1)""", email))


def test_resend_verification_and_the_emailed_link(api):
    sent = lambda: [kind for kind, _, _ in api.emails].count("verify")
    resend = lambda email: api.client.post("/api/auth/resend-verification", json={"email": email})
    api.register("cy@example.com")
    first = api.token_from("verify", "cy@example.com")

    assert (resend("cy@example.com").status_code, sent()) == (200, 1)
    neutral = {"message": VERIFICATION_SENT_IF_ACCOUNT_EXISTS}
    assert (resend("nobody@example.com").json(), sent()) == (neutral, 1)
    backdate_tokens(api, "cy@example.com", "created_at")
    assert (resend("cy@example.com").status_code, sent()) == (200, 2)
    second = api.token_from("verify", "cy@example.com")
    assert second != first
    assert api.client.post("/api/auth/verify-email", json={"token": first}).status_code == 400

    opened = api.client.get("/api/auth/verify-email", params={"token": second})
    assert opened.status_code == 200, opened.text
    me = api.client.get("/api/auth/me")
    assert (me.status_code, me.json()["email"]) == (200, "cy@example.com")
    api.client.cookies.clear()

    backdate_tokens(api, "cy@example.com", "created_at")
    assert (resend("cy@example.com").status_code, sent()) == (200, 2)
    assert (resend("ghost@example.com").status_code, sent()) == (200, 2)

    api.register("dee@example.com")
    backdate_tokens(api, "dee@example.com", "expires_at")
    expired = api.client.get("/api/auth/verify-email", params={"token": api.token_from("verify", "dee@example.com")})
    assert expired.status_code == 400
    assert api.login("dee@example.com").status_code == 403


def png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 20), "white").save(buffer, format="PNG")
    return buffer.getvalue()


class MemoryReportStore:
    def __init__(self):
        self.reports = []

    async def save(self, report) -> bool:
        self.reports.append(report)
        return True


def report_metadata(**overrides) -> str:
    return json.dumps({"schema_version": 1, "retry_key": str(uuid.uuid4()), "category": "unreadable_scores",
                       "stage": "parse", "http_status": 422} | overrides)


def test_failed_scan_reports_are_anonymous_and_validated(api):
    alice = api.user("alice@example.com")
    image = png_bytes()
    post = lambda name, data, metadata=None, extra=None: api.client.post(
        "/api/scan/reports", headers=alice["headers"], files={"file": (name, data, "image/png")},
        data={"metadata": metadata or report_metadata()} | (extra or {}))

    api.client.app.dependency_overrides[scan_reports.get_scan_report_store] = lambda: None
    unavailable = post("card.png", image)
    assert (unavailable.status_code, unavailable.json()["code"]) == (503, "report_storage_unavailable")

    store = MemoryReportStore()
    api.client.app.dependency_overrides[scan_reports.get_scan_report_store] = lambda: store
    assert post("card.png", image, extra={"user_id": alice["id"]}).status_code == 422
    assert post("card.png", image, metadata=report_metadata(note="free text")).status_code == 422
    assert post("card.gif", image).status_code == 400
    assert post("card.png", b"not an image at all").status_code == 400
    assert store.reports == []

    key = str(uuid.uuid4())
    saved = post("card.png", image, metadata=report_metadata(retry_key=key))
    assert (saved.status_code, saved.json()) == (200, {"status": "saved"})
    [report] = store.reports
    assert {f.name for f in dataclasses.fields(report)} == {
        "image", "media_type", "retry_key", "category", "stage", "http_status", "schema_version",
        "reason", "holes", "message"}
    assert (report.image, report.media_type, str(report.retry_key), report.category) == (
        image, "image/png", key, "unreadable_scores")
    assert (report.reason, report.holes, report.message) == (None, (), None)


@pytest.mark.parametrize(("card", "name", "reason"), [
    (lambda: nine_hole_card(("Sam", replaced([5] * 9, 6, None))), "", "HOLE_NOT_READ"),
    (lambda: nine_hole_card(("Sam", [None, *[5] * 3, None, *[5] * 4])), "", "HOLES_NOT_READ"),
    (lambda: split_card([("Tucker", [5] * 9)], [("Tucker", [5] * 9), ("Sam", [5] * 9)]), "Tucker", "UNEVEN_NINES"),
    (lambda: nine_hole_card(("Sam", [5] * 9)), "Zed", "PLAYER_NAME_NOT_FOUND"),
    (lambda: nine_hole_card(("", [None] * 9)), "G", "UNREADABLE_SCORE_ROWS"),    (lambda: (FRONT_PHOTO, NO_HOLE_NUMBERS), "Tucker", "HOLE_NUMBERS_NOT_FOUND"),
    (lambda: (FRONT_PHOTO, WHOLE_CARD), "Tucker", "TOO_MANY_HOLES"),
    (lambda: (FRONT_PHOTO, FRONT_PHOTO), "Tucker", "TWO_FRONT_NINES"),
    (lambda: (BACK_PHOTO, BACK_PHOTO), "Tucker", "TWO_BACK_NINES"),
    (lambda: two_halves(*GOLFERS_OUT_OF_ORDER[0]), "Tucker", "GOLFERS_DONT_MATCH"),
    (lambda: two_halves(TWO_GOLFERS_FRONT, [("", TUCKER_BACK)]), "Tucker", "UNEVEN_NINES"),
])
def test_a_failed_scans_report_keeps_its_reason_and_the_message_the_golfer_saw(api, card, name, reason):
    context, text = f"my name is {name}. no putts recorded", card()
    failed = (
        scan_two(api, *text, context) if isinstance(text, tuple)
        else scan_ocr_text(api, api.user("alice@example.com"), context, card=text)
    )
    failure = {key: value for key, value in failed.json()["failure"].items() if key != "photos"}
    assert failure["reason"] == reason
    store = MemoryReportStore()
    api.client.app.dependency_overrides[scan_reports.get_scan_report_store] = lambda: store

    saved = api.client.post("/api/scan/reports", files={"file": ("card.png", png_bytes(), "image/png")},
                            data={"metadata": report_metadata(**failure)})

    assert (saved.status_code, saved.json()) == (200, {"status": "saved"})
    [report] = store.reports
    assert (report.reason, list(report.holes)) == (reason, failure["holes"])
    assert report.message == failed.json()["detail"]
    assert name not in str(report.message).split()


@pytest.mark.parametrize("extra", [
    {"reason": "TUCKERS_PRIVATE_NOTE"},
    {"reason": "HOLE_NOT_READ", "holes": [19]},
    {"reason": "HOLE_NOT_READ", "holes": [0]},
    {"reason": "HOLE_NOT_READ", "holes": ["7"]},
    {"reason": "HOLE_NOT_READ", "holes": [True]},
    {"reason": "HOLE_NOT_READ", "holes": ["Tuckers private note"]},
    {"reason": "HOLE_NOT_READ", "holes": []},
    {"reason": "HOLE_NOT_READ", "holes": [4, 7]},
    {"reason": "HOLES_NOT_READ", "holes": [7]},
    {"reason": "HOLES_NOT_READ", "holes": [7, 7]},
    {"reason": "HOLES_NOT_READ", "holes": [7, 4]},
    {"reason": "PLAYER_NAME_NOT_FOUND", "holes": [7]},
    {"reason": "DIFFERENT_NAME_ON_SCORES", "holes": [7]},
    {"reason": "UNEVEN_NINES", "holes": [7]},
    {"holes": [7]},
    {"reason": "HOLE_NOT_READ", "holes": [7], "category": "network_error"},
    {"message": "Tuckers private note"},
    {"reason": "PLAYER_NAME_NOT_FOUND", "message": "Tuckers private note"},
])
def test_a_report_takes_only_a_known_reason_and_real_holes(api, extra):
    store = MemoryReportStore()
    api.client.app.dependency_overrides[scan_reports.get_scan_report_store] = lambda: store

    refused = api.client.post("/api/scan/reports", files={"file": ("card.png", png_bytes(), "image/png")},
                              data={"metadata": report_metadata(**extra)})

    assert (refused.status_code, refused.json()) == (422, {"detail": REPORT_METADATA_INVALID})
    assert store.reports == []


def test_scan_uploads_are_rejected_before_ocr(api, scan_providers):
    alice = api.user("alice@example.com")
    extract = lambda name, data, content_type="image/jpeg": api.client.post(
        "/api/scan/extract", headers=alice["headers"], files={"file": (name, data, content_type)})
    card = (SCORECARD_DIR / "eaglevins_90.jpg").read_bytes()

    gif = extract("card.gif", card)
    assert (gif.status_code, gif.json()["failure"]["category"]) == (400, "invalid_upload")
    assert extract("card.jpg", card, content_type="text/html").status_code == 400
    fake = extract("card.jpg", b"<html>not a scorecard</html>")
    assert (fake.status_code, fake.json()["failure"]) == (400, {"category": "invalid_upload", "stage": "upload"})
    too_big = extract("card.jpg", b"\0" * (scan_uploads.MAX_UPLOAD_BYTES + 1))
    assert (too_big.status_code, too_big.json()["failure"]["category"]) == (413, "invalid_upload")
    ocr = api.client.post("/api/scan/ocr", headers=alice["headers"],
                          files={"file": ("card.jpg", b"<html>not a scorecard</html>", "image/jpeg")})
    assert ocr.status_code == 400
    assert scan_providers["ocr"] == []
    assert extract("card.jpg", card).status_code != 400


def test_login_locks_after_five_failed_attempts(api):
    api.user("alice@example.com")

    assert [api.login("alice@example.com", password="wrong password!").status_code for _ in range(5)] == [401] * 5
    locked = api.login("alice@example.com")
    assert locked.status_code == 429
    assert int(locked.headers["Retry-After"]) > 0


def test_signup_is_rate_limited_per_email(api, monkeypatch):
    monkeypatch.setenv("REGISTER_RATE_LIMIT_PER_EMAIL_ATTEMPTS", "2")
    attempt = lambda email: api.client.post(
        "/api/auth/register", json={"name": "Eve", "email": email, "password": PASSWORD})

    attempts = [attempt("eve@example.com") for _ in range(3)]
    assert [a.status_code for a in attempts] == [201, 409, 429]
    assert attempts[2].headers["Retry-After"].isdigit()
    assert attempt("other@example.com").status_code == 201


def test_anonymous_scans_and_reports_are_rate_limited(api, scan_providers):
    alice = api.user("alice@example.com")
    api.client.app.dependency_overrides[scan_reports.get_scan_report_store] = lambda: None
    ocr = lambda headers=None: api.client.post(
        "/api/scan/ocr", headers=headers or {}, files=upload()).status_code

    assert [ocr() for _ in range(6)] == [200] * 6
    assert ocr() == 429
    assert ocr(alice["headers"]) == 200

    report = lambda: api.client.post(
        "/api/scan/reports", files={"file": ("card.png", png_bytes(), "image/png")},
        data={"metadata": report_metadata()}).status_code
    assert [report() for _ in range(10)] == [503] * 10
    assert report() == 429


def test_hole_scores_cannot_set_net_score(api):
    alice = api.user("alice@example.com")
    course = custom_course(api, alice)
    scores = [{"hole_number": n, "strokes": p} for n, p in PARS.items()]
    with_net = [scores[0] | {"net_score": 3}, *scores[1:]]

    save = api.client.post("/api/scan/save", headers=alice["headers"],
                           json={"course_id": course, "tee_box": "Blue", "hole_scores": with_net})
    assert save.status_code == 422, save.text
    assert api.client.get(f"/api/rounds/user/{alice['id']}", headers=alice["headers"]).json() == []

    round_id = save_round(api, alice, course)
    before = api.client.get(f"/api/rounds/{round_id}", headers=alice["headers"]).json()
    edit = api.client.put(f"/api/rounds/{round_id}", headers=alice["headers"],
                          json={"hole_scores": [{"hole_number": 1, "strokes": 3, "net_score": 2}]})
    assert edit.status_code == 422, edit.text
    assert api.client.get(f"/api/rounds/{round_id}", headers=alice["headers"]).json() == before


def test_api_schema_has_unique_operation_ids_and_status_routes_still_answer(api):
    schema = api.client.get("/openapi.json")
    assert schema.status_code == 200
    ids = [op["operationId"] for item in schema.json()["paths"].values() for op in item.values()]
    assert len(ids) == len(set(ids))
    assert {"/", "/health", "/api/health"}.isdisjoint(schema.json()["paths"])

    for path in ("/", "/health", "/api/health"):
        assert api.client.get(path).status_code == 200, path
        head = api.client.head(path)
        assert (head.status_code, head.content) == (200, b""), path


def test_scan_rejects_a_fake_pdf_and_sends_a_real_one_to_ocr_unchanged(api, scan_providers):
    alice = api.user("alice@example.com")
    fake = api.client.post("/api/scan/extract", headers=alice["headers"],
                           files={"file": ("card.pdf", b"%PDF-but the rest is not a PDF", "application/pdf")})
    assert (fake.status_code, fake.json()["failure"]) == (400, {"category": "invalid_upload", "stage": "upload"})
    assert scan_providers["ocr"] == []

    real = pdf_card(pages=1)
    ocr = api.client.post("/api/scan/ocr", headers=alice["headers"], files={"file": ("card.pdf", real, "application/pdf")})
    assert ocr.status_code == 200, ocr.text
    assert scan_providers["ocr_bytes"] == [real]


def test_anonymous_ocr_works_without_a_database(api, scan_providers):
    alice = api.user("alice@example.com")
    database = api.client.app.state.db_manager
    api.client.app.state.db_manager = None
    try:
        ocr = api.client.post("/api/scan/ocr", files=upload())
        assert ocr.status_code == 200, ocr.text
        assert scan_providers["ocr"] == ["JPEG"]
        assert api.client.get(f"/api/rounds/user/{alice['id']}", headers=alice["headers"]).status_code == 503
    finally:
        api.client.app.state.db_manager = database


def test_scans_leave_no_temporary_files_behind(api, scan_providers, monkeypatch, tmp_path):
    alice = api.user("alice@example.com")
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    raw_photo = io.BytesIO()
    Image.new("RGB", (2400, 1800), "white").save(raw_photo, "PNG")
    post = lambda path, files, **data: api.client.post(
        path, headers=alice["headers"], files={"file": files}, data=data or None)

    assert post("/api/scan/ocr", ("card.png", raw_photo.getvalue(), "image/png")).status_code == 200
    assert post("/api/scan/extract", ("card.png", raw_photo.getvalue(), "image/png"),
                user_context=EAGLE_VINES["user_context"]).status_code == 200
    assert post("/api/scan/extract", ("card.jpg", b"not an image", "image/jpeg")).status_code == 400
    assert post("/api/scan/extract", ("card.jpg", b"\0" * (scan_uploads.MAX_UPLOAD_BYTES + 1), "image/jpeg")).status_code == 413
    assert scan_providers["ocr"] == ["JPEG", "JPEG"]
    assert list(tmp_path.iterdir()) == []

from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from api.request_models import SaveRoundRequest
from models import Course, Hole
from services.golfcourse_api_service import ProviderTee
from services.scan_service import ReviewedScan, ScanSaveRejected, ScanService
from tests.integration.helpers import create_user


pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

PARS = [4, 3, 5, 4, 4, 3, 5, 4, 4]
BLUE = [400, 180, 520, 410, 390, 170, 540, 380, 420]


async def make_scan(database_manager, user_id: str, **overrides) -> ReviewedScan:
    payload = {
        "course_name": "Transaction Links",
        "course_location": "Scanned City, CA",
        "tee_box": "Blue",
        "all_tees": [{"color": "Blue", "course_rating": 71.2, "slope_rating": 125,
                      "hole_yardages": {str(n): y for n, y in enumerate(BLUE, start=1)}}],
        "course_holes": [{"hole_number": n, "par": par, "handicap": n} for n, par in enumerate(PARS, start=1)],
        "hole_scores": [{"hole_number": n, "strokes": par, "putts": 2} for n, par in enumerate(PARS, start=1)],
    }
    payload.update(overrides)
    request = SaveRoundRequest.model_validate(payload)
    course = await database_manager.courses.get_course(str(request.course_id)) if request.course_id else None
    return request.to_reviewed_scan(str(user_id), course)


def make_service(database_manager, *, blue=BLUE):
    provider = SimpleNamespace(
        search_external_courses=AsyncMock(),
        get_course_details=AsyncMock(return_value=[
            ProviderTee(
                "male", "Championship", dict(enumerate(PARS, start=1)), dict(enumerate(blue, start=1)),
                len(PARS), course_rating=71.2, slope_rating=125,
            )
        ]),
    )
    return ScanService(database_manager, provider), provider


async def count(database_manager, sql: str, *args) -> int:
    async with database_manager._pool.acquire() as conn:
        return await conn.fetchval(sql, *args)


@pytest.mark.parametrize("nine, size", [("front", 18), ("front", 9), ("back", 18)])
async def test_failed_round_write_rolls_back_the_new_course(database_manager, nine, size):
    user = await create_user(database_manager, email="rollback@example.com")
    service, _ = make_service(database_manager)
    real_create_round = database_manager.rounds.create_round

    async def create_round_then_fail(*args, **kwargs):
        await real_create_round(*args, **kwargs)
        raise RuntimeError("simulated failure after the round insert")

    database_manager.rounds.create_round = create_round_then_fail
    new_course = await first_nine_scan(database_manager, user.id, nine, course_total_holes=size)

    with pytest.raises(RuntimeError, match="simulated failure"):
        await service.save_reviewed_scan(new_course)

    database_manager.rounds.create_round = real_create_round
    assert await count(database_manager, "SELECT COUNT(*) FROM courses.courses") == 0
    assert await count(database_manager, "SELECT COUNT(*) FROM courses.tees") == 0
    assert await count(database_manager, "SELECT COUNT(*) FROM users.rounds") == 0


async def test_verified_pick_creates_one_master_and_later_saves_link_to_it(database_manager):
    first = await create_user(database_manager, email="first@example.com")
    second = await create_user(database_manager, email="second@example.com")
    service, provider = make_service(database_manager)

    saved_first = await service.save_reviewed_scan(await make_scan(database_manager, first.id, external_course_id="ext-tx"))
    saved_second = await service.save_reviewed_scan(await make_scan(database_manager, second.id, external_course_id="ext-tx"))

    master = saved_first.course
    assert (master.user_id, master.external_course_id, master.location) == (None, "ext-tx", None)
    assert (master.get_tee("Blue").course_rating, master.get_tee("Blue").slope_rating) == (71.2, 125)
    assert saved_second.course.id == master.id
    assert await count(database_manager, "SELECT COUNT(*) FROM courses.courses") == 1
    provider.get_course_details.assert_awaited_once()


async def test_unverified_pick_creates_user_course_without_provider_id(database_manager):
    user = await create_user(database_manager, email="unverified@example.com")
    service, _ = make_service(database_manager, blue=[y + 1 for y in BLUE])

    saved = await service.save_reviewed_scan(await make_scan(database_manager, user.id, external_course_id="ext-off"))

    assert (saved.course.user_id, saved.course.external_course_id) == (user.id, None)


async def test_verified_scan_updates_stale_master_and_reorders_handicaps(database_manager):
    user = await create_user(database_manager, email="stale@example.com")
    service, _ = make_service(database_manager)
    stale = [y - 10 for y in BLUE]
    seed, _ = make_service(database_manager, blue=stale)
    seeded = await seed.save_reviewed_scan(await make_scan(database_manager,
        user.id,
        external_course_id="ext-stale",
        all_tees=[{"color": "Blue", "hole_yardages": {str(n): y for n, y in enumerate(stale, start=1)}}],
    ))
    reordered = [{"hole_number": n, "par": par, "handicap": 10 - n} for n, par in enumerate(PARS, start=1)]

    await service.save_reviewed_scan(await make_scan(database_manager, user.id, course_id=seeded.course.id, course_holes=reordered))

    master = await database_manager.courses.get_course(seeded.course.id)
    assert dict(master.get_tee("Blue").hole_yardages) == dict(enumerate(BLUE, start=1))
    assert [hole.handicap for hole in master.holes] == [10 - n for n in range(1, 10)]
    assert await count(database_manager, "SELECT COUNT(*) FROM users.rounds") == 2


async def half_known_links(database_manager, user_id: str) -> Course:
    return await database_manager.courses.create_course(Course(
        name="Oak Links", total_holes=18,
        holes=[Hole(number=n, par=par, handicap=2 * n - 1) for n, par in enumerate(PARS, start=1)],
    ), user_id=user_id)


async def back_nine_scan(database_manager, user_id: str, pars, *, tee="Blue", **fields) -> ReviewedScan:
    return await make_scan(database_manager, user_id, **{
        "course_name": "Oak Links", "nine": "back", "tee_box": tee,
        "all_tees": [{"color": tee, "hole_yardages": {str(n): y for n, y in enumerate(BLUE, start=10)}}],
        "course_holes": [{"hole_number": n, "par": par, "handicap": 2 * (n - 9)} for n, par in enumerate(pars, start=10)],
        "hole_scores": [{"hole_number": n, "strokes": 5} for n in range(10, 19)],
    } | fields)


async def first_nine_scan(database_manager, user_id: str, nine: str, **fields) -> ReviewedScan:
    if nine == "back":
        return await back_nine_scan(database_manager, user_id, PARS, **fields)
    return await make_scan(database_manager, user_id, **{"nine": "front", "course_total_holes": 18} | fields)


def save_first(database_manager, service, scan: ReviewedScan) -> None:
    real_transaction = database_manager.transaction

    @asynccontextmanager
    async def transaction_after_the_other_save():
        database_manager.transaction = real_transaction
        await service.save_reviewed_scan(scan)
        async with real_transaction() as conn:
            yield conn

    database_manager.transaction = transaction_after_the_other_save


@pytest.mark.parametrize("picked", [False, True])
async def test_two_saves_at_once_never_mix_the_pars_of_two_courses(database_manager, picked):
    user = await create_user(database_manager, email="at-once@example.com")
    service, _ = make_service(database_manager)
    course = await half_known_links(database_manager, user.id)
    other_pars = [5, *PARS[1:]]
    late = await back_nine_scan(database_manager, user.id, other_pars, **({"course_id": course.id} if picked else {}))
    save_first(database_manager, service, await back_nine_scan(database_manager, user.id, PARS))

    if picked:
        saved = await service.save_reviewed_scan(late)
        assert [score.par_played for score in saved.hole_scores] == PARS
    else:
        with pytest.raises(ScanSaveRejected, match="with different pars"):
            await service.save_reviewed_scan(late)

    stored = await database_manager.courses.get_course(course.id)
    assert [hole.par for hole in stored.holes] == PARS + PARS
    assert await count(database_manager, "SELECT COUNT(*) FROM users.rounds") == (2 if picked else 1)


async def test_a_tee_added_by_another_save_a_moment_ago_is_joined_not_repeated(database_manager):
    user = await create_user(database_manager, email="tee-at-once@example.com")
    service, _ = make_service(database_manager)
    course = await half_known_links(database_manager, user.id)
    late = await back_nine_scan(database_manager, user.id, PARS, tee="Blue Tees", course_id=course.id)
    save_first(database_manager, service, await make_scan(database_manager, user.id, course_id=course.id, nine="front"))

    saved = await service.save_reviewed_scan(late)

    [blue] = (await database_manager.courses.get_course(course.id)).tees
    assert (blue.color, blue.hole_yardages) == ("Blue", dict(enumerate(BLUE + BLUE, start=1)))
    assert saved.tee_box == "Blue"


@pytest.mark.parametrize("nine", ["front", "back"])
@pytest.mark.parametrize("picked_online", [{}, {"external_course_id": "ext-oak"}], ids=["typed", "online search"])
async def test_saving_the_same_first_nine_twice_makes_one_course(database_manager, picked_online, nine):
    user = await create_user(database_manager, email="twice@example.com")
    service, provider = make_service(database_manager)
    scan = await first_nine_scan(database_manager, user.id, nine, **picked_online)
    save_first(database_manager, service, scan)

    with pytest.raises(ScanSaveRejected, match="already exists"):
        await service.save_reviewed_scan(scan)
    again = await service.save_reviewed_scan(scan)

    assert await count(database_manager, "SELECT COUNT(*) FROM courses.courses") == 1
    assert await count(database_manager, "SELECT COUNT(*) FROM users.rounds WHERE course_id=$1", again.course.id) == 2
    assert again.course.is_half_known()
    provider.get_course_details.assert_not_awaited()

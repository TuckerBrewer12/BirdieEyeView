from uuid import UUID

import pytest

from database.exceptions import DuplicateError
from models import Course, Hole, Tee
from models.hole_layout import BACK_NINE, FRONT_NINE, FULL_ROUND
from models.tee import TeeRating
from tests.integration.helpers import create_course, create_user


pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_create_course_persists_holes_and_tee_yardages(database_manager):
    course = await create_course(database_manager)

    assert len(course.holes) == 18
    assert course.get_tee("blue").hole_yardages[18] == 440


async def test_find_course_by_name_matches_exact_and_fuzzy_names(database_manager):
    course = await create_course(
        database_manager,
        name="Pebble Integration",
        location="Monterey, CA",
    )

    exact = await database_manager.courses.find_course_by_name(
        "PEBBLE INTEGRATION",
        "monterey, ca",
    )
    fuzzy = await database_manager.courses.find_course_by_name("Pebble Integrtion")

    assert exact.id == course.id
    assert fuzzy.id == course.id


@pytest.mark.parametrize(
    ("name", "location", "searcher", "expected"),
    [
        ("lakeside dunes", None, "owner", "owned"),
        ("lakeside dunes", "carmel, ca", "owner", "owned"),
        ("lakeside dunes", "carmel, ca", None, None),
        ("lakeside dunes", "carmel, ca", "outsider", None),
        ("Dunes", None, "owner", "owned"),
        ("Dunes", "Carmel", "owner", "owned"),
        ("Dunes", "Carmel", None, None),
        ("Park", "Carmel", "owner", None),
        ("Lakesyde Dunes", None, "owner", "owned"),
        ("Lakesyde Dunes", "Carmel", "owner", "owned"),
        ("Lakesyde Dunes", "Carmel", "outsider", None),
        ("lakeside park", None, None, "master"),
        ("Lakeside Park", None, "outsider", "master"),
        ("Lakeside Park", "Monterey, CA", "owner", "master"),
    ],
)
async def test_find_course_by_name_tries_exact_then_contains_then_similar_within_the_searchers_courses(
    database_manager, name, location, searcher, expected
):
    owner = await create_user(database_manager, email="lakeside-owner@example.com")
    outsider = await create_user(database_manager, email="lakeside-outsider@example.com")
    courses = {
        "master": await create_course(
            database_manager, name="Lakeside Park", location="Monterey, CA", external_course_id=None
        ),
        "owned": await create_course(
            database_manager, name="Lakeside Dunes", location="Carmel, CA", external_course_id=None, user_id=owner.id
        ),
    }
    searchers = {"owner": owner.id, "outsider": outsider.id, None: None}

    found = await database_manager.courses.find_course_by_name(name, location, searchers[searcher])

    assert (found.id if found else None) == (courses[expected].id if expected else None)


async def test_search_courses_matches_location(database_manager):
    course = await create_course(
        database_manager,
        name="Pebble Integration",
        location="Monterey, CA",
    )

    results = await database_manager.courses.search_course_summaries("Monterey")

    assert [result.id for result in results] == [course.id]


async def test_list_courses_includes_master_and_owned_courses(database_manager):
    owner = await create_user(database_manager, email="course-owner@example.com")
    other_user = await create_user(database_manager, email="other-owner@example.com")
    master_course = await create_course(database_manager, name="Master Integration")
    custom_course = await create_course(
        database_manager,
        name="Owned Integration",
        external_course_id="owned-course-1",
        user_id=owner.id,
    )

    owner_courses = await database_manager.courses.list_course_summaries(user_id=owner.id)
    other_courses = await database_manager.courses.list_course_summaries(user_id=other_user.id)

    assert {course.id for course in owner_courses} == {master_course.id, custom_course.id}
    assert {course.id for course in other_courses} == {master_course.id}


async def test_clone_course_copies_children_for_owner(database_manager):
    owner = await create_user(database_manager, email="clone-owner@example.com")
    source = await create_course(database_manager, name="Clone Integration")

    cloned = await database_manager.courses.clone_course(source.id, owner.id)

    assert cloned.user_id == owner.id
    assert cloned.get_tee("Blue").hole_yardages == source.get_tee("Blue").hole_yardages


async def test_duplicate_master_course_raises_duplicate_error(database_manager):
    await create_course(
        database_manager,
        name="Pebble Integration",
        location="Monterey, CA",
    )

    with pytest.raises(DuplicateError):
        await create_course(
            database_manager,
            name="PEBBLE INTEGRATION",
            location="monterey, ca",
            external_course_id="duplicate-master",
        )


async def _unrated_course(database_manager):
    user = await create_user(database_manager, email="gaps@example.com")
    return await database_manager.courses.create_course(
        Course(
            name="Gap Links",
            total_holes=18,
            holes=[Hole(number=n, par=4, handicap=n) for n in FULL_ROUND],
            tees=[Tee(color="Blue", hole_yardages={n: 400 for n in FULL_ROUND})],
        ),
        user_id=user.id,
    )


async def _blue(database_manager, course):
    return (await database_manager.courses.get_course(course.id)).get_tee("Blue")


async def test_gap_fill_puts_a_course_layout_rating_on_the_tee_with_its_coverage(database_manager):
    course = await _unrated_course(database_manager)

    await database_manager.courses.fill_course_gaps(course.id, [], "Blue", 125, 71.2, rating_holes=FULL_ROUND)

    blue = await _blue(database_manager, course)
    assert (blue.course_rating, blue.slope_rating, blue.rating_holes, blue.ratings) == (71.2, 125.0, FULL_ROUND, [])


async def test_gap_fill_keeps_a_nine_hole_rating_beside_the_tee_and_never_overwrites(database_manager):
    course = await _unrated_course(database_manager)
    fill = database_manager.courses.fill_course_gaps

    await fill(course.id, [], "Blue", 118, 35.2, rating_holes=FRONT_NINE)
    await fill(course.id, [], "Blue", 120, 36.0, rating_holes=FRONT_NINE)
    blue = await _blue(database_manager, course)
    assert (blue.course_rating, blue.slope_rating, blue.rating_holes) == (None, None, None)

    await fill(course.id, [], "Blue", 125, 71.2, rating_holes=FULL_ROUND)
    await fill(course.id, [], "Blue", 130, 73.0, rating_holes=FULL_ROUND)
    blue = await _blue(database_manager, course)
    assert (blue.course_rating, blue.slope_rating, blue.rating_holes) == (71.2, 125.0, FULL_ROUND)
    assert [(r.hole_numbers, r.course_rating, r.slope_rating) for r in blue.ratings] == [(FRONT_NINE, 35.2, 118.0)]


async def test_gap_fill_without_coverage_keeps_the_whole_layout_reading(database_manager):
    course = await _unrated_course(database_manager)

    await database_manager.courses.fill_course_gaps(course.id, [], "Blue", 125, 71.2)

    blue = await _blue(database_manager, course)
    assert (blue.course_rating, blue.slope_rating, blue.rating_holes, blue.ratings) == (71.2, 125.0, None, [])


async def test_gap_fill_creates_a_new_tee_with_only_its_nine_hole_rating(database_manager):
    course = await _unrated_course(database_manager)

    await database_manager.courses.fill_course_gaps(course.id, [], "Gold", 118, 35.2, rating_holes=FRONT_NINE)

    gold = (await database_manager.courses.get_course(course.id)).get_tee("Gold")
    assert (gold.course_rating, gold.slope_rating, gold.rating_holes) == (None, None, None)
    assert [(r.hole_numbers, r.course_rating, r.slope_rating) for r in gold.ratings] == [(FRONT_NINE, 35.2, 118.0)]


async def test_gap_fill_on_a_course_without_a_known_layout_records_the_coverage(database_manager):
    user = await create_user(database_manager, email="no-layout@example.com")
    course = await database_manager.courses.create_course(
        Course(name="Twelve Holes", holes=[Hole(number=n, par=4) for n in range(1, 13)],
               tees=[Tee(color="Blue", hole_yardages={n: 400 for n in range(1, 13)})]),
        user_id=user.id,
    )

    await database_manager.courses.fill_course_gaps(course.id, [], "Blue", 118, 35.2, rating_holes=FRONT_NINE)

    blue = await _blue(database_manager, course)
    assert (course.total_holes, blue.course_rating, blue.slope_rating, blue.rating_holes, blue.ratings) == (
        None, 35.2, 118.0, FRONT_NINE, []
    )


async def test_provider_lookup_prefers_the_master_and_never_another_golfers_copy(database_manager):
    owner = await create_user(database_manager, email="provider-owner@example.com")
    other = await create_user(database_manager, email="provider-other@example.com")
    master = await create_course(database_manager, name="Provider Links", external_course_id="ext-lookup")
    own = await create_course(database_manager, name="Provider Links", external_course_id="ext-lookup", user_id=owner.id)
    foreign = await create_course(
        database_manager, name="Only Theirs", external_course_id="ext-theirs", user_id=other.id
    )
    find = database_manager.courses.find_course_by_external_id

    assert (await find("ext-lookup", user_id=owner.id)).id == master.id
    assert (await find("ext-lookup")).id == master.id
    assert await find("ext-theirs", user_id=owner.id) is None
    assert (await find("ext-theirs", user_id=other.id)).id == foreign.id
    assert own.id != master.id


async def test_owned_name_lookup_is_case_blind_owner_scoped_and_oldest_first(database_manager):
    owner = await create_user(database_manager, email="named-owner@example.com")
    other = await create_user(database_manager, email="named-other@example.com")
    first = await create_course(database_manager, name="Home Links", location="North", external_course_id=None, user_id=owner.id)
    await create_course(database_manager, name="HOME LINKS", location="South", external_course_id=None, user_id=owner.id)
    await create_course(database_manager, name="Away Links", external_course_id=None, user_id=other.id)
    find = database_manager.courses.find_owned_course_by_exact_name

    assert (await find("home links", owner.id)).id == first.id
    assert await find("Away Links", owner.id) is None
    assert await find("Home", owner.id) is None


async def test_gap_fill_matches_a_differently_named_tee_by_yardage(database_manager):
    course = await _unrated_course(database_manager)

    await database_manager.courses.fill_course_gaps(
        course.id, [], "BLUE M 71/125", 125, 71.2, {n: 410 for n in FULL_ROUND}, rating_holes=FULL_ROUND
    )

    loaded = await database_manager.courses.get_course(course.id)
    assert [(t.color, t.course_rating, t.hole_yardages[1]) for t in loaded.tees] == [("Blue", 71.2, 400)]


async def test_gap_fill_fills_unknown_values_and_never_overwrites_known_ones(database_manager):
    course = await _unrated_course(database_manager)
    async with database_manager._pool.acquire() as conn:
        await conn.execute("UPDATE courses.holes SET par = NULL WHERE course_id = $1 AND hole_number = 2", UUID(course.id))
        await conn.execute("UPDATE courses.holes SET handicap = NULL WHERE course_id = $1 AND hole_number IN (3, 4)", UUID(course.id))
        await conn.execute("UPDATE courses.tee_yardages SET yardage = 0 WHERE hole_number = 1")
        await conn.execute("DELETE FROM courses.tee_yardages WHERE hole_number IN (2, 3)")

    scanned = [Hole(number=1, par=5, handicap=4), Hole(number=2, par=5, handicap=3), Hole(number=3, par=5, handicap=3)]
    await database_manager.courses.fill_course_gaps(course.id, scanned, "Blue", yardages={1: 450, 2: 0, 4: 450})

    loaded = await database_manager.courses.get_course(course.id)
    assert [(hole.par, hole.handicap) for hole in loaded.holes[:4]] == [(4, 1), (5, 2), (4, 3), (4, None)]
    yardages = loaded.get_tee("Blue").hole_yardages
    assert [yardages.get(number) for number in (1, 2, 3, 4)] == [0, 0, None, 400]


async def test_gap_fill_drops_a_handicap_another_hole_already_has(database_manager):
    course = await _unrated_course(database_manager)
    async with database_manager._pool.acquire() as conn:
        await conn.execute("UPDATE courses.holes SET handicap = NULL WHERE course_id = $1 AND hole_number = 2", UUID(course.id))

    await database_manager.courses.fill_course_gaps(course.id, [Hole(number=2, par=4, handicap=1)])

    loaded = await database_manager.courses.get_course(course.id)
    assert (loaded.get_hole(1).handicap, loaded.get_hole(2).handicap) == (1, None)


class _CountingConnection:
    def __init__(self, connection):
        self._connection, self.queries = connection, 0

    def __getattr__(self, name):
        method = getattr(self._connection, name)

        async def counted(*args, **kwargs):
            self.queries += 1
            return await method(*args, **kwargs)

        return counted


async def test_get_course_gives_each_tee_its_own_yardages_and_ratings_in_one_query(database_manager, postgres_pool):
    user = await create_user(database_manager, email="one-query@example.com")
    created = await database_manager.courses.create_course(
        Course(
            name="One Query Links",
            total_holes=18,
            holes=[Hole(number=n, par=3 + n % 3, handicap=19 - n) for n in reversed(FULL_ROUND)],
            tees=[
                Tee(
                    color="Blue",
                    hole_yardages={n: 400 + n for n in FULL_ROUND},
                    ratings=[TeeRating(hole_numbers=FRONT_NINE, course_rating=36.1, slope_rating=131)],
                ),
                Tee(
                    color="White",
                    hole_yardages={n: 300 + n for n in FULL_ROUND},
                    ratings=[TeeRating(hole_numbers=BACK_NINE, course_rating=34.2, slope_rating=118)],
                ),
            ],
        ),
        user_id=user.id,
    )

    async with postgres_pool.acquire() as connection:
        counting = _CountingConnection(connection)
        course = await database_manager.courses.get_course(created.id, connection=counting)

    assert counting.queries == 1
    assert [hole.number for hole in course.holes] == list(FULL_ROUND)
    assert [hole.par for hole in course.holes] == [3 + n % 3 for n in FULL_ROUND]
    blue, white = course.get_tee("Blue"), course.get_tee("White")
    assert list(blue.hole_yardages.items()) == [(n, 400 + n) for n in FULL_ROUND]
    assert list(white.hole_yardages.items()) == [(n, 300 + n) for n in FULL_ROUND]
    assert [(r.hole_numbers, r.course_rating, r.slope_rating) for r in blue.ratings] == [(FRONT_NINE, 36.1, 131)]
    assert [(r.hole_numbers, r.course_rating, r.slope_rating) for r in white.ratings] == [(BACK_NINE, 34.2, 118)]


async def test_get_course_loads_a_course_without_tees_and_misses_an_unknown_id(database_manager):
    user = await create_user(database_manager, email="no-tees@example.com")
    created = await database_manager.courses.create_course(
        Course(name="Bare Links", total_holes=9, holes=[Hole(number=n, par=4) for n in FRONT_NINE]),
        user_id=user.id,
    )

    course = await database_manager.courses.get_course(created.id)

    assert (len(course.holes), course.tees) == (9, [])
    assert await database_manager.courses.get_course("00000000-0000-0000-0000-000000000000") is None

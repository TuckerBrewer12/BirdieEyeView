from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest

from database.exceptions import IntegrityError, NotFoundError
from models import FRONT_NINE, HoleScore, Round, Tee, TeeRating, UserTee
from services.round_service import link_course
from tests.integration.helpers import (
    create_course,
    create_round,
    create_user,
    create_user_tee,
    make_complete_scores,
    make_course,
)


pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def _create_linked_round(database_manager):
    user = await create_user(database_manager, email="round-owner@example.com")
    course = await create_course(
        database_manager,
        name="Round Integration",
        external_course_id="round-integration-1",
    )
    saved_round = await create_round(
        database_manager,
        user_id=user.id,
        course=course,
    )
    return user, course, saved_round


async def test_create_round_reassembles_course_and_scores(database_manager):
    _, course, saved_round = await _create_linked_round(database_manager)

    assert saved_round.course.id == course.id
    assert len(saved_round.hole_scores) == 18


async def test_create_round_backfills_par_from_course(database_manager):
    _, _, saved_round = await _create_linked_round(database_manager)

    assert all(score.par_played == 4 for score in saved_round.hole_scores)


async def test_round_summary_aggregates_hole_scores(database_manager):
    user, _, _ = await _create_linked_round(database_manager)

    summaries = await database_manager.rounds.get_round_summaries_for_user(user.id)

    summary = summaries[0]
    assert (
        summary.calculate_total_score(),
        summary.get_total_putts(),
        summary.calculate_front_nine(),
        summary.calculate_back_nine(),
    ) == (72, 36, 36, 36)
    assert len(summary.hole_scores) == 18


async def test_round_summary_reports_completeness_and_format(database_manager):
    user, course, _ = await _create_linked_round(database_manager)
    await database_manager.rounds.create_round(
        Round(
            course=course,
            date=datetime(2026, 9, 8, tzinfo=timezone.utc),
            hole_scores=[HoleScore(hole_number=n, strokes=4) for n in range(1, 4)],
        ),
        user.id,
    )

    summaries = await database_manager.rounds.get_round_summaries_for_user(user.id, limit=None)

    assert [(row.is_complete(), len(row.get_intended_holes())) for row in summaries] == [(False, 18), (True, 18)]


async def test_round_summaries_on_one_course_share_its_course(database_manager):
    user, course, _ = await _create_linked_round(database_manager)
    other = await create_course(database_manager, name="Second Course", external_course_id="round-integration-2")
    for day, played in ((2, course), (3, other), (4, course), (5, None)):
        await database_manager.rounds.create_round(
            Round(course=played, date=datetime(2026, 1, day, tzinfo=timezone.utc), hole_scores=make_complete_scores()),
            user.id,
        )

    summaries = await database_manager.rounds.get_round_summaries_for_user(user.id, limit=None)

    by_course = {}
    for summary in summaries:
        by_course.setdefault(summary.course.id if summary.course else None, set()).add(id(summary.course))
    assert {key: len(ids) for key, ids in by_course.items()} == {course.id: 1, other.id: 1, None: 1}
    assert sorted((s.course.name, s.course.get_par(), len(s.course.holes)) for s in summaries if s.course) == [
        ("Round Integration", 72, 18), ("Round Integration", 72, 18), ("Round Integration", 72, 18), ("Second Course", 72, 18),
    ]


async def test_rounds_without_a_limit_return_the_full_history(database_manager):
    user, course, _ = await _create_linked_round(database_manager)
    for day in range(2, 24):
        await database_manager.rounds.create_round(
            Round(course=course, date=datetime(2026, 1, day, tzinfo=timezone.utc), hole_scores=make_complete_scores()),
            user.id,
        )

    rounds = await database_manager.rounds.get_rounds_for_user(user.id, limit=None)

    assert len(rounds) == 23


async def test_the_latest_rounds_start_with_undated_ones_then_the_newest_dates(database_manager):
    user, course, _ = await _create_linked_round(database_manager)
    saved = {}
    for name, day in [("undated", None), ("third", 3), ("fifth", 5), ("fifth again", 5)]:
        played = datetime(2027, 1, day, tzinfo=timezone.utc) if day else None
        created = await database_manager.rounds.create_round(
            Round(course=course, date=played, hole_scores=make_complete_scores()), user.id
        )
        saved[created.id] = name

    latest = await database_manager.rounds.get_latest_rounds_for_user(user.id, limit=4)

    assert [saved[r.id] for r in latest] == ["undated", "fifth again", "fifth", "third"]


async def test_get_rounds_for_user_filters_by_course(database_manager):
    user, course, saved_round = await _create_linked_round(database_manager)

    rounds = await database_manager.rounds.get_rounds_for_user(
        user.id,
        course_id=course.id,
    )

    assert [round_.id for round_ in rounds] == [saved_round.id]


async def test_edit_recalculates_the_stored_total(database_manager):
    user, _, saved_round = await _create_linked_round(database_manager)

    edited = await database_manager.rounds.edit_round(
        saved_round.id, user_id=user.id, hole_changes={1: {"strokes": 5, "putts": 2}}, fields={}
    )

    assert edited.get_hole_score(1).strokes == 5
    assert edited.calculate_total_score() == 73
    async with database_manager._pool.acquire() as conn:
        stored = await conn.fetchval("SELECT total_score FROM users.rounds WHERE id = $1", UUID(saved_round.id))
    assert stored == 73


async def _create_unlinked_round(database_manager):
    user = await create_user(database_manager, email="round-owner@example.com")
    course = await create_course(database_manager, name="Round Integration")
    unlinked_round = await database_manager.rounds.create_round(
        Round(
            tee_box="Blue",
            course_name_played="Unlinked Integration",
            date=datetime(2026, 9, 6, tzinfo=timezone.utc),
            hole_scores=make_complete_scores(),
        ),
        user.id,
    )
    return user, course, unlinked_round


async def test_link_course_to_round_replaces_display_course_name(database_manager):
    user, course, unlinked_round = await _create_unlinked_round(database_manager)

    linked_round = await database_manager.rounds.link_course_to_round(
        unlinked_round.id,
        course.id,
        user_id=user.id,
    )

    assert linked_round.course.id == course.id
    assert linked_round.course_name_played is None


async def test_link_course_to_round_backfills_hole_metadata(database_manager):
    user, course, unlinked_round = await _create_unlinked_round(database_manager)

    linked_round = await database_manager.rounds.link_course_to_round(
        unlinked_round.id,
        course.id,
        user_id=user.id,
    )

    assert all(score.par_played == 4 for score in linked_round.hole_scores)
    assert all(score.handicap_played is not None for score in linked_round.hole_scores)


async def _stored_holes(conn, round_id):
    return await conn.fetch(
        """SELECT s.hole_number, s.par_played, s.handicap_played, h.hole_number AS linked_hole, h.course_id
           FROM users.hole_scores s LEFT JOIN courses.holes h ON h.id = s.hole_id
           WHERE s.round_id = $1 ORDER BY s.hole_number""",
        UUID(round_id),
    )


async def test_link_course_to_round_updates_every_hole_in_one_statement(database_manager):
    user, course, unlinked_round = await _create_unlinked_round(database_manager)
    logged = []

    async with database_manager._pool.acquire() as conn:
        with conn.query_logger(logged.append):
            await database_manager.rounds.link_course_to_round(
                unlinked_round.id, course.id, user_id=user.id, connection=conn
            )
        stored = await _stored_holes(conn, unlinked_round.id)

    assert len([entry for entry in logged if "UPDATE users.hole_scores" in entry.query]) == 1
    assert [tuple(hole) for hole in stored] == [
        (hole.number, hole.par, hole.handicap, hole.number, UUID(course.id)) for hole in course.holes
    ]


async def test_a_link_that_fails_on_one_hole_changes_nothing(database_manager):
    user, course, unlinked_round = await _create_unlinked_round(database_manager)

    async with database_manager._pool.acquire() as conn:
        await conn.execute(
            "ALTER TABLE users.hole_scores ADD CONSTRAINT reject_hole_10 CHECK (hole_number <> 10 OR hole_id IS NULL)"
        )
        read_round = "SELECT * FROM users.rounds WHERE id = $1"
        read_version = "SELECT version FROM users.stats_versions WHERE user_id = $1"
        before = (
            await _stored_holes(conn, unlinked_round.id),
            await conn.fetchrow(read_round, UUID(unlinked_round.id)),
            await conn.fetchval(read_version, UUID(user.id)),
        )

        with pytest.raises(IntegrityError, match="Invalid course relink or reference"):
            await database_manager.rounds.link_course_to_round(unlinked_round.id, course.id, user_id=user.id)

        after = (
            await _stored_holes(conn, unlinked_round.id),
            await conn.fetchrow(read_round, UUID(unlinked_round.id)),
            await conn.fetchval(read_version, UUID(user.id)),
        )
    assert after == before


@pytest.mark.parametrize("owned", [True, False])
async def test_linking_a_missing_round_is_not_found(database_manager, owned):
    user = await create_user(database_manager, email="round-owner@example.com")
    course = await create_course(database_manager, user_id=user.id if owned else None)

    with pytest.raises(NotFoundError, match="Round not found"):
        await link_course(database_manager, str(uuid4()), course, user.id)


async def test_delete_round_removes_owned_round(database_manager):
    user, _, saved_round = await _create_linked_round(database_manager)

    deleted = await database_manager.rounds.delete_round(
        saved_round.id,
        user_id=user.id,
    )

    assert deleted is True
    assert await database_manager.rounds.get_round(saved_round.id) is None


async def test_round_owner_lookup(database_manager):
    user, _, saved_round = await _create_linked_round(database_manager)
    lookup = database_manager.rounds.get_round_owner_id

    assert await lookup(str(saved_round.id)) == str(user.id)
    assert await lookup(str(uuid4())) is None
    assert await lookup("not-a-uuid") is None


async def test_played_courses_are_distinct_owner_scoped_and_ordered(database_manager):
    user = await create_user(database_manager, email="played@example.com")
    other = await create_user(database_manager, email="played-other@example.com")
    master = await create_course(database_manager, name="Same Name", external_course_id="played-master")
    copy = await create_course(database_manager, name="Same Name", external_course_id="played-copy", user_id=user.id)
    alpha = await create_course(database_manager, name="Alpha Links", external_course_id="played-alpha", user_id=user.id)
    theirs = await create_course(database_manager, name="Theirs", external_course_id="played-theirs", user_id=other.id)
    for course in (master, master, copy, alpha):
        await create_round(database_manager, user_id=user.id, course=course)
    await create_round(database_manager, user_id=other.id, course=theirs)

    played = await database_manager.rounds.get_played_courses_for_user(str(user.id))

    assert [course["id"] for course in played] == [str(alpha.id), *sorted([str(master.id), str(copy.id)])]


async def test_a_rounds_played_par_and_stroke_index_survive_the_database(database_manager):
    user = await create_user(database_manager, email="round-owner@example.com")
    saved = await database_manager.rounds.create_round(
        Round(
            course_name_played="Unlinked Integration",
            date=datetime(2026, 9, 6, tzinfo=timezone.utc),
            hole_scores=[
                HoleScore(hole_number=n, strokes=5, par_played=4, handicap_played=19 - n) for n in range(1, 19)
            ],
        ),
        user.id,
    )

    stored = await database_manager.rounds.get_round(saved.id, user_id=user.id)

    assert [(hs.par_played, hs.handicap_played) for hs in stored.hole_scores] == [(4, 19 - n) for n in range(1, 19)]


async def _rounds_read_one_at_a_time_and_in_bulk(database_manager, user):
    bulk = await database_manager.rounds.get_rounds_for_user(user.id, limit=None)
    single = [await database_manager.rounds.get_round(round_.id, user_id=user.id) for round_ in bulk]
    return single, bulk


async def test_a_round_reads_the_same_alone_and_in_a_users_history(database_manager):
    user = await create_user(database_manager, email="round-owner@example.com")
    course = await database_manager.courses.create_course(
        make_course(name="Rated Integration", external_course_id="rated-integration").model_copy(
            update={
                "tees": [
                    Tee(
                        color="Blue",
                        slope_rating=125,
                        course_rating=72.1,
                        hole_yardages={n: 350 + n * 5 for n in range(18, 0, -1)},
                        ratings=[TeeRating(hole_numbers=FRONT_NINE, course_rating=36.2, slope_rating=124)],
                    )
                ]
            }
        )
    )
    user_tee = await create_user_tee(database_manager, user_id=user.id, course_id=course.id)
    blue = await database_manager.rounds.create_round(
        Round(course=course, tee_box="Blue", hole_scores=make_complete_scores()), user.id
    )
    custom = await database_manager.rounds.create_round(
        Round(course=course, hole_scores=make_complete_scores()), user.id, user_tee_id=user_tee.id
    )
    unlinked = await create_round(database_manager, user_id=user.id, course_name_played="Unlinked Integration")
    async with database_manager._pool.acquire() as conn:
        tee_id = await conn.fetchval("SELECT tee_id FROM users.rounds WHERE id = $1", UUID(blue.id))
        await conn.execute("UPDATE users.rounds SET tee_box_played = NULL WHERE id = $1", UUID(blue.id))

    single, bulk = await _rounds_read_one_at_a_time_and_in_bulk(database_manager, user)

    assert tee_id is not None
    assert {round_.id for round_ in bulk} == {blue.id, custom.id, unlinked.id}
    assert [round_.model_dump_json() for round_ in single] == [round_.model_dump_json() for round_ in bulk]
    by_id = {round_.id: round_ for round_ in single}
    assert by_id[blue.id].tee_box == "Blue"
    assert by_id[blue.id].get_tee().get_rating(FRONT_NINE).course_rating == 36.2
    assert list(by_id[blue.id].get_tee().hole_yardages) == list(range(1, 19))
    assert by_id[custom.id].user_tee.id == user_tee.id
    assert by_id[unlinked.id].course is None and by_id[unlinked.id].course_name_played == "Unlinked Integration"


async def test_an_edited_round_reads_back_as_it_is_stored(database_manager):
    user, _, saved = await _create_linked_round(database_manager)

    edited = await database_manager.rounds.edit_round(
        saved.id, user_id=user.id, hole_changes={1: {"strokes": 6}}, fields={"notes": "Edited"}
    )

    stored = await database_manager.rounds.get_round(saved.id, user_id=user.id)
    assert edited.model_dump_json() == stored.model_dump_json()
    assert (edited.notes, edited.calculate_total_score()) == ("Edited", 74)


async def test_a_round_reads_its_custom_tee_ratings_alone_and_in_history(database_manager):
    user = await create_user(database_manager, email="round-owner@example.com")
    course = await create_course(database_manager)
    rated = await database_manager.user_tees.create_user_tee(
        UserTee(
            user_id=user.id,
            course_id=course.id,
            name="Rated Combo",
            ratings=[TeeRating(hole_numbers=FRONT_NINE, course_rating=35.9, slope_rating=121)],
        )
    )
    saved = await database_manager.rounds.create_round(
        Round(course=course, hole_scores=make_complete_scores()), user.id, user_tee_id=rated.id
    )

    single, bulk = await _rounds_read_one_at_a_time_and_in_bulk(database_manager, user)

    assert [round_.id for round_ in bulk] == [saved.id]
    assert [round_.user_tee.get_rating(FRONT_NINE).course_rating for round_ in single + bulk] == [35.9, 35.9]


async def test_a_round_summary_reads_its_course_holes_from_the_course(database_manager):
    user, course, _ = await _create_linked_round(database_manager)
    await database_manager.rounds.create_round(
        Round(
            course=course,
            date=datetime(2026, 9, 8, tzinfo=timezone.utc),
            hole_scores=[HoleScore(hole_number=n, strokes=5, par_played=3) for n in range(1, 4)],
        ),
        user.id,
    )
    await create_round(database_manager, user_id=user.id, course_name_played="Unlinked Integration")

    summaries = await database_manager.rounds.get_round_summaries_for_user(user.id, limit=None)

    linked = [summary for summary in summaries if summary.course is not None]
    assert [[(hole.number, hole.par) for hole in summary.course.holes] for summary in linked] == [
        [(n, 4) for n in range(1, 19)]
    ] * 2
    assert [score.par_played for score in linked[0].hole_scores] == [3, 3, 3]
    assert [summary.course for summary in summaries if summary.course_name_played] == [None]

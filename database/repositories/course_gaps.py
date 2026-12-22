from typing import Dict, List, Optional
from uuid import UUID

from models import Hole
from models.hole import HOLES_PER_NINE, HOLES_PER_ROUND
from models.hole_layout import FRONT_NINE, FULL_ROUND
from models.tee import best_yardage_match
from database.exceptions import IntegrityError


async def fill_hole_gaps(conn, course_id: UUID, total_holes: Optional[int], holes: List[Hole]) -> None:
    if total_holes == HOLES_PER_NINE and any(hole.number and hole.number > HOLES_PER_NINE for hole in holes):
        raise IntegrityError("Hole is outside the declared course layout")
    for hole in holes:
        if hole.number is None:
            continue
        handicap = hole.handicap
        if handicap is not None and await _handicap_taken_by_another_hole(conn, course_id, hole.number, handicap):
            handicap = None
        await conn.execute(
            """INSERT INTO courses.holes (course_id, hole_number, par, handicap)
               VALUES ($1, $2, $3, $4)
               ON CONFLICT (course_id, hole_number) DO UPDATE SET
                   par = CASE WHEN courses.holes.par IS NULL
                             THEN EXCLUDED.par ELSE courses.holes.par END,
                   handicap = CASE WHEN courses.holes.handicap IS NULL
                                  THEN EXCLUDED.handicap ELSE courses.holes.handicap END""",
            course_id,
            hole.number,
            hole.par,
            handicap,
        )
    if any(hole.number is not None and hole.par is not None for hole in holes):
        await conn.execute("UPDATE courses.courses SET par=NULL WHERE id=$1", course_id)


async def _handicap_taken_by_another_hole(conn, course_id: UUID, hole_number: int, handicap: int) -> bool:
    taken_by = await conn.fetchval(
        """SELECT hole_number FROM courses.holes
           WHERE course_id = $1 AND handicap = $2 AND hole_number <> $3
           LIMIT 1""",
        course_id,
        handicap,
        hole_number,
    )
    return taken_by is not None


async def grow_nine_hole_course(conn, course_id: UUID, holes: List[Hole]) -> None:
    front = list(FRONT_NINE)
    await conn.execute("UPDATE courses.courses SET total_holes=$2, par=NULL WHERE id=$1", course_id, HOLES_PER_ROUND)
    if {hole.handicap for hole in holes} == set(FULL_ROUND):
        await conn.execute("UPDATE courses.holes SET handicap=NULL WHERE course_id=$1", course_id)
    await conn.execute(
        """INSERT INTO courses.tee_ratings (tee_id, hole_numbers, course_rating, slope_rating)
           SELECT id, $2, course_rating, slope_rating FROM courses.tees
           WHERE course_id=$1 AND COALESCE(rating_holes, $2)=$2
             AND (course_rating IS NOT NULL OR slope_rating IS NOT NULL)
           ON CONFLICT (tee_id, hole_numbers) DO NOTHING""",
        course_id,
        front,
    )
    await conn.execute(
        """UPDATE courses.tees SET course_rating=NULL, slope_rating=NULL, rating_holes=NULL
           WHERE course_id=$1 AND COALESCE(rating_holes, $2)=$2""",
        course_id,
        front,
    )
    await conn.execute(
        """UPDATE courses.tees t SET yardage_holes=NULL, total_yardage=NULL
           WHERE course_id=$1 AND EXISTS (SELECT 1 FROM courses.tee_yardages y WHERE y.tee_id=t.id)""",
        course_id,
    )
    await conn.execute(
        """UPDATE users.user_tees SET rating_holes=$2
           WHERE course_id=$1 AND rating_holes IS NULL AND (course_rating IS NOT NULL OR slope_rating IS NOT NULL)""",
        course_id,
        front,
    )


async def fill_tee_gaps(
    conn,
    course_id: UUID,
    total_holes: Optional[int],
    color: str,
    slope_rating: Optional[float],
    course_rating: Optional[float],
    yardages: Dict[int, int],
    rating_holes: Optional[tuple],
) -> None:
    coverage = tuple(rating_holes) if rating_holes is not None else None
    layout = await _course_layout(conn, course_id, total_holes)
    partial = (
        (slope_rating is not None or course_rating is not None)
        and coverage is not None and layout is not None and coverage != layout
    )
    main_slope, main_rating = (None, None) if partial else (slope_rating, course_rating)
    main_coverage = coverage if not partial and (main_slope is not None or main_rating is not None) else None

    existing_tee = await conn.fetchrow(
        "SELECT id, slope_rating, course_rating FROM courses.tees "
        "WHERE course_id = $1 AND LOWER(color) = LOWER($2)",
        course_id,
        color,
    )
    if not existing_tee and yardages:
        existing_tee = await _tee_matching_yardages(conn, course_id, yardages)

    if existing_tee:
        tee_id = existing_tee["id"]
        await _fill_tee_rating(conn, existing_tee, main_slope, main_rating, main_coverage)
    else:
        tee_id = await _insert_tee(conn, course_id, color, main_slope, main_rating, main_coverage)

    if partial:
        await conn.execute(
            """INSERT INTO courses.tee_ratings (tee_id, hole_numbers, course_rating, slope_rating)
               VALUES ($1, $2, $3, $4)
               ON CONFLICT (tee_id, hole_numbers) DO NOTHING""",
            tee_id,
            list(coverage),
            course_rating,
            slope_rating,
        )

    if yardages:
        await conn.execute("UPDATE courses.tees SET total_yardage=NULL WHERE id=$1", tee_id)
        for hole_num, yds in yardages.items():
            await conn.execute(
                """INSERT INTO courses.tee_yardages (tee_id,hole_number,yardage)
                   VALUES ($1,$2,$3) ON CONFLICT (tee_id,hole_number) DO NOTHING""",
                tee_id,
                hole_num,
                yds,
            )


async def _course_layout(conn, course_id: UUID, total_holes: Optional[int]) -> Optional[tuple]:
    if total_holes == HOLES_PER_NINE:
        return FRONT_NINE
    if total_holes == HOLES_PER_ROUND:
        return FULL_ROUND
    numbers = await conn.fetch("SELECT hole_number FROM courses.holes WHERE course_id = $1", course_id)
    if len(numbers) == HOLES_PER_ROUND and {row["hole_number"] for row in numbers} == set(FULL_ROUND):
        return FULL_ROUND
    return None


async def _tee_matching_yardages(conn, course_id: UUID, yardages: Dict[int, int]):
    candidate_rows = await conn.fetch(
        "SELECT id, color, slope_rating, course_rating FROM courses.tees WHERE course_id = $1",
        course_id,
    )
    if not candidate_rows:
        return None
    y_rows = await conn.fetch(
        "SELECT tee_id, hole_number, yardage FROM courses.tee_yardages "
        "WHERE tee_id = ANY($1::uuid[])",
        [r["id"] for r in candidate_rows],
    )
    yards_by_tee: Dict[UUID, Dict[int, int]] = {}
    for row in y_rows:
        yards_by_tee.setdefault(row["tee_id"], {})[int(row["hole_number"])] = int(row["yardage"])
    return best_yardage_match(
        yardages,
        ((candidate, yards_by_tee.get(candidate["id"], {})) for candidate in candidate_rows),
    )


async def _fill_tee_rating(
    conn,
    existing_tee,
    slope_rating: Optional[float],
    course_rating: Optional[float],
    coverage: Optional[tuple],
) -> None:
    updates = {}
    if slope_rating is not None and existing_tee["slope_rating"] is None:
        updates["slope_rating"] = slope_rating
    if course_rating is not None and existing_tee["course_rating"] is None:
        updates["course_rating"] = course_rating
    if not updates:
        return
    unrated = existing_tee["slope_rating"] is None and existing_tee["course_rating"] is None
    if unrated and coverage is not None:
        updates["rating_holes"] = list(coverage)
    set_clause = ", ".join(f"{k} = ${i + 2}" for i, k in enumerate(updates))
    await conn.execute(
        f"UPDATE courses.tees SET {set_clause} WHERE id = $1",
        existing_tee["id"],
        *updates.values(),
    )


async def _insert_tee(
    conn,
    course_id: UUID,
    color: str,
    slope_rating: Optional[float],
    course_rating: Optional[float],
    coverage: Optional[tuple],
) -> UUID:
    return await conn.fetchval(
        """INSERT INTO courses.tees (course_id, color, slope_rating, course_rating, rating_holes)
           VALUES ($1, $2, $3, $4, $5)
           ON CONFLICT (course_id, LOWER(color)) DO UPDATE SET
               rating_holes=CASE
                   WHEN courses.tees.slope_rating IS NULL AND courses.tees.course_rating IS NULL
                   THEN EXCLUDED.rating_holes ELSE courses.tees.rating_holes END,
               slope_rating=COALESCE(courses.tees.slope_rating,EXCLUDED.slope_rating),
               course_rating=COALESCE(courses.tees.course_rating,EXCLUDED.course_rating)
           RETURNING id""",
        course_id,
        color,
        slope_rating,
        course_rating,
        list(coverage) if coverage is not None else None,
    )

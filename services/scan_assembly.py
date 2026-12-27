from dataclasses import dataclass, field
from enum import StrEnum, auto
from typing import Dict, List, Literal, Optional

from analytics.handicap import tee_rating
from models import Course
from models.hole import HOLES_PER_NINE
from models.hole_layout import BACK_NINE, FRONT_NINE, FULL_ROUND
from models.tee import MAX_HOLE_YARDAGE, match_tees
from services.mistral_scorecard_parser import ParsedScorecardRows, as_chosen_player, parse_mistral_scorecard_rows
from services.scorecard_sections import printed_hole_count, starts_at_hole_ten

ConfidenceLevel = Literal["high", "medium", "low", "very_low"]
ScanNoteField = Literal["strokes", "putts", "shots_to_green"]
MIN_SCORE_BREAKDOWN_EVIDENCE_HOLES = HOLES_PER_NINE
MIN_SIGN_EVIDENCE_HOLES = 3
MAX_STROKES = 15


class ScanNoteKind(StrEnum):
    STROKES_MISREAD = auto()
    STROKES_MISSING = auto()
    TO_PAR_WITHOUT_PAR = auto()
    SIGN_CORRECTED = auto()
    PUTTS_OUT_OF_RANGE = auto()
    PUTTS_EXCEED_STROKES = auto()
    SHOTS_OUT_OF_RANGE = auto()
    SHOTS_EXCEED_STROKES = auto()
    BREAKDOWN_CONFLICT = auto()
    WORKED_OUT = auto()

    @property
    def field(self) -> ScanNoteField:
        if self in (ScanNoteKind.PUTTS_OUT_OF_RANGE, ScanNoteKind.PUTTS_EXCEED_STROKES):
            return "putts"
        if self in (ScanNoteKind.SHOTS_OUT_OF_RANGE, ScanNoteKind.SHOTS_EXCEED_STROKES):
            return "shots_to_green"
        return "strokes"


@dataclass(frozen=True)
class ScanNote:
    kind: ScanNoteKind
    hole: int | None = None


@dataclass(frozen=True)
class ScanAssembly:
    round: Dict
    notes: List[ScanNote]
    warnings: List[str]
    calculated: Dict[int, List[str]] = field(default_factory=dict)


def confidence_level(score: float) -> ConfidenceLevel:
    if score >= 0.85:
        return "high"
    if score >= 0.65:
        return "medium"
    if score >= 0.4:
        return "low"
    return "very_low"


_NOTES_THAT_DOUBT_A_SCORE = (ScanNoteKind.BREAKDOWN_CONFLICT, ScanNoteKind.WORKED_OUT)
_FIELD_ORDER = ("strokes", "putts", "shots_to_green")


def scan_confidence(
    hole_scores: List[Dict],
    notes: List[ScanNote],
    *,
    round_notes: List[str] | None = None,
) -> Dict:
    doubtful_holes = {note.hole for note in notes if note.kind in _NOTES_THAT_DOUBT_A_SCORE}
    hole_conf = []
    present = 0
    for hs in hole_scores:
        hole_num = hs.get("hole_number")
        strokes = hs.get("strokes")
        putts = hs.get("putts")
        gir = hs.get("green_in_regulation")
        strokes_conf = 0.2 if strokes is None else (0.7 if hole_num in doubtful_holes else 0.9)
        putts_conf = 0.7 if "putts" in hs.get("calculated", ()) else (0.85 if putts is not None else 0.25)
        gir_conf = 0.8 if gir is not None else 0.3
        overall = min(strokes_conf, putts_conf)
        if strokes is not None:
            present += 1
        hole_conf.append(
            {
                "hole_number": hole_num,
                "fields": {
                    "strokes": {
                        "final_confidence": strokes_conf,
                        "level": confidence_level(strokes_conf),
                        "validation_flags": [],
                    },
                    "putts": {
                        "final_confidence": putts_conf,
                        "level": confidence_level(putts_conf),
                        "validation_flags": [],
                    },
                    "green_in_regulation": {
                        "final_confidence": gir_conf,
                        "level": confidence_level(gir_conf),
                        "validation_flags": [],
                    },
                },
                "overall": overall,
                "level": confidence_level(overall),
            }
        )

    overall = present / len(hole_scores) if hole_scores else 0.0
    overall = max(0.0, overall - min(0.5, (len(notes) + len(round_notes or [])) * 0.02))
    return {
        "overall": overall,
        "level": confidence_level(overall),
        "hole_scores": hole_conf,
    }


def score_breakdown_rows_are_trusted(hole_scores: List[Dict], calculated: Dict[int, List[str]]) -> bool:
    complete = [
        score
        for score in hole_scores
        if score["hole_number"] not in calculated
        and score["strokes"] is not None
        and score["putts"] is not None
        and score["shots_to_green"] is not None
    ]
    return (
        len(complete) >= MIN_SCORE_BREAKDOWN_EVIDENCE_HOLES
        and all(
            score["strokes"] == score["shots_to_green"] + score["putts"]
            for score in complete
        )
    )


def _mark_worked_out(calculated: Dict[int, List[str]], hole: int, field: ScanNoteField) -> None:
    fields = {*calculated.get(hole, []), field}
    calculated[hole] = [name for name in _FIELD_ORDER if name in fields]


def _fill_scores_from_shots_and_putts(
    hole_scores: List[Dict], notes: List[ScanNote], calculated: Dict[int, List[str]], unplaced: List[int]
) -> None:
    unread = {note.hole for note in notes if note.kind is ScanNoteKind.STROKES_MISSING} - set(unplaced)
    for nine in (FRONT_NINE, BACK_NINE):
        on_nine = [score for score in hole_scores if score["hole_number"] in nine]
        if not any(score["strokes"] is not None and score["hole_number"] not in calculated for score in on_nine):
            continue
        for score in on_nine:
            hole, putts, shots = score["hole_number"], score["putts"], score["shots_to_green"]
            if hole in unread and putts is not None and shots is not None and putts + shots <= MAX_STROKES:
                score["strokes"] = putts + shots
                _mark_worked_out(calculated, hole, "strokes")
                notes.remove(ScanNote(ScanNoteKind.STROKES_MISSING, hole))


def _nine_mostly_adds_up(scores_and_sums: List[tuple[Optional[int], Optional[int]]], *, guessed_rows: bool) -> bool:
    checks = [
        score == worked_out or (score, worked_out) == (1, -1)
        for score, worked_out in scores_and_sums if score is not None and worked_out is not None
    ]
    needed = len(checks) if guessed_rows else len(checks) // 2 + 1
    return len(checks) >= MIN_SIGN_EVIDENCE_HOLES and sum(checks) >= needed


_HOLE_ROWS = (
    "par_row", "handicap_row", "score_row", "putts_row", "gir_row",
    "shots_to_green_row", "raw_putts_row", "raw_shots_to_green_row", "calculated_row",
)


def _on_printed_back_nine(values: list) -> list:
    return [None] * HOLES_PER_NINE + list(values[:HOLES_PER_NINE]) if values else values


def _aligned_to_printed_holes(parsed: ParsedScorecardRows) -> ParsedScorecardRows:
    if parsed.extraction_mode != "positional" or tuple(parsed.hole_numbers) != BACK_NINE:
        return parsed
    return parsed.model_copy(update={
        **{name: _on_printed_back_nine(getattr(parsed, name)) for name in _HOLE_ROWS},
        "tee_rows": [
            tee.model_copy(update={"yardages": _on_printed_back_nine(tee.yardages)}) for tee in parsed.tee_rows
        ],
    })


def _played_nine(parsed: ParsedScorecardRows) -> Optional[tuple[int, ...]]:
    scores = parsed.score_row

    def scored(nine: tuple[int, ...]) -> int:
        return sum(1 for n in nine if n <= len(scores) and scores[n - 1] is not None)

    front, back = scored(FRONT_NINE), scored(BACK_NINE)
    if front == back:
        return None
    return BACK_NINE if back > front else FRONT_NINE


def assemble_scan(
    parsed: ParsedScorecardRows,
    *,
    course: Course | None,
    to_par_scoring: Optional[bool],
) -> ScanAssembly:
    def _safe_list_attr(name: str):
        value = getattr(parsed, name, [])
        return value if isinstance(value, list) else []

    notes: List[ScanNote] = []

    known_course = course is not None
    at_an_eighteen = course is None or course.total_holes != HOLES_PER_NINE
    if parsed.nine_holes_played or (at_an_eighteen and starts_at_hole_ten(parsed.markdown)):
        parsed = _aligned_to_printed_holes(parsed)
    played_nine = _played_nine(parsed) if parsed.nine_holes_played else None
    if played_nine is not None:
        hole_numbers = played_nine
    else:
        hole_numbers = (course.get_expected_holes() or FULL_ROUND) if course is not None else FULL_ROUND
    hole_count = max(hole_numbers)

    course_name = None
    course_location = None
    course_par = None
    course_holes: List[Dict] = []
    course_tees: List[Dict] = []
    hole_par_lookup: Dict[int, Optional[int]] = {}

    if known_course:
        course_name = course.name
        course_location = course.location
        layout = course.get_expected_holes()
        if len(hole_numbers) == HOLES_PER_NINE and layout == FULL_ROUND:
            course_par = course.front_nine_par if hole_numbers == FRONT_NINE else course.back_nine_par
        else:
            course_par = course.get_par()
        columns_were_read = parsed.extraction_mode != "positional"
        fillable = [n for n in hole_numbers if columns_were_read and course.user_id and n in (layout or FULL_ROUND)]
        parsed_pars = parsed.par_row
        parsed_handicaps = dict(enumerate(parsed.handicap_row, start=1))
        used_handicaps = {hole.handicap for hole in course.holes}
        for i in hole_numbers:
            hole_obj = course.get_hole(i)
            p = hole_obj.par if hole_obj is not None else None
            if p is None and i <= len(parsed_pars):
                parsed_par = parsed_pars[i - 1]
                p = parsed_par if parsed_par is not None and 3 <= parsed_par <= 6 else None
            hcp = hole_obj.handicap if hole_obj is not None else None
            read_handicap = parsed_handicaps.get(i) if hcp is None and i in fillable else None
            if (
                read_handicap in FULL_ROUND
                and read_handicap not in used_handicaps
                and parsed.handicap_row.count(read_handicap) == 1
            ):
                hcp = read_handicap
            hole_par_lookup[i] = p
            course_holes.append({"number": i, "par": p})
            if hcp is not None:
                course_holes[-1]["handicap"] = hcp
        if course_par is None and None not in hole_par_lookup.values():
            course_par = sum(hole_par_lookup.values())
        card_tees = {
            row.label: {n: yards for n, yards in enumerate(row.yardages, start=1) if yards and yards <= MAX_HOLE_YARDAGE}
            for row in parsed.tee_rows
        }
        known_names = match_tees(card_tees, {tee.color: tee.hole_yardages for tee in course.tees if tee.color})
        read_yardages = {known: card_tees[name] for name, known in known_names.items()}
        for tee in (course.tees or []):
            read = read_yardages.get(tee.color, {})
            yardages = {n: read[n] for n in fillable if n in read} | dict(tee.hole_yardages)
            rating = tee_rating(tee, layout, hole_numbers)
            course_rating, slope_rating = rating if rating is not None else (None, None)
            course_tees.append(
                {
                    "color": tee.color,
                    "slope_rating": slope_rating,
                    "course_rating": course_rating,
                    "hole_yardages": {
                        str(n): yardages[n]
                        for n in hole_numbers
                        if yardages.get(n) is not None
                    },
                }
            )
        for name, read in card_tees.items():
            new_yardages = {str(n): read[n] for n in fillable if n in read}
            if new_yardages and name not in known_names and not course.has_required_course_data():
                course_tees.append(
                    {"color": name, "slope_rating": None, "course_rating": None, "hole_yardages": new_yardages}
                )
    else:
        parsed_pars = list(_safe_list_attr("par_row")[:hole_count])
        while len(parsed_pars) < hole_count:
            parsed_pars.append(None)
        for i in hole_numbers:
            handicap_row = _safe_list_attr("handicap_row")
            handicap = handicap_row[i - 1] if i - 1 < len(handicap_row) else None
            par_i = parsed_pars[i - 1]
            if par_i is not None and not (3 <= par_i <= 6):
                par_i = None
            course_holes.append({"number": i, "par": par_i, "handicap": handicap})
            hole_par_lookup[i] = par_i
        par_vals = [p for p in hole_par_lookup.values() if p is not None]
        if len(par_vals) == len(hole_numbers):
            course_par = sum(par_vals)
        for tr in _safe_list_attr("tee_rows"):
            yardage_map = {
                str(n): tr.yardages[n - 1]
                for n in hole_numbers
                if n <= len(tr.yardages) and tr.yardages[n - 1] is not None
            }
            course_tees.append(
                {
                    "color": tr.label,
                    "slope_rating": None,
                    "course_rating": None,
                    "hole_yardages": yardage_map,
                }
            )

    score_vals = list(_safe_list_attr("score_row")[:hole_count])
    while len(score_vals) < hole_count:
        score_vals.append(None)
    putt_vals = list(_safe_list_attr("putts_row")[:hole_count])
    while len(putt_vals) < hole_count:
        putt_vals.append(None)
    raw_putt_vals = list(_safe_list_attr("raw_putts_row")[:hole_count])
    while len(raw_putt_vals) < hole_count:
        raw_putt_vals.append(None)
    gir_vals = list(_safe_list_attr("gir_row")[:hole_count])
    while len(gir_vals) < hole_count:
        gir_vals.append(None)
    shots_vals = list(_safe_list_attr("shots_to_green_row")[:hole_count])
    while len(shots_vals) < hole_count:
        shots_vals.append(None)
    raw_shots_vals = list(_safe_list_attr("raw_shots_to_green_row")[:hole_count])
    while len(raw_shots_vals) < hole_count:
        raw_shots_vals.append(None)

    effective_to_par = to_par_scoring if to_par_scoring is not None else (parsed.score_to_par_hint is True)
    printed_pars = dict(enumerate(_safe_list_attr("par_row"), start=1))
    calculated = {hole: list(fields) for hole, fields in enumerate(parsed.calculated_row, start=1) if fields}

    def _worked_out_to_par(hole: int) -> Optional[int]:
        shots, putts = (
            raw[hole - 1] if raw[hole - 1] is not None else shown[hole - 1]
            for raw, shown in ((raw_shots_vals, shots_vals), (raw_putt_vals, putt_vals))
        )
        par = printed_pars.get(hole) or hole_par_lookup.get(hole)
        if shots is None or putts is None or par is None or not (1 <= shots <= 10 and 0 <= putts <= 6):
            return None
        return shots + putts - par

    signs_are_checked = {
        hole
        for nine in (FRONT_NINE, BACK_NINE)
        for hole in nine
        if effective_to_par and _nine_mostly_adds_up(
            [(score_vals[n - 1], _worked_out_to_par(n)) for n in nine if n in hole_numbers],
            guessed_rows=not any(shots_vals),
        )
    }

    hole_scores: List[Dict] = []
    invalid_auxiliary_fields: Dict[int, Dict[str, ScanNote]] = {}
    for i in hole_numbers:
        raw_score = score_vals[i - 1]
        if raw_score == 1 and i in signs_are_checked and _worked_out_to_par(i) == -1:
            raw_score = -1
            notes.append(ScanNote(ScanNoteKind.SIGN_CORRECTED, i))

        strokes: Optional[int]
        if raw_score is None:
            strokes = None
            notes.append(ScanNote(ScanNoteKind.STROKES_MISSING, i))
        elif effective_to_par is True:
            par_i = hole_par_lookup.get(i)
            if par_i is None:
                strokes = None
                notes.append(
                    ScanNote(ScanNoteKind.TO_PAR_WITHOUT_PAR, i)
                )
            else:
                converted = par_i + raw_score
                strokes = converted if 1 <= converted <= MAX_STROKES else None
                if strokes is None:
                    notes.append(ScanNote(ScanNoteKind.STROKES_MISREAD, i))
        else:
            strokes = raw_score if 1 <= raw_score <= MAX_STROKES else None
            if strokes is None:
                notes.append(ScanNote(ScanNoteKind.STROKES_MISREAD, i))

        invalid_fields: Dict[str, ScanNote] = {}

        putts = putt_vals[i - 1]
        if putts is not None and not (0 <= putts <= 10):
            putts = None
            invalid_fields["putts"] = ScanNote(ScanNoteKind.PUTTS_OUT_OF_RANGE, i)
        if putts is not None and strokes is not None and putts > strokes:
            putts = None
            invalid_fields["putts"] = ScanNote(ScanNoteKind.PUTTS_EXCEED_STROKES, i)

        shots_val = shots_vals[i - 1]
        if shots_val is not None and not (1 <= shots_val <= 10):
            shots_val = None
            invalid_fields["shots_to_green"] = ScanNote(ScanNoteKind.SHOTS_OUT_OF_RANGE, i)
        if shots_val is not None and strokes is not None and shots_val > strokes:
            shots_val = None
            invalid_fields["shots_to_green"] = ScanNote(ScanNoteKind.SHOTS_EXCEED_STROKES, i)

        if invalid_fields:
            invalid_auxiliary_fields[i] = invalid_fields

        hole_scores.append(
            {
                "hole_number": i,
                "strokes": strokes,
                "putts": putts,
                "shots_to_green": shots_val,
                "fairway_hit": None,
                "green_in_regulation": gir_vals[i - 1],
            }
        )

    _fill_scores_from_shots_and_putts(hole_scores, notes, calculated, parsed.unplaced_holes)
    rows_are_trusted = score_breakdown_rows_are_trusted(hole_scores, calculated)
    for score in hole_scores:
        hole_number = score["hole_number"]
        strokes = score["strokes"]
        putts = score["putts"]
        shots_val = score["shots_to_green"]

        if rows_are_trusted and strokes is not None and "strokes" not in calculated.get(hole_number, []):
            if putts is None and shots_val is not None:
                recovered_putts = strokes - shots_val
                if 0 <= recovered_putts <= 10:
                    score["putts"] = recovered_putts
                    putts = recovered_putts
                    _mark_worked_out(calculated, hole_number, "putts")
                    invalid_auxiliary_fields.get(hole_number, {}).pop("putts", None)
            elif shots_val is None and putts is not None:
                recovered_shots = strokes - putts
                if 1 <= recovered_shots <= 10:
                    score["shots_to_green"] = recovered_shots
                    shots_val = recovered_shots
                    _mark_worked_out(calculated, hole_number, "shots_to_green")
                    invalid_auxiliary_fields.get(hole_number, {}).pop("shots_to_green", None)

        if hole_number in calculated:
            notes.append(ScanNote(ScanNoteKind.WORKED_OUT, hole_number))
        elif (
            strokes is not None
            and putts is not None
            and shots_val is not None
            and strokes != shots_val + putts
        ):
            notes.append(ScanNote(ScanNoteKind.BREAKDOWN_CONFLICT, hole_number))

        unresolved_fields = invalid_auxiliary_fields.get(hole_number, {})
        notes.extend(unresolved_fields.values())

        score["calculated"] = calculated.get(hole_number, [])
        if shots_val is None and strokes is not None and putts is not None:
            shots_val = strokes - putts
        if score["green_in_regulation"] is None and shots_val is not None:
            par_i = hole_par_lookup.get(hole_number)
            if par_i is not None:
                score["green_in_regulation"] = shots_val <= max(1, par_i - 2)

    round_payload = {
        "course": {
            "name": course_name,
            "location": course_location,
            "par": course_par,
            "total_holes": course.total_holes if known_course else printed_hole_count(parsed.markdown),
            "holes": course_holes,
            "tees": course_tees,
        },
        "tee_box": None,
        "date": None,
        "hole_scores": hole_scores,
        "notes": None,
    }
    return ScanAssembly(
        round=round_payload, notes=notes, warnings=list(parsed.warnings), calculated=calculated,
    )


@dataclass(frozen=True)
class PlayerPreview:
    player: int
    strokes: Dict[int, Optional[int]]


def player_previews(
    markdown: str, user_context: Optional[str], course: Course | None, players: int
) -> List[PlayerPreview]:
    previews = []
    for player in range(1, players + 1):
        parsed = parse_mistral_scorecard_rows(markdown, user_context=as_chosen_player(user_context, player))
        hole_scores = assemble_scan(parsed, course=course, to_par_scoring=None).round.get("hole_scores", [])
        previews.append(PlayerPreview(player, {hole["hole_number"]: hole.get("strokes") for hole in hole_scores}))
    return previews

from __future__ import annotations

import logging
import re
from functools import partial
from typing import Callable, Dict, List, Optional, Tuple

from pydantic import Field

from models.base import BaseGolfModel
from models.hole import HOLES_PER_NINE, HOLES_PER_ROUND
from models.hole_layout import BACK_NINE, FRONT_NINE, FULL_ROUND
from services.scorecard_player_rows import (
    STAT_ROW_LIMITS,
    SplitNines,
    card_players,
    golfer_in_label,
    labels_another_golfer,
    line_up_nines,
    name_matches_tokens,
    row_matches_name,
    unlabeled_player_anchor,
)
from services.scorecard_row_positions import MIN_HOLES_ADDING_UP, Values, breakdown_checks, place_rows
from services.scorecard_sections import (
    find_hole_column_map,
    header_cells,
    split_sections,
)
from services.scorecard_table import (
    CIRCLED_TO_DIGIT,
    HANDICAP_RE,
    INT_RE,
    TO_PAR_TOKEN_RE,
    extract_values_by_col_map,
    first_data_column,
    identify_row_label,
    par_row_evidence,
    parse_int_cell,
    split_pipe_row,
)
from services.scorecard_unread_holes import (
    another_golfer_on_score_row,
    find_unread_holes,
    golfer_rows,
    holes_that_may_have_slid,
    name_on_card,
    named_rows_with_values,
    read_rows,
    row_is_surely_the_golfers,
    score_row_names_another_golfer,
)

logger = logging.getLogger(__name__)


class ParsedTeeRow(BaseGolfModel):
    label: str
    yardages: List[Optional[int]] = Field(default_factory=list)


class ParsedScorecardRows(BaseGolfModel):
    hole_numbers: List[int] = Field(default_factory=list)
    tee_rows: List[ParsedTeeRow] = Field(default_factory=list)
    par_row: List[Optional[int]] = Field(default_factory=list)
    handicap_row: List[Optional[int]] = Field(default_factory=list)
    player_name: Optional[str] = None
    score_to_par_hint: Optional[bool] = None
    shots_to_green_row: List[Optional[int]] = Field(default_factory=list)
    score_row: List[Optional[int]] = Field(default_factory=list)
    putts_row: List[Optional[int]] = Field(default_factory=list)
    gir_row: List[Optional[bool]] = Field(default_factory=list)
    raw_shots_to_green_row: List[Optional[int]] = Field(default_factory=list)
    raw_putts_row: List[Optional[int]] = Field(default_factory=list)
    calculated_row: List[Optional[List[str]]] = Field(default_factory=list)
    unplaced_holes: List[int] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    diagnostics: List[str] = Field(default_factory=list)
    player_row_found: bool = False
    nine_holes_played: bool = False
    recorded_fields: List[str] = Field(default_factory=list)
    chosen_by_number: bool = False
    player_choices: int = 0
    several_players: bool = False
    unread_holes: List[int] = Field(default_factory=list)
    name_not_found: bool = False
    score_row_names_another: bool = False
    uneven_nines: bool = False
    nines_unmatched: bool = False
    golfers_differ: bool = False
    rows_on_card: List[List[Optional[int]]] = Field(default_factory=list)
    markdown: str = ""
    extraction_mode: str = "positional"


_NAME_RE = re.compile(r"\bmy name is\s+([a-z0-9][a-z0-9 '.\-]{0,40})\b", re.IGNORECASE)
_ROW_NAME_RE = re.compile(r"\b(?:scan|read|use)\s+([a-z0-9][a-z0-9 '\-]{1,40})\s+row\b", re.IGNORECASE)
_NAME_ON_ROW_RE = re.compile(r"name on (shots?(?: to green)?|putts?|score)\s+row", re.IGNORECASE)
_SIMPLE_ROW_ORDER_RE = re.compile(r"row order:\s*([a-z ,]+?)(?:\.|$)", re.IGNORECASE)
_NINE_HOLES_PLAYED_RE = re.compile(
    r"\b(?:(?:9|nine)[ -]holes? played|played (?:9|nine) holes?|(?:9|nine)[ -]hole round)\b", re.IGNORECASE
)
_CHOSEN_PLAYER_RE = re.compile(r"\bi am player (\d{1,2})\b", re.IGNORECASE)


def _golfers_on_card(text: str, halves: List[Tuple[List[str], Dict[int, int]]], row_hints: dict) -> bool:
    if halves:
        return card_players(halves, row_hints, []) != []
    lines = _normalize_lines(text)
    return _extract_score_row(lines, None, _extract_tee_rows(lines), _extract_handicap_row(lines)[0])[0] is not None


def _name_on_table(lines: List[str], col_map: Dict[int, int], name: str) -> bool:
    return any(row_matches_name(split_pipe_row(line), col_map, name) for line in lines)


def says_nine_holes_played(user_context: Optional[str]) -> bool:
    return _NINE_HOLES_PLAYED_RE.search(user_context or "") is not None


def as_chosen_player(user_context: Optional[str], player: int) -> str:
    return f"{user_context or ''}. I am player {player}"


def parse_mistral_scorecard_rows(
    markdown_text: str,
    *,
    user_context: Optional[str] = None,
) -> ParsedScorecardRows:
    parsed = _parse_rows(markdown_text, user_context=user_context)
    row_hints = _extract_row_hints(user_context)
    parsed.nine_holes_played = row_hints["nine_holes_played"]
    parsed.recorded_fields = _recorded_fields(row_hints)
    parsed.chosen_by_number = bool(row_hints["player"])
    return parsed


def _recorded_fields(row_hints: dict) -> List[str]:
    rows = row_hints["row_order"] or []
    shots = ["shots_to_green"] if "shots" in rows else []
    putts = ["putts"] if "putts" in rows and not row_hints["suppress_putts"] else []
    return shots + putts


def _parse_rows(markdown_text: str, *, user_context: Optional[str]) -> ParsedScorecardRows:
    text = (markdown_text or "").strip()

    raw_lines = text.splitlines()
    row_hints_2d = _extract_row_hints(user_context)
    chosen_player: Optional[int] = row_hints_2d["player"]
    player_name_2d = None if chosen_player else _extract_player_name_hint(user_context)

    logger.debug(
        "Parser hints: has_user_context=%s has_player_name_hint=%s name_on_row=%r row_order=%r",
        bool((user_context or "").strip()),
        bool(player_name_2d),
        row_hints_2d.get("name_on_row"),
        row_hints_2d.get("row_order"),
    )

    diag: List[str] = []
    player_choices = 0
    several_players = False
    sections = split_sections(raw_lines)
    nine_holes_played = bool(row_hints_2d.get("nine_holes_played"))
    single_map = None if sections else find_hole_column_map(raw_lines, nine_holes_played=nine_holes_played)
    halves = list(sections or ([(raw_lines, single_map)] if single_map else []))
    minimums = [4, max(4, len(sections[1][1]) - 2)] if sections else [9]
    nines = line_up_nines(*halves, row_hints_2d, diag) if sections else None

    def _no_player_read() -> ParsedScorecardRows:
        return _finish(ParsedScorecardRows(
            player_choices=player_choices,
            several_players=several_players,
            warnings=["Could not read the chosen player's row" if chosen_player else "Choose which player you are"],
        ))

    def _count_players() -> None:
        nonlocal player_choices, several_players
        players = card_players(halves, row_hints_2d, diag)
        several_players = players is None or len(players) > 1
        player_choices = len(players) if players and len(players) > 1 else 0

    def _read_chosen() -> Optional[ParsedScorecardRows]:
        players = card_players(halves, row_hints_2d, diag)
        if players is None or not 1 <= (chosen_player or 0) <= len(players):
            diag.append(f"chosen player {chosen_player} refused: the card numbers {len(players or [])} player(s)")
            return None
        reads: List[ParsedScorecardRows] = []
        for (lines, col_map), anchor, min_scores in zip(halves, players[(chosen_player or 0) - 1], minimums):
            if anchor is None:
                continue
            read, _ = _extract_2d_from_raw_lines(
                lines, col_map, None, row_hints_2d, min_scores=min_scores,
                forced_anchor_line_idx=anchor, diagnostics=diag,
            )
            if read is None:
                return None
            reads.append(read)
        return _merge_parsed_halves(*reads) if len(reads) == 2 else reads[0]

    def _finish(result: ParsedScorecardRows) -> ParsedScorecardRows:
        result.markdown = text
        result.golfers_differ = nines is not None and not nines.uneven and not (nines.in_order and nines.names_agree)
        result.diagnostics = diag + [d for d in result.diagnostics if d not in diag]
        _apply_field_suppression(result, row_hints_2d)
        return _with_what_went_wrong(result)

    def _with_what_went_wrong(result: ParsedScorecardRows) -> ParsedScorecardRows:
        if result.uneven_nines or player_choices or any(value is not None for value in result.score_row):
            return result
        if player_name_2d and not name_on_card(halves or [(raw_lines, {})], player_name_2d):
            result.name_not_found = _golfers_on_card(text, halves, row_hints_2d)
        elif result.unplaced_holes:
            result.score_row = []
            result.warnings.append("Named player row is incomplete" if player_name_2d else "Player row is incomplete")
        else:
            result.unread_holes = find_unread_holes(halves, player_name_2d, chosen_player, row_hints_2d)
            result.score_row_names_another = another_golfer_on_score_row(
                halves, player_name_2d, chosen_player, row_hints_2d
            )
        return result

    def _extract_half(
        lines: List[str], col_map: Dict[int, int], *, min_scores: int, nines: Optional[SplitNines] = None
    ) -> Tuple[Optional[ParsedScorecardRows], int]:
        result, anchor_idx = _extract_2d_from_raw_lines(
            lines, col_map, player_name_2d, row_hints_2d, min_scores=min_scores,
            require_name_match=bool(player_name_2d), blanks_allowed=bool(player_name_2d or nines),
            one_half=nines is not None, diagnostics=diag,
        )
        if result is not None or not player_name_2d or _name_on_table(lines, col_map, player_name_2d):
            return result, anchor_idx
        fallback = unlabeled_player_anchor(lines, col_map, row_hints_2d, diag)
        if fallback is None:
            return None, -1
        if nines and not nines.only_golfer_without_a_name(fallback, player_name_2d, on_front=min(col_map) == 1):
            diag.append("missing-name fallback refused: the other nine's names don't agree")
            return None, -1
        result, anchor_idx = _extract_2d_from_raw_lines(
            lines, col_map, player_name_2d, row_hints_2d, min_scores=min_scores, forced_anchor_line_idx=fallback,
            blanks_allowed=True, one_half=nines is not None, diagnostics=diag,
        )
        if result is None or _rows_disagree(result, col_map):
            diag.append("missing-name fallback refused: the row can't be used, or its rows do not add up")
            return None, -1
        result.player_row_found = False
        return result, anchor_idx

    def _read_nines(nines: SplitNines) -> Optional[ParsedScorecardRows]:
        (front_lines, front_map), (back_lines, back_map) = halves
        front, front_anchor = _extract_half(front_lines, front_map, min_scores=4, nines=nines)
        if front is None or (nine_holes_played and not front.score_row):
            return _extract_half(back_lines, back_map, min_scores=4, nines=nines)[0] if nine_holes_played else None
        found_by_elimination = bool(player_name_2d) and not front.player_row_found
        back: Optional[ParsedScorecardRows] = None
        partner = nines.across(front_anchor, player_name_2d)
        if partner is not None and not (found_by_elimination and _has_blanks(front, front_map, row_hints_2d)):
            back, _ = _extract_2d_from_raw_lines(
                back_lines, back_map, player_name_2d, row_hints_2d, min_scores=4, forced_anchor_line_idx=partner,
                blanks_allowed=True, one_half=True, diagnostics=diag,
            )
            if back is not None and (
                (found_by_elimination and _has_blanks(back, back_map, row_hints_2d))
                or (partner not in named_rows_with_values(back_lines, back_map, player_name_2d or "") and _rows_disagree(back, back_map))
            ):
                back = None
        elif nine_holes_played and player_name_2d and _name_on_table(back_lines, back_map, player_name_2d):
            back, _ = _extract_half(back_lines, back_map, min_scores=4, nines=nines)
        printed, _ = _printed_rows(back_lines, back_map, player_name_2d, row_hints_2d, diag) if back is None else (back, None)
        merged = _merge_parsed_halves(front, printed)
        merged.player_row_found = front.player_row_found
        merged.nines_unmatched = back is None and not nine_holes_played
        if back is None:
            diag.append("the back nine is left blank: no row there is surely the golfer's")
        to_par = merged.score_to_par_hint is True
        merged.rows_on_card = [
            _col_map_to_18_list(row) for nine in (nines.front, nines.back) for row in nine.scores(to_par=to_par)
        ]
        return merged

    if nines and nines.uneven and not nine_holes_played:
        return _finish(ParsedScorecardRows(
            player_name=player_name_2d, uneven_nines=True, warnings=["The nines have a different number of score rows"],
        ))
    if chosen_player:
        chosen = _read_chosen()
        return _finish(chosen) if chosen is not None else _no_player_read()
    if not player_name_2d:
        _count_players()
        if several_players:
            diag.append(f"no name and several players ({player_choices or 'not numbered'}): the golfer chooses")
            return _no_player_read()

    if nines:
        read = _read_nines(nines)
        if read is not None:
            return _finish(read)
        name_found = player_name_2d is not None and name_on_card(halves, player_name_2d)
        if player_name_2d and not name_found:
            _count_players()
        named_on_front = player_name_2d is None or _name_on_table(*halves[0], player_name_2d)
        return _finish(ParsedScorecardRows(
            nines_unmatched=not nine_holes_played and not (nines.in_order and named_on_front),
            player_name=player_name_2d,
            player_row_found=name_found,
            player_choices=player_choices,
            several_players=several_players,
            warnings=["Player score row is incomplete across split tables"],
        ))

    col_map = single_map or find_hole_column_map(raw_lines, nine_holes_played=nine_holes_played)
    if col_map is not None:
        result_2d, _ = _extract_half(raw_lines, col_map, min_scores=9)
        if result_2d is not None:
            return _finish(result_2d)
        if player_name_2d:
            named_row_present = _name_on_table(raw_lines, col_map, player_name_2d)
            if not named_row_present:
                _count_players()
            return _finish(ParsedScorecardRows(
                player_name=player_name_2d,
                player_row_found=named_row_present,
                player_choices=player_choices,
                several_players=several_players,
                warnings=[
                    "Named player row is incomplete"
                    if named_row_present
                    else "Could not detect player score row"
                ],
            ))

    lines = _normalize_lines(text)
    parsed = ParsedScorecardRows(markdown=text)
    if not lines:
        parsed.warnings.append("No OCR text lines found")
        return parsed

    row_hints = row_hints_2d
    parsed.player_name = player_name_2d
    parsed.score_to_par_hint = row_hints["score_to_par"]
    parsed.hole_numbers = _extract_hole_numbers(lines)
    if len(parsed.hole_numbers) < HOLES_PER_NINE:
        parsed.warnings.append("Could not confidently detect hole header row")
    par_vals = _extract_par_row(lines)
    if par_vals:
        parsed.par_row = _coerce_18_ints(par_vals, max_abs=10)

    handicap_idx, handicap_vals = _extract_handicap_row(lines)
    if handicap_vals:
        parsed.handicap_row = _coerce_18_ints(handicap_vals)

    tee_rows = _extract_tee_rows(lines)
    parsed.tee_rows = [ParsedTeeRow(label=label, yardages=_coerce_18_ints(vals)) for label, vals in tee_rows]

    anchor_idx, anchor_vals = _extract_score_row(
        lines,
        parsed.player_name,
        tee_rows,
        handicap_idx,
        require_name_match=bool(parsed.player_name),
    )
    parsed.diagnostics = diag
    if anchor_idx is None:
        parsed.warnings.append("Could not detect player score row")
        diag.append("positional pass: no score row found")
        _apply_field_suppression(parsed, row_hints)
        return _with_what_went_wrong(parsed)
    parsed.player_row_found = bool(parsed.player_name)
    diag.append(f"positional pass: score row at text line {anchor_idx}")

    name_on_row = _parse_name_on_row(user_context or "")
    simple_row_order = _parse_simple_row_order(user_context or "")
    if name_on_row and simple_row_order:
        _apply_name_based_mapping(parsed, lines, anchor_idx, name_on_row, simple_row_order, row_hints)
        _apply_field_suppression(parsed, row_hints)
        return parsed

    lines = _lines_of_golfer(lines, anchor_idx, parsed.player_name)
    if row_hints["row_order_explicit"]:
        parsed.shots_to_green_row = _coerce_18_ints(anchor_vals, max_abs=10)
        putts_vals = _extract_next_small_int_row(lines, anchor_idx + 1, max_abs=6)
        if row_hints["score_to_par"]:
            score_vals = _extract_next_to_par_row(lines, anchor_idx + 2)
        else:
            score_vals = _extract_next_small_int_row(lines, anchor_idx + 2, max_abs=15)
        if putts_vals:
            parsed.putts_row = _coerce_18_ints(putts_vals, max_abs=6)
        if score_vals:
            parsed.score_row = _coerce_18_ints(score_vals, max_abs=15)
        else:
            parsed.warnings.append("Could not detect final score row at expected third row")
        _apply_field_suppression(parsed, row_hints)
        return parsed

    if row_hints["single_score_row"]:
        parsed.score_row = _coerce_18_ints(anchor_vals, max_abs=15)
        _apply_field_suppression(parsed, row_hints)
        return parsed

    if any(v <= 0 for v in anchor_vals):
        _, to_par_vals = _row_near(lines, anchor_idx, _line_to_par_values)
        parsed.score_row = _coerce_18_ints(to_par_vals or anchor_vals, max_abs=9)
        parsed.score_to_par_hint = True
    else:
        parsed.score_row = _coerce_18_ints(anchor_vals, max_abs=15)
    putts_vals = _extract_next_small_int_row(lines, anchor_idx + 1, max_abs=6)
    if putts_vals:
        parsed.putts_row = _coerce_18_ints(putts_vals, max_abs=6)
    aux_shots_vals = _extract_next_small_int_row(lines, anchor_idx + 2, max_abs=6)
    if aux_shots_vals:
        aux_row = _coerce_18_ints(aux_shots_vals, max_abs=10)
        if _looks_like_shots_row(aux_row):
            parsed.raw_shots_to_green_row = aux_row
    if not row_hints["suppress_gir"]:
        gir_vals = _extract_next_gir_like_row(lines, anchor_idx + 2)
        if gir_vals:
            parsed.gir_row = _coerce_18_bools(gir_vals)

    if _looks_like_shots_row(parsed.score_row) and not parsed.gir_row:
        alt_putts = _extract_next_small_int_row(lines, anchor_idx + 1, max_abs=6)
        alt_score = _extract_next_small_int_row(lines, anchor_idx + 2, max_abs=6)
        if alt_putts and alt_score and _looks_like_to_par_row(_coerce_18_ints(alt_score, max_abs=6)):
            parsed.shots_to_green_row = parsed.score_row
            parsed.putts_row = _coerce_18_ints(alt_putts, max_abs=6)
            parsed.score_row = _coerce_18_ints(alt_score, max_abs=6)
            parsed.score_to_par_hint = True
            parsed.warnings.append("Row remap applied: interpreted third row as to-par scores")

    _apply_field_suppression(parsed, row_hints)
    return parsed


def _parse_name_on_row(ctx: str) -> Optional[str]:
    m = _NAME_ON_ROW_RE.search(ctx)
    if not m:
        return None
    raw = m.group(1).lower()
    if "shot" in raw or "green" in raw:
        return "shots"
    if "putt" in raw:
        return "putts"
    return "score"


def _parse_simple_row_order(ctx: str) -> List[str]:
    m = _SIMPLE_ROW_ORDER_RE.search(ctx)
    if not m:
        return []
    result = []
    for part in m.group(1).split(","):
        p = part.strip().lower()
        if "shot" in p or "green" in p:
            result.append("shots")
        elif "putt" in p:
            result.append("putts")
        elif "score" in p:
            result.append("score")
    return result


def _text_label(line: str) -> List[str]:
    return [re.split(r"\d", line, maxsplit=1)[0]]


def _lines_of_golfer(lines: List[str], anchor_idx: int, name: Optional[str]) -> List[str]:
    anchor = _text_label(lines[anchor_idx])
    kept, someone_elses = [], False
    for i, line in enumerate(lines):
        label = _text_label(line)
        named = i == anchor_idx or (name is not None and name_matches_tokens(label[0], name))
        printed = re.match(r"\W*(holes?|par|handicap|hdcp|hcp)\b", label[0].lower())
        if named or (not printed and golfer_in_label(label, {1: 1})):
            someone_elses = not named and labels_another_golfer(label, anchor, {1: 1}, name)
        kept.append("" if someone_elses or (printed and not named) else line)
    return kept


def _row_near(lines: List[str], line_idx: int, read: Callable[[str], List[int]], start: int = 0) -> Tuple[int, List[int]]:
    for delta in (0, 1, -1, 2, -2):
        at = line_idx + delta
        if start <= at < len(lines) and len(read(lines[at])) >= _named_row_minimum(HOLES_PER_NINE):
            return at, _one_value_per_hole(read(lines[at]))
    return line_idx, []


def _apply_name_based_mapping(
    parsed: "ParsedScorecardRows",
    lines: List[str],
    name_line_idx: int,
    name_on_row: str,
    row_order: List[str],
    row_hints: dict,
) -> None:
    if name_on_row not in row_order:
        parsed.warnings.append(f"Name row type '{name_on_row}' missing from row order {row_order}")
        return

    labels = [_text_label(line) for line in lines]
    own_rows = golfer_rows(labels, name_line_idx, {1: 1}, parsed.player_name, row_hints)
    if own_rows is None:
        parsed.score_row_names_another = score_row_names_another_golfer(
            labels, name_line_idx, {1: 1}, parsed.player_name, row_hints
        )
        parsed.warnings.append("The score row is missing or has another golfer's label")
        return

    own_lines = _lines_of_golfer(lines, name_line_idx, parsed.player_name)
    values: Dict[str, List[int]] = {}
    lines_read: Dict[str, int] = {}
    for kind in own_rows:
        to_par = kind == "score" and row_hints["score_to_par"]
        read = _line_to_par_values if to_par else partial(_line_ints, max_abs=STAT_ROW_LIMITS.get(kind, 15))
        offset = row_order.index(kind) - row_order.index(name_on_row) if kind in row_order else 0
        lines_read[kind], values[kind] = _row_near(own_lines, name_line_idx + offset, read)
    if not all(values.values()):
        parsed.warnings.append(f"Rows without one value per hole: {[kind for kind in values if not values[kind]]}")
        return
    if len(set(lines_read.values())) < len(lines_read):
        parsed.warnings.append(f"One line was read as two rows: {lines_read}")
        return
    if "score" in row_order:
        parsed.score_row = _coerce_18_ints(values["score"])
        parsed.score_to_par_hint = row_hints["score_to_par"]
    parsed.putts_row = _coerce_18_ints(values["putts"]) if "putts" in values else []
    parsed.shots_to_green_row = _coerce_18_ints(values["shots"]) if "shots" in values else []


def _normalize_lines(text: str) -> List[str]:
    out: List[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("|") and line.endswith("|"):
            line = line.strip("|").replace("|", " ")
        line = re.sub(r"\s+", " ", line).strip()
        if line and not set(line).issubset({"-", ":", " "}):
            out.append(line)
    return out


def _merge_parsed_halves(
    front: "ParsedScorecardRows",
    back: "ParsedScorecardRows",
) -> "ParsedScorecardRows":
    def _merge_lists(a: list, b: list) -> list:
        a9 = (list(a) + [None] * 9)[:9]
        b_padded = list(b) + [None] * 18
        b9 = b_padded[9:18]
        return a9 + b9

    merged = ParsedScorecardRows(extraction_mode="2d_column_split")
    merged.player_name = front.player_name or back.player_name
    merged.score_to_par_hint = front.score_to_par_hint or back.score_to_par_hint
    merged.warnings = front.warnings + back.warnings
    merged.markdown = front.markdown

    merged.par_row = _merge_lists(front.par_row, back.par_row)
    merged.handicap_row = _merge_lists(front.handicap_row, back.handicap_row)
    merged.score_row = _merge_lists(front.score_row, back.score_row)
    merged.putts_row = _merge_lists(front.putts_row, back.putts_row)
    merged.gir_row = _merge_lists(front.gir_row, back.gir_row)
    merged.shots_to_green_row = _merge_lists(front.shots_to_green_row, back.shots_to_green_row)
    merged.raw_putts_row = _merge_lists(front.raw_putts_row, back.raw_putts_row)
    merged.raw_shots_to_green_row = _merge_lists(
        front.raw_shots_to_green_row,
        back.raw_shots_to_green_row,
    )
    merged.calculated_row = _merge_lists(front.calculated_row, back.calculated_row)
    merged.unplaced_holes = front.unplaced_holes + back.unplaced_holes

    tee_dict: Dict[str, "ParsedTeeRow"] = {}
    for tr in front.tee_rows:
        tee_dict[tr.label] = ParsedTeeRow(label=tr.label, yardages=_merge_lists(tr.yardages, []))
    for tr in back.tee_rows:
        if tr.label in tee_dict:
            tee_dict[tr.label].yardages = _merge_lists(tee_dict[tr.label].yardages[:9], tr.yardages)
        else:
            tee_dict[tr.label] = ParsedTeeRow(label=tr.label, yardages=_merge_lists([], tr.yardages))
    merged.tee_rows = list(tee_dict.values())

    return merged


def _col_map_to_18_list(d: Dict[int, Optional[int]]) -> List[Optional[int]]:
    out: List[Optional[int]] = [None] * 18
    for hole_num, val in d.items():
        if 1 <= hole_num <= HOLES_PER_ROUND:
            out[hole_num - 1] = val
    return out


def _named_row_minimum(min_scores: int) -> int:
    return max(2, min_scores // 2)


def _classified_rows(raw_lines: List[str], col_map: Dict[int, int]) -> List[Tuple[str, List[str], int]]:
    rows = ((i, split_pipe_row(line)) for i, line in enumerate(raw_lines))
    first_data_col = first_data_column(col_map)
    return [(identify_row_label(cells, first_data_col), cells, i) for i, cells in rows if len(cells) >= 2]


def _printed_rows(
    raw_lines: List[str], col_map: Dict[int, int], player_name: Optional[str], row_hints: dict, diag: List[str],
    *, min_scores: int = 4,
) -> Tuple[ParsedScorecardRows, Optional[int]]:
    parsed = ParsedScorecardRows(extraction_mode="2d_column", player_name=player_name)
    preferred_name = (player_name or "").lower().strip()
    first_data_col = first_data_column(col_map)
    classified = _classified_rows(raw_lines, col_map)
    header = header_cells([raw_lines], col_map)
    width = len(header) if header else None
    par_row_moved = False
    for label, cells, _ in classified:
        if label == "par":
            par_row_moved = width is not None and len(cells) != width
            par_map = _nines_matching_their_par_total(cells, col_map) if par_row_moved else col_map
            d = extract_values_by_col_map(cells, par_map, parse_fn=lambda c: parse_int_cell(c, max_abs=10))
            vals = _col_map_to_18_list(d)
            valid = [v for v in vals if v is not None and 3 <= v <= 6]
            if len(valid) >= (min_scores // 2 + 1):
                parsed.par_row = vals
            break
    if par_row_moved:
        diag.append(f"par row is {len(cells)} cells wide, the header {width}: kept only a nine matching its total")
        width = max(width or 0, len(cells))
    elif not parsed.par_row and row_hints.get("score_to_par"):
        for label, cells, raw_idx in classified:
            if label in ("separator", "hole", "handicap", "tee"):
                continue
            if preferred_name and row_matches_name(cells, col_map, preferred_name):
                continue
            evidence = par_row_evidence(cells, col_map)
            if evidence:
                parsed.par_row = _col_map_to_18_list(
                    extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=10))
                )
                diag.append(f"par row taken from line {raw_idx} by its values ({evidence}); label {cells[:first_data_col]!r}")
                break

    for label, cells, _ in classified:
        if label == "handicap":
            d = extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=18))
            parsed.handicap_row = _col_map_to_18_list(d)
            break

    for label, cells, _ in classified:
        if label in ("separator", "hole", "par", "handicap"):
            continue
        tee_label = cells[0].upper().strip()
        if not tee_label or first_data_column(col_map) == 0:
            continue
        d = extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c))
        yardages = _col_map_to_18_list(d)
        vals = [v for v in yardages if v is not None]
        if len(vals) < max(4, min_scores // 2):
            continue
        if any(v <= 0 for v in vals):
            continue
        large = [v for v in vals if v >= 100]
        if len(large) >= max(4, len(vals) // 2):
            if not any(tr.label == tee_label for tr in parsed.tee_rows):
                parsed.tee_rows.append(ParsedTeeRow(label=tee_label, yardages=yardages))
    return parsed, width


def _extract_2d_from_raw_lines(
    raw_lines: List[str],
    col_map: Dict[int, int],
    player_name: Optional[str],
    row_hints: dict,
    *,
    min_scores: int = 9,
    forced_anchor_line_idx: Optional[int] = None,
    require_name_match: bool = False,
    blanks_allowed: bool = False,
    one_half: bool = False,
    diagnostics: List[str],
) -> Tuple[Optional[ParsedScorecardRows], int]:
    diag = diagnostics
    parsed, width = _printed_rows(raw_lines, col_map, player_name, row_hints, diag, min_scores=min_scores)
    preferred_name = (player_name or "").lower().strip()
    classified = _classified_rows(raw_lines, col_map)
    header = header_cells([raw_lines], col_map)

    anchor_classified_idx: Optional[int] = None
    anchor_cells: Optional[List[str]] = None
    anchor_raw_line_idx: int = -1
    row_minimum = min_scores

    if forced_anchor_line_idx is not None:
        row_minimum = 0 if one_half else _named_row_minimum(min_scores)
        for cls_i, (label, cells, raw_idx) in enumerate(classified):
            if raw_idx != forced_anchor_line_idx or label in ("separator", "hole", "par", "handicap", "tee"):
                continue
            numbers = extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=15))
            if "/" not in cells[0] and sum(v is not None for v in numbers.values()) >= row_minimum:
                anchor_classified_idx, anchor_cells, anchor_raw_line_idx = cls_i, cells, raw_idx
        if anchor_cells is None:
            diag.append(f"no usable row at line {forced_anchor_line_idx}, which needs {row_minimum} hole values")
            return None, -1

    if anchor_cells is None:
        handicap_classified_idx = next(
            (i for i, (lbl, _, _) in enumerate(classified) if lbl == "handicap"), -1
        )

        if preferred_name:
            name_rows = 0
            for i, (_label, cells, raw_idx) in enumerate(classified):
                if not row_matches_name(cells, col_map, preferred_name):
                    continue
                name_rows += 1
                d = extract_values_by_col_map(
                    cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=15)
                )
                found = sum(1 for v in d.values() if v is not None)
                enough = found >= _named_row_minimum(min_scores)
                if enough or (found and blanks_allowed and anchor_cells is None):
                    anchor_classified_idx = i
                    anchor_cells = cells
                    parsed.player_row_found = True
                if enough:
                    break
                diag.append(f"row at line {raw_idx} matches the name but has only {found} hole values")
            if anchor_cells is None:
                diag.append(
                    f"no row labeled {player_name!r} with hole values ({name_rows} label match(es)) "
                    f"among {len(classified)} table rows"
                )

        if anchor_cells is None and require_name_match and preferred_name:
            return None, -1

        if anchor_cells is None:
            for i, (label, cells, _raw_idx) in enumerate(classified):
                if i <= handicap_classified_idx:
                    continue
                if label != "score_candidate":
                    continue
                d = extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=15))
                if sum(1 for v in d.values() if v is not None) >= min_scores:
                    anchor_classified_idx = i
                    anchor_cells = cells
                    break

        if anchor_cells is not None and anchor_classified_idx is not None:
            anchor_raw_line_idx = classified[anchor_classified_idx][2]

    if anchor_cells is None or anchor_classified_idx is None:
        diag.append("no player score row found below the handicap row")
        return None, -1

    logger.info(
        "2D extract: anchor at classified_idx=%s raw_line=%s cells=%s",
        anchor_classified_idx, anchor_raw_line_idx, anchor_cells,
    )

    next_golfer = next((
        i for i, line in enumerate(raw_lines[anchor_raw_line_idx + 1:], anchor_raw_line_idx + 1)
        if len(cells := split_pipe_row(line) or [line]) == 1 and labels_another_golfer(cells, anchor_cells, col_map, player_name)
    ), len(raw_lines))
    classified = [row for row in classified if row[2] < next_golfer]
    own_rows = golfer_rows([cells for _, cells, _ in classified], anchor_classified_idx, col_map, player_name, row_hints)
    if own_rows is None:
        diag.append(f"rows around line {anchor_raw_line_idx} refused: no score row, or another golfer's label on it")
        return None, -1
    values, to_par = read_rows(own_rows, col_map, row_hints)
    parsed.score_to_par_hint = to_par or None
    parsed.score_row = _col_map_to_18_list(values["score"])
    parsed.putts_row = _col_map_to_18_list(values["putts"]) if "putts" in values else []
    parsed.shots_to_green_row = _col_map_to_18_list(values["shots"]) if "shots" in values else []

    if row_hints["name_on_row"] not in row_hints["row_order"]:
        logger.debug("2D extract: no row_order/name_on_row, using default putts scan")
        found_putts = False
        for label, cells, _ in classified[anchor_classified_idx + 1:anchor_classified_idx + 6]:
            if label in ("separator", "hole", "par", "handicap", "tee"):
                continue
            if width is not None and len(cells) != width:
                break
            if labels_another_golfer(cells, anchor_cells, col_map, player_name):
                break
            d = extract_values_by_col_map(
                cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=STAT_ROW_LIMITS["putts"])
            )
            vals = _col_map_to_18_list(d)
            if sum(1 for v in vals if v is not None) >= min_scores // 2:
                if not found_putts:
                    parsed.putts_row = vals
                    found_putts = True
                    logger.info("2D extract: putts found via scan cells=%s", cells)
                    continue
                if _looks_like_shots_row(vals):
                    parsed.raw_shots_to_green_row = vals
                    logger.info("2D extract: internal secondary row captured for sign disambiguation")
                    break

    pars = {hole: (parsed.par_row[hole - 1] if parsed.par_row else None) if to_par else 0 for hole in col_map}
    if width is not None:
        _place_golfer_rows(parsed, own_rows, col_map, width, pars, diag)

    score_count = sum(1 for v in parsed.score_row if v is not None)
    if one_half and score_count == 0:
        parsed.score_row = parsed.putts_row = parsed.shots_to_green_row = []
        return parsed, anchor_raw_line_idx
    every_hole = min(len(col_map), HOLES_PER_NINE) if row_hints.get("nine_holes_played") else len(col_map)
    required_scores = (every_hole if blanks_allowed else row_minimum) - len(parsed.unplaced_holes)
    header_fits = header is not None and len(header) == width
    if score_count < required_scores and not (blanks_allowed and header_fits and _blanks_can_stay(
        parsed, own_rows, col_map, pars,
        named_once=len(named_rows_with_values(raw_lines, col_map, player_name or "")) <= 1,
        named_on_score=row_hints["name_on_row"] in (None, "score"), one_half=one_half, diag=diag,
    )):
        diag.append(
            f"score row at line {anchor_raw_line_idx} has {score_count} of {required_scores} required hole values"
        )
        return None, -1

    logger.debug(
        "2D extract: final score=%s putts=%s shots=%s",
        [v for v in parsed.score_row if v is not None],
        [v for v in parsed.putts_row if v is not None],
        [v for v in parsed.shots_to_green_row if v is not None],
    )

    return parsed, anchor_raw_line_idx


def _nines_matching_their_par_total(cells: List[str], col_map: Dict[int, int]) -> Dict[int, int]:
    nines = ({hole: col_map[hole] for hole in nine if hole in col_map} for nine in (FRONT_NINE, BACK_NINE))
    return {hole: col for nine in nines if nine and par_row_evidence(cells, nine) for hole, col in nine.items()}


def _place_golfer_rows(
    parsed: ParsedScorecardRows, own_rows: Dict[str, List[str]], col_map: Dict[int, int], width: int, pars: Values,
    diag: List[str],
) -> None:
    placed = place_rows(own_rows, col_map, width, pars=pars, to_par=parsed.score_to_par_hint is True)
    if placed is None:
        return
    parsed.score_row = _col_map_to_18_list(placed.values["score"])
    if "putts" in placed.values:
        parsed.putts_row = _col_map_to_18_list(placed.values["putts"])
    if "shots" in placed.values:
        parsed.shots_to_green_row = _col_map_to_18_list(placed.values["shots"])
    parsed.calculated_row = [["strokes"] if hole in placed.calculated else None for hole in FULL_ROUND]
    parsed.unplaced_holes = sorted(placed.unplaced)
    diag.append(
        f"the golfer's rows don't fit the hole header: worked out {sorted(placed.calculated)}, "
        f"left blank {parsed.unplaced_holes}"
    )


def _blanks_can_stay(
    parsed: ParsedScorecardRows, own_rows: Dict[str, List[str]], col_map: Dict[int, int], pars: Values, *,
    named_once: bool, named_on_score: bool, one_half: bool, diag: List[str],
) -> bool:
    to_par = parsed.score_to_par_hint is True
    stored = _golfer_values(parsed)
    values = {kind: {hole: stored[kind][hole - 1] for hole in col_map} for kind in own_rows}
    if not named_once or not row_is_surely_the_golfers(values, pars, to_par=to_par, named_on_score=named_on_score):
        diag.append("a score row with blank holes refused: nothing shows it is the golfer's")
        return False
    slid = holes_that_may_have_slid(values, own_rows["score"], col_map, pars, to_par=to_par)
    if slid:
        diag.append(f"left blank {sorted(slid)}: the row may have slid")
        for kind in own_rows:
            for hole in slid:
                stored[kind][hole - 1] = None
        parsed.unplaced_holes = sorted(slid.union(parsed.unplaced_holes))
    return one_half or any(score is not None for score in parsed.score_row)


def _golfer_values(parsed: ParsedScorecardRows) -> Dict[str, List[Optional[int]]]:
    return {"score": parsed.score_row, "putts": parsed.putts_row, "shots": parsed.shots_to_green_row}


def _rows_disagree(parsed: ParsedScorecardRows, col_map: Dict[int, int]) -> bool:
    rows = {**_golfer_values(parsed), "par": parsed.par_row if parsed.score_to_par_hint else [0] * HOLES_PER_ROUND}
    if not all(rows.values()):
        return False
    values = {kind: {hole: row[hole - 1] for hole in col_map} for kind, row in rows.items()}
    checks = breakdown_checks(values, list(col_map), values["par"], birdies_may_lack_a_minus=bool(parsed.score_to_par_hint))
    return len(checks) >= MIN_HOLES_ADDING_UP and 2 * sum(checks) <= len(checks)


def _has_blanks(parsed: ParsedScorecardRows, col_map: Dict[int, int], row_hints: dict) -> bool:
    rows = _golfer_values(parsed)
    own = [rows[kind] for kind in {"score", *row_hints["row_order"]}]
    return any(not row or None in (row[hole - 1] for hole in col_map) for row in own)


def _extract_player_name_hint(user_context: Optional[str]) -> Optional[str]:
    ctx = (user_context or "").strip()
    if not ctx:
        return None
    m = _NAME_RE.search(ctx)
    if not m:
        m = _ROW_NAME_RE.search(ctx)
    if not m:
        return None
    name = m.group(1).strip()
    if "." in name:
        name = name[: name.index(".")].strip()
    return " ".join(w.capitalize() for w in name.split()) or None


def _chosen_player(ctx: str) -> Optional[int]:
    match = _CHOSEN_PLAYER_RE.search(ctx)
    return int(match.group(1)) if match else None


def _extract_row_hints(user_context: Optional[str]) -> dict:
    ctx = (user_context or "").lower()
    single_score_row = any(
        phrase in ctx
        for phrase in (
            "only one row",
            "one row only",
            "single row",
            "row only",
            "final score only",
            "only final score",
            "final scores only",
        )
    )
    name_on_row = _parse_name_on_row(user_context or "")
    row_order = _parse_simple_row_order(user_context or "")
    return {
        "name_on_row": name_on_row,
        "row_order": row_order,
        "row_order_explicit": (
            not single_score_row
            and
            ("first row" in ctx or "first is" in ctx)
            and ("second row" in ctx or "second is" in ctx)
            and ("third row" in ctx or "third is" in ctx)
            and ("shots onto green" in ctx or "shots to green" in ctx)
            and ("putts" in ctx)
            and ("score" in ctx or "final score" in ctx)
        ),
        "score_to_par": ("to par" in ctx) or ("scored to par" in ctx) or ("score-to-par" in ctx),
        "nine_holes_played": says_nine_holes_played(ctx),
        "player": _chosen_player(ctx),
        "single_score_row": single_score_row,
        "suppress_putts": any(
            phrase in ctx
            for phrase in (
                "no putting",
                "no putts",
                "without putting",
                "without putts",
                "no putt data",
            )
        ),
        "suppress_gir": any(
            phrase in ctx
            for phrase in (
                "no gir",
                "without gir",
                "no g.i.r",
                "without g.i.r",
                "no greens in regulation",
                "without greens in regulation",
            )
        ),
    }


def _apply_field_suppression(parsed: ParsedScorecardRows, row_hints: dict) -> None:
    if not parsed.raw_putts_row and parsed.putts_row:
        parsed.raw_putts_row = list(parsed.putts_row)
    if not parsed.raw_shots_to_green_row and parsed.shots_to_green_row:
        parsed.raw_shots_to_green_row = list(parsed.shots_to_green_row)
    if row_hints.get("suppress_putts"):
        parsed.putts_row = []
    if row_hints.get("suppress_gir"):
        parsed.gir_row = []


def _line_ints(line: str, *, max_abs: Optional[int] = None) -> List[int]:
    replaced = line.replace("−", "-")
    for k, v in CIRCLED_TO_DIGIT.items():
        replaced = replaced.replace(k, v)
    nums = [int(x) for x in INT_RE.findall(replaced)]
    if max_abs is not None:
        nums = [n for n in nums if abs(n) <= max_abs]
    return nums


def _extract_hole_numbers(lines: List[str]) -> List[int]:
    best: List[int] = []
    for line in lines:
        if "hole" not in line.lower():
            continue
        nums = _line_ints(line, max_abs=30)
        seq = [n for n in nums if 1 <= n <= 18]
        if len(seq) > len(best):
            best = seq
    dedup: List[int] = []
    seen = set()
    for n in best:
        if n not in seen:
            dedup.append(n)
            seen.add(n)
    return dedup[:18]


def _extract_par_row(lines: List[str]) -> List[int]:
    for line in lines:
        lower = line.lower()
        if "par" not in lower:
            continue
        nums = _line_ints(line, max_abs=15)
        normalized = _normalize_hole_values(nums)
        hole_like = [n for n in normalized if 3 <= n <= 6]
        if len(hole_like) >= HOLES_PER_NINE:
            return normalized[:18]
    return []


def _extract_handicap_row(lines: List[str]) -> Tuple[Optional[int], List[int]]:
    for i, line in enumerate(lines):
        if HANDICAP_RE.search(line):
            nums = [n for n in _line_ints(line, max_abs=18) if 1 <= n <= 18]
            return i, nums
    return None, []


def _extract_tee_rows(lines: List[str]) -> List[Tuple[str, List[int]]]:
    rows: List[Tuple[str, List[int]]] = []
    for line in lines:
        lower = line.lower()
        if HANDICAP_RE.search(lower) or "hole" in lower or "par" in lower:
            continue
        parts = line.split()
        if not parts:
            continue
        label = parts[0]
        nums = _line_ints(line)
        nums = _normalize_hole_values(nums)
        if len(nums) < HOLES_PER_NINE:
            continue
        if any(n <= 0 for n in nums):
            continue
        large = [n for n in nums if n >= 100]
        if len(large) >= max(4, len(nums) // 2):
            rows.append((label.upper(), nums[:18]))
    return rows


def _extract_score_row(
    lines: List[str],
    player_name: Optional[str],
    tee_rows: List[Tuple[str, List[int]]],
    handicap_idx: Optional[int],
    *,
    require_name_match: bool = False,
) -> Tuple[Optional[int], List[int]]:
    tee_labels = {label.lower() for label, _ in tee_rows}
    start = (handicap_idx + 1) if handicap_idx is not None else 0
    preferred_name = (player_name or "").lower().strip()

    if preferred_name:
        for i in range(len(lines)):
            if not name_matches_tokens(lines[i], preferred_name):
                continue
            at, values = _row_near(_lines_of_golfer(lines, i, player_name), i, partial(_line_ints, max_abs=15), start)
            if values:
                return at, values
        if require_name_match:
            return None, []

    for i in range(start, len(lines)):
        line = lines[i]
        lower = line.lower()
        first = lower.split(" ", 1)[0]
        if first in tee_labels:
            continue
        if "handicap" in lower or "hdcp" in lower or "hcp" in lower or "hole" in lower or "par" in lower:
            continue
        nums = _line_ints(line, max_abs=15)
        if len(nums) >= HOLES_PER_NINE:
            values = _one_value_per_hole(nums)
            return (i, values) if values else (None, [])
    return None, []


def _extract_next_small_int_row(lines: List[str], start_idx: int, *, max_abs: int) -> List[int]:
    for i in range(max(0, start_idx), min(len(lines), start_idx + 6)):
        nums = _line_ints(lines[i], max_abs=max_abs)
        if len(nums) >= HOLES_PER_NINE:
            return _one_value_per_hole(nums)
    return []


def _extract_next_to_par_row(lines: List[str], start_idx: int) -> List[int]:
    for i in range(max(0, start_idx), min(len(lines), start_idx + 6)):
        vals = _line_to_par_values(lines[i])
        if len(vals) >= HOLES_PER_NINE:
            return _one_value_per_hole(vals)
    return []


def _extract_next_gir_like_row(lines: List[str], start_idx: int) -> List[Optional[bool]]:
    for i in range(max(0, start_idx), min(len(lines), start_idx + 8)):
        line = lines[i]
        normalized = line
        for k, v in CIRCLED_TO_DIGIT.items():
            normalized = normalized.replace(k, v)
        tokens = re.findall(r"(?<!\d)[01](?!\d)", normalized)
        if len(tokens) >= HOLES_PER_NINE:
            return [t == "1" for t in tokens[:18]]
    return []


def _coerce_18_ints(values: List[int], *, max_abs: Optional[int] = None) -> List[Optional[int]]:
    out: List[Optional[int]] = []
    for n in values[:18]:
        if max_abs is not None and abs(n) > max_abs:
            out.append(None)
        else:
            out.append(n)
    while len(out) < HOLES_PER_ROUND:
        out.append(None)
    return out


def _coerce_18_bools(values: List[Optional[bool]]) -> List[Optional[bool]]:
    out = list(values[:18])
    while len(out) < HOLES_PER_ROUND:
        out.append(None)
    return out


def _line_to_par_values(line: str) -> List[int]:
    raw = line.replace("−", "-")
    tokens = TO_PAR_TOKEN_RE.findall(raw)
    vals: List[int] = []
    for tok in tokens:
        if tok in CIRCLED_TO_DIGIT:
            digit = int(CIRCLED_TO_DIGIT[tok])
            vals.append(-digit if digit > 0 else 0)
            continue
        try:
            n = int(tok)
        except ValueError:
            continue
        if -9 <= n <= 9:
            vals.append(n)
    return vals


def _one_value_per_hole(values: List[int]) -> List[int]:
    nine, total = values[:HOLES_PER_NINE], values[HOLES_PER_NINE:]
    normalized = nine if total == [sum(nine)] else _normalize_hole_values(values)
    return normalized if len(normalized) in (HOLES_PER_NINE, HOLES_PER_ROUND) else []


def _normalize_hole_values(values: List[int]) -> List[int]:
    if len(values) <= HOLES_PER_ROUND:
        return values

    def looks_like_front_subtotal(subtotal: int, front_nine: List[int]) -> bool:
        if not front_nine:
            return False
        expected = sum(front_nine)
        if abs(subtotal - expected) <= 2:
            return True
        max_hole = max(abs(v) for v in front_nine)
        return abs(subtotal) >= max_hole + 3

    if len(values) >= 20:
        candidate = values[:9] + values[10:19]
        if len(candidate) == HOLES_PER_ROUND:
            return candidate
        return values[:18]

    if len(values) == 19:
        if looks_like_front_subtotal(values[9], values[:9]):
            candidate = values[:9] + values[10:19]
            if len(candidate) == HOLES_PER_ROUND:
                return candidate
        return values[:18]

    return values[:18]


def _looks_like_to_par_row(values: List[Optional[int]]) -> bool:
    nums = [v for v in values if v is not None]
    if len(nums) < HOLES_PER_NINE:
        return False
    in_range = [v for v in nums if -4 <= v <= 4]
    if len(in_range) < int(0.9 * len(nums)):
        return False
    zeros_ones = [v for v in nums if v in {0, 1, -1}]
    return len(zeros_ones) >= int(0.6 * len(nums))


def _looks_like_shots_row(values: List[Optional[int]]) -> bool:
    nums = [v for v in values if v is not None]
    if len(nums) < HOLES_PER_NINE:
        return False
    return all(1 <= v <= 6 for v in nums) and (sum(nums) / len(nums) <= 3.5)

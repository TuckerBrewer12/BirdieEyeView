from __future__ import annotations

import logging
import re
from typing import Dict, Iterable, List, Optional, Tuple

from pydantic import Field

from models.base import BaseGolfModel
from models.hole import HOLES_PER_NINE, HOLES_PER_ROUND
from services.scorecard_player_rows import (
    name_matches_tokens,
    paired_back_anchor,
    row_matches_name,
    unlabeled_player_anchor,
)
from services.scorecard_sections import (
    find_hole_column_map,
    find_unlabeled_section_col_map,
    split_sections,
)
from services.scorecard_table import (
    CIRCLED_TO_DIGIT,
    HANDICAP_RE,
    INT_RE,
    extract_values_by_col_map,
    first_data_column,
    identify_row_label,
    par_row_evidence,
    parse_int_cell,
    split_pipe_row,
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
    sign_evidence_trusted: bool = False
    warnings: List[str] = Field(default_factory=list)
    diagnostics: List[str] = Field(default_factory=list)
    player_row_found: bool = False
    markdown: str = ""
    extraction_mode: str = "positional"


_NAME_RE = re.compile(r"\bmy name is\s+([a-z0-9][a-z0-9 '.\-]{0,40})\b", re.IGNORECASE)
_ROW_NAME_RE = re.compile(r"\b(?:scan|read|use)\s+([a-z0-9][a-z0-9 '\-]{1,40})\s+row\b", re.IGNORECASE)
_TO_PAR_TOKEN_RE = re.compile(r"[+\-−]?\d+|[①②③④⑤⑥⑦⑧⑨❶❷❸❹❺❻❼❽❾➀➁➂➃➄➅➆➇➈⓿⓪]|[eE]")
_NAME_ON_ROW_RE = re.compile(r"name on (shots?(?: to green)?|putts?|score)\s+row", re.IGNORECASE)
_SIMPLE_ROW_ORDER_RE = re.compile(r"row order:\s*([a-z ,]+?)(?:\.|$)", re.IGNORECASE)


def parse_mistral_scorecard_rows(
    markdown_text: str,
    *,
    user_context: Optional[str] = None,
) -> ParsedScorecardRows:
    text = (markdown_text or "").strip()

    raw_lines = text.splitlines()
    row_hints_2d = _extract_row_hints(user_context)
    player_name_2d = _extract_player_name_hint(user_context)

    logger.debug(
        "Parser hints: has_user_context=%s has_player_name_hint=%s name_on_row=%r row_order=%r",
        bool((user_context or "").strip()),
        bool(player_name_2d),
        row_hints_2d.get("name_on_row"),
        row_hints_2d.get("row_order"),
    )

    diag: List[str] = []

    def _finish(result: ParsedScorecardRows) -> ParsedScorecardRows:
        result.markdown = text
        result.diagnostics = diag + [d for d in result.diagnostics if d not in diag]
        _apply_field_suppression(result, row_hints_2d)
        return result

    def _extract_half(
        lines: List[str],
        col_map: Dict[int, int],
        *,
        min_scores: int,
        anchor: Optional[int] = None,
    ) -> Tuple[Optional[ParsedScorecardRows], int]:
        if anchor is not None:
            return _extract_2d_from_raw_lines(
                lines, col_map, player_name_2d, row_hints_2d, min_scores=min_scores,
                forced_anchor_line_idx=anchor, exact_anchor=True, diagnostics=diag,
            )
        result, anchor_idx = _extract_2d_from_raw_lines(
            lines, col_map, player_name_2d, row_hints_2d, min_scores=min_scores,
            require_name_match=bool(player_name_2d), diagnostics=diag,
        )
        if result is None and player_name_2d:
            fallback = unlabeled_player_anchor(lines, col_map, row_hints_2d, diag)
            if fallback is not None:
                result, anchor_idx = _extract_2d_from_raw_lines(
                    lines, col_map, player_name_2d, row_hints_2d, min_scores=min_scores,
                    forced_anchor_line_idx=fallback, exact_anchor=True, diagnostics=diag,
                )
                if result is not None:
                    result.player_row_found = False
        return result, anchor_idx

    sections = split_sections(raw_lines)
    if sections is not None:
        (front_lines, front_map, front_hdr_idx), (back_lines, back_map, back_hdr_idx) = sections
        diag.append(
            f"split tables: front {len(front_lines)} lines (holes {min(front_map)}-{max(front_map)}), "
            f"back {len(back_lines)} lines (holes {min(back_map)}-{max(back_map)})"
        )
        front_result, front_anchor_idx = _extract_half(front_lines, front_map, min_scores=4)
        if front_result is not None and front_anchor_idx >= 0:
            back_min = max(4, len(back_map) - 2)
            back_result: Optional[ParsedScorecardRows] = None
            paired = paired_back_anchor(
                front_lines, front_map, front_anchor_idx, back_lines, back_map, row_hints_2d, diag
            )
            if paired is not None:
                back_result, _ = _extract_half(back_lines, back_map, min_scores=back_min, anchor=paired)
            if back_result is None:
                header_offset = front_anchor_idx - front_hdr_idx
                diag.append(f"back nine: trying the front row offset {header_offset} from the back header")
                back_result, _ = _extract_2d_from_raw_lines(
                    back_lines, back_map, player_name_2d, row_hints_2d,
                    min_scores=back_min, forced_anchor_line_idx=back_hdr_idx + header_offset, diagnostics=diag,
                )
            if back_result is not None:
                merged = _merge_parsed_halves(front_result, back_result)
                merged.player_row_found = front_result.player_row_found
                return _finish(merged)
            diag.append("back nine could not be paired with the front nine")

        if player_name_2d and front_result is None:
            front_in_back, back_front_anchor = _extract_2d_from_raw_lines(
                back_lines, front_map, player_name_2d, row_hints_2d, min_scores=4,
                require_name_match=True, diagnostics=diag,
            )
            if front_in_back is not None and back_front_anchor >= 0:
                unlabeled = find_unlabeled_section_col_map(
                    back_lines, start_after_idx=back_front_anchor + 2, start_hole=10
                )
                if unlabeled is not None:
                    back_nine_col_map, par_row_idx = unlabeled
                    back_in_back, _ = _extract_2d_from_raw_lines(
                        back_lines, back_nine_col_map, player_name_2d, row_hints_2d,
                        min_scores=len(back_nine_col_map),
                        forced_anchor_line_idx=par_row_idx + 2, diagnostics=diag,
                    )
                    if back_in_back is not None:
                        merged = _merge_parsed_halves(front_in_back, back_in_back)
                        merged.player_row_found = front_in_back.player_row_found
                        return _finish(merged)

        if player_name_2d:
            return _finish(ParsedScorecardRows(
                player_name=player_name_2d,
                player_row_found=front_result is not None and front_result.player_row_found,
                warnings=["Player score row is incomplete across split tables"],
            ))

    col_map = find_hole_column_map(raw_lines)
    if col_map is not None:
        result_2d, _ = _extract_half(raw_lines, col_map, min_scores=9)
        if result_2d is not None:
            return _finish(result_2d)
        if player_name_2d:
            named_row_present = any(
                (cells := split_pipe_row(line)) and row_matches_name(cells, col_map, player_name_2d)
                for line in raw_lines
            )
            return _finish(ParsedScorecardRows(
                player_name=player_name_2d,
                player_row_found=named_row_present,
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
        return parsed
    parsed.player_row_found = bool(parsed.player_name)
    diag.append(f"positional pass: score row at text line {anchor_idx}")

    name_on_row = _parse_name_on_row(user_context or "")
    simple_row_order = _parse_simple_row_order(user_context or "")
    if name_on_row and simple_row_order:
        _apply_name_based_mapping(parsed, lines, anchor_idx, name_on_row, simple_row_order, row_hints)
        _apply_field_suppression(parsed, row_hints)
        return parsed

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
        to_par_vals = _extract_to_par_at(lines, anchor_idx)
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


def _extract_row_at(lines: List[str], line_idx: int, *, max_abs: int) -> List[int]:
    for delta in (0, 1, -1, 2, -2):
        i = line_idx + delta
        if 0 <= i < len(lines):
            nums = _line_ints(lines[i], max_abs=max_abs)
            normalized = _normalize_hole_values(nums)
            if len(normalized) >= HOLES_PER_NINE:
                return normalized[:18]
    return []


def _extract_to_par_at(lines: List[str], line_idx: int) -> List[int]:
    for delta in (0, 1, -1, 2, -2):
        i = line_idx + delta
        if 0 <= i < len(lines):
            vals = _line_to_par_values(lines[i])
            normalized = _normalize_hole_values(vals)
            if len(normalized) >= HOLES_PER_NINE:
                return normalized[:18]
    return []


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

    name_pos = row_order.index(name_on_row)

    def line_for(row_type: str) -> Optional[int]:
        if row_type not in row_order:
            return None
        return name_line_idx + (row_order.index(row_type) - name_pos)

    score_line = line_for("score")
    putts_line = line_for("putts")
    shots_line = line_for("shots")

    if score_line is not None:
        if row_hints.get("score_to_par"):
            vals = _extract_to_par_at(lines, score_line)
        else:
            vals = _extract_row_at(lines, score_line, max_abs=15)
        if vals:
            parsed.score_row = _coerce_18_ints(vals, max_abs=15)
            if row_hints.get("score_to_par"):
                parsed.score_to_par_hint = True
        else:
            parsed.warnings.append(f"Could not extract score row at expected OCR line {score_line}")

    if putts_line is not None:
        vals = _extract_row_at(lines, putts_line, max_abs=6)
        if vals:
            parsed.putts_row = _coerce_18_ints(vals, max_abs=6)

    if shots_line is not None:
        vals = _extract_row_at(lines, shots_line, max_abs=10)
        if vals:
            parsed.shots_to_green_row = _coerce_18_ints(vals, max_abs=10)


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
    merged.sign_evidence_trusted = (
        front.sign_evidence_trusted and back.sign_evidence_trusted
    )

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


def _parse_to_par_cell(cell: str) -> Optional[int]:
    normalized = cell.replace("−", "-")
    tokens = _TO_PAR_TOKEN_RE.findall(normalized)
    for tok in tokens:
        if tok in CIRCLED_TO_DIGIT:
            digit = int(CIRCLED_TO_DIGIT[tok])
            return -digit if digit > 0 else 0
        if tok in {"E", "e"}:
            return 0
        try:
            n = int(tok)
            if -9 <= n <= 9:
                return n
        except ValueError:
            continue
    return None


def _col_map_to_18_list(d: Dict[int, Optional[int]]) -> List[Optional[int]]:
    out: List[Optional[int]] = [None] * 18
    for hole_num, val in d.items():
        if 1 <= hole_num <= HOLES_PER_ROUND:
            out[hole_num - 1] = val
    return out


_NOT_PLAYER_LABELS = ("separator", "hole", "par", "handicap", "tee")

_TableRow = Tuple[str, List[str], int]


def _classify_rows(raw_lines: List[str], first_data_col: int) -> List[_TableRow]:
    rows: List[_TableRow] = []
    for i, line in enumerate(raw_lines):
        cells = split_pipe_row(line)
        if len(cells) >= 2:
            rows.append((identify_row_label(cells, first_data_col), cells, i))
    return rows


def _ints_by_column(cells: List[str], col_map: Dict[int, int], max_abs: Optional[int] = None) -> Dict[int, Optional[int]]:
    return extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=max_abs))


def _filled(values: Iterable[Optional[int]]) -> int:
    return sum(v is not None for v in values)


def _par_row(
    rows: List[_TableRow],
    col_map: Dict[int, int],
    row_hints: dict,
    preferred_name: str,
    min_scores: int,
    diag: List[str],
) -> List[Optional[int]]:
    labelled = next((cells for label, cells, _ in rows if label == "par"), None)
    if labelled is not None:
        values = _col_map_to_18_list(_ints_by_column(labelled, col_map, 10))
        if len([v for v in values if v is not None and 3 <= v <= 6]) >= min_scores // 2 + 1:
            return values
    if not row_hints.get("score_to_par"):
        return []
    for label, cells, raw_idx in rows:
        if label in ("separator", "hole", "handicap", "tee"):
            continue
        if preferred_name and row_matches_name(cells, col_map, preferred_name):
            continue
        evidence = par_row_evidence(cells, col_map)
        if evidence:
            label_cells = cells[: first_data_column(col_map)]
            diag.append(f"par row taken from line {raw_idx} by its values ({evidence}); label {label_cells!r}")
            return _col_map_to_18_list(_ints_by_column(cells, col_map, 10))
    return []


def _handicap_row(rows: List[_TableRow], col_map: Dict[int, int]) -> List[Optional[int]]:
    cells = next((cells for label, cells, _ in rows if label == "handicap"), None)
    return [] if cells is None else _col_map_to_18_list(_ints_by_column(cells, col_map, 18))


def _tee_rows(rows: List[_TableRow], col_map: Dict[int, int], min_scores: int) -> List[ParsedTeeRow]:
    tees: List[ParsedTeeRow] = []
    for label, cells, _ in rows:
        tee_label = cells[0].upper().strip()
        if label in ("separator", "hole", "par", "handicap") or not tee_label:
            continue
        yardages = _col_map_to_18_list(_ints_by_column(cells, col_map))
        values = [v for v in yardages if v is not None]
        if len(values) < max(4, min_scores // 2) or any(v <= 0 for v in values):
            continue
        long_enough = len([v for v in values if v >= 100]) >= max(4, len(values) // 2)
        if long_enough and not any(tee.label == tee_label for tee in tees):
            tees.append(ParsedTeeRow(label=tee_label, yardages=yardages))
    return tees


def _forced_anchor(
    rows: List[_TableRow],
    col_map: Dict[int, int],
    line_idx: int,
    exact: bool,
    min_scores: int,
    diag: List[str],
) -> Optional[int]:
    # OCR multi-line cells and differing row counts between front/back can shift rows by up to ±4.
    window = range(line_idx, line_idx + 1) if exact else range(max(0, line_idx - 4), line_idx + 5)
    best, best_count = None, 0
    for i, (label, cells, raw_idx) in enumerate(rows):
        if raw_idx not in window or label in _NOT_PLAYER_LABELS or "/" in cells[0]:
            continue
        count = _filled(_ints_by_column(cells, col_map, 15).values())
        if count > best_count:
            best, best_count = i, count
    if best is not None and best_count >= min_scores:
        return best
    diag.append(f"no usable row at forced anchor line {line_idx} (best had {best_count} values, needed {min_scores})")
    return None


def _named_anchor(
    rows: List[_TableRow],
    col_map: Dict[int, int],
    player_name: Optional[str],
    preferred_name: str,
    min_scores: int,
    diag: List[str],
) -> Optional[int]:
    name_rows = 0
    for i, (_label, cells, raw_idx) in enumerate(rows):
        if not row_matches_name(cells, col_map, preferred_name):
            continue
        name_rows += 1
        found = _filled(_ints_by_column(cells, col_map, 15).values())
        if found >= max(2, min_scores // 2):
            return i
        diag.append(f"row at line {raw_idx} matches the name but has only {found} hole values")
    diag.append(
        f"no row labeled {player_name!r} with hole values ({name_rows} label match(es)) among {len(rows)} table rows"
    )
    return None


def _first_score_row_below_handicap(rows: List[_TableRow], col_map: Dict[int, int], min_scores: int) -> Optional[int]:
    handicap = next((i for i, (label, _, _) in enumerate(rows) if label == "handicap"), -1)
    return next(
        (
            i
            for i, (label, cells, _) in enumerate(rows)
            if i > handicap
            and label == "score_candidate"
            and _filled(_ints_by_column(cells, col_map, 15).values()) >= min_scores
        ),
        None,
    )


def _score_values(
    cells: List[str], col_map: Dict[int, int], written_to_par: bool
) -> Tuple[List[Optional[int]], bool]:
    if not written_to_par:
        strokes = _ints_by_column(cells, col_map, 15)
        if not any(v is not None and v <= 0 for v in strokes.values()):
            return _col_map_to_18_list(strokes), False
    to_par = extract_values_by_col_map(cells, col_map, parse_fn=_parse_to_par_cell)
    return _col_map_to_18_list(to_par), True


def _read_rows_by_order(
    parsed: ParsedScorecardRows,
    rows: List[_TableRow],
    anchor: int,
    col_map: Dict[int, int],
    name_on_row: str,
    row_order: List[str],
    written_to_par: bool,
) -> None:
    def cells_for(row_type: str) -> Optional[List[str]]:
        if row_type not in row_order:
            return None
        idx = anchor + row_order.index(row_type) - row_order.index(name_on_row)
        return rows[idx][1] if 0 <= idx < len(rows) else None

    score_cells = cells_for("score")
    if score_cells is not None:
        parsed.score_row, read_to_par = _score_values(score_cells, col_map, written_to_par)
        if read_to_par:
            parsed.score_to_par_hint = True
    putts_cells = cells_for("putts")
    if putts_cells is not None:
        parsed.putts_row = _col_map_to_18_list(_ints_by_column(putts_cells, col_map, 6))
    shots_cells = cells_for("shots")
    if shots_cells is not None:
        parsed.shots_to_green_row = _col_map_to_18_list(_ints_by_column(shots_cells, col_map, 10))
    parsed.sign_evidence_trusted = (
        "putts" in row_order
        and "shots" in row_order
        and _filled(parsed.putts_row) == len(col_map)
        and _filled(parsed.shots_to_green_row) == len(col_map)
    )


def _read_rows_below_anchor(
    parsed: ParsedScorecardRows, rows: List[_TableRow], anchor: int, col_map: Dict[int, int], min_scores: int
) -> None:
    found_putts = False
    for label, cells, _ in rows[anchor + 1 : anchor + 6]:
        if label in _NOT_PLAYER_LABELS:
            continue
        values = _col_map_to_18_list(_ints_by_column(cells, col_map, 6))
        if _filled(values) < min_scores // 2:
            continue
        if not found_putts:
            parsed.putts_row = values
            found_putts = True
            logger.info("2D extract: putts found via scan cells=%s", cells)
        elif _looks_like_shots_row(values):
            parsed.raw_shots_to_green_row = values
            logger.info("2D extract: internal secondary row captured for sign disambiguation")
            return


def _extract_2d_from_raw_lines(
    raw_lines: List[str],
    col_map: Dict[int, int],
    player_name: Optional[str],
    row_hints: dict,
    *,
    min_scores: int = 9,
    forced_anchor_line_idx: Optional[int] = None,
    require_name_match: bool = False,
    exact_anchor: bool = False,
    diagnostics: Optional[List[str]] = None,
) -> Tuple[Optional[ParsedScorecardRows], int]:
    parsed = ParsedScorecardRows(extraction_mode="2d_column", player_name=player_name)
    diag = diagnostics if diagnostics is not None else parsed.diagnostics
    preferred_name = (player_name or "").lower().strip()
    rows = _classify_rows(raw_lines, first_data_column(col_map))

    parsed.par_row = _par_row(rows, col_map, row_hints, preferred_name, min_scores, diag)
    parsed.handicap_row = _handicap_row(rows, col_map)
    parsed.tee_rows = _tee_rows(rows, col_map, min_scores)

    anchor: Optional[int] = None
    if forced_anchor_line_idx is not None and forced_anchor_line_idx >= 0:
        anchor = _forced_anchor(rows, col_map, forced_anchor_line_idx, exact_anchor, min_scores, diag)
    if anchor is None and preferred_name:
        anchor = _named_anchor(rows, col_map, player_name, preferred_name, min_scores, diag)
        if anchor is not None:
            parsed.player_row_found = True
        elif require_name_match:
            return None, -1
    if anchor is None:
        anchor = _first_score_row_below_handicap(rows, col_map, min_scores)
    if anchor is None:
        diag.append("no player score row found below the handicap row")
        return None, -1

    _, anchor_cells, anchor_line = rows[anchor]
    logger.info("2D extract: anchor at classified_idx=%s raw_line=%s cells=%s", anchor, anchor_line, anchor_cells)

    written_to_par = bool(row_hints.get("score_to_par"))
    parsed.score_row, read_to_par = _score_values(anchor_cells, col_map, written_to_par)
    if read_to_par:
        parsed.score_to_par_hint = True

    name_on_row: Optional[str] = row_hints.get("name_on_row")
    row_order: List[str] = row_hints.get("row_order") or []
    if name_on_row and name_on_row in row_order:
        _read_rows_by_order(parsed, rows, anchor, col_map, name_on_row, row_order, written_to_par)
    else:
        _read_rows_below_anchor(parsed, rows, anchor, col_map, min_scores)

    score_count = _filled(parsed.score_row)
    required_scores = len(col_map) if require_name_match and player_name else min_scores
    if score_count < required_scores:
        diag.append(f"score row at line {anchor_line} has {score_count} of {required_scores} required hole values")
        return None, -1

    if not parsed.sign_evidence_trusted:
        parsed.sign_evidence_trusted = _sign_evidence_is_consistent(parsed, len(col_map))

    logger.debug(
        "2D extract: final score=%s putts=%s shots=%s",
        [v for v in parsed.score_row if v is not None],
        [v for v in parsed.putts_row if v is not None],
        [v for v in parsed.shots_to_green_row if v is not None],
    )

    return parsed, anchor_line


def _sign_evidence_is_consistent(parsed: ParsedScorecardRows, expected_count: int) -> bool:
    putts = parsed.raw_putts_row or parsed.putts_row
    shots = parsed.raw_shots_to_green_row or parsed.shots_to_green_row
    comparable = 0
    matching = 0
    for score, par, putt, shot in zip(parsed.score_row, parsed.par_row, putts, shots):
        if score is None or score == 1 or par is None or putt is None or shot is None:
            continue
        comparable += 1
        if shot + putt - par == score:
            matching += 1
    minimum = max(3, expected_count // 3)
    return comparable >= minimum and matching == comparable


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
            for delta in (0, 1, -1, 2, -2):
                j = i + delta
                if j < start or j >= len(lines):
                    continue
                nums = _line_ints(lines[j], max_abs=15)
                normalized = _normalize_hole_values(nums)
                if len(normalized) >= HOLES_PER_NINE:
                    return j, normalized[:18]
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
        normalized = _normalize_hole_values(nums)
        if len(normalized) >= HOLES_PER_NINE:
            return i, normalized[:18]
    return None, []


def _extract_next_small_int_row(lines: List[str], start_idx: int, *, max_abs: int) -> List[int]:
    for i in range(max(0, start_idx), min(len(lines), start_idx + 6)):
        nums = _line_ints(lines[i], max_abs=max_abs)
        normalized = _normalize_hole_values(nums)
        if len(normalized) >= HOLES_PER_NINE:
            return normalized[:18]
    return []


def _extract_next_to_par_row(lines: List[str], start_idx: int) -> List[int]:
    for i in range(max(0, start_idx), min(len(lines), start_idx + 6)):
        vals = _line_to_par_values(lines[i])
        normalized = _normalize_hole_values(vals)
        if len(normalized) >= HOLES_PER_NINE:
            return normalized[:18]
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
    tokens = _TO_PAR_TOKEN_RE.findall(raw)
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

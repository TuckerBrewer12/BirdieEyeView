from __future__ import annotations

import logging
from itertools import pairwise
import re
from typing import Callable, Dict, List, Optional, Tuple

from pydantic import Field

from models.base import BaseGolfModel
from models.hole import HOLES_PER_NINE, HOLES_PER_ROUND
from models.hole_layout import BACK_NINE, FRONT_NINE
from services.mistral_ocr_service import MistralOCRService, align_rows_to_header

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
    nine_holes_played: bool = False
    player_choices: int = 0
    several_players: bool = False
    unread_holes: List[int] = Field(default_factory=list)
    name_not_found: bool = False
    markdown: str = ""
    extraction_mode: str = "positional"


_INT_RE = re.compile(r"(?<!\d)-?\d{1,4}(?!\d)")
_ROMAN_RE = re.compile(r"^(?:i|ii|iii|iv|v|vi|vii|viii|ix|x)$", re.IGNORECASE)
_HANDICAP_RE = re.compile(r"\b(handicap|hdcp|hcp|h\.c\.p)\b", re.IGNORECASE)
_NAME_RE = re.compile(r"\bmy name is\s+([a-z0-9][a-z0-9 '.\-]{0,40})\b", re.IGNORECASE)
_ROW_NAME_RE = re.compile(r"\b(?:scan|read|use)\s+([a-z0-9][a-z0-9 '\-]{1,40})\s+row\b", re.IGNORECASE)
_TO_PAR_TOKEN_RE = re.compile(r"[+\-−]?\d+|[①②③④⑤⑥⑦⑧⑨❶❷❸❹❺❻❼❽❾➀➁➂➃➄➅➆➇➈⓿⓪]|[eE]")
_NAME_ON_ROW_RE = re.compile(r"name on (shots?(?: to green)?|putts?|score)\s+row", re.IGNORECASE)
_SIMPLE_ROW_ORDER_RE = re.compile(r"row order:\s*([a-z ,]+?)(?:\.|$)", re.IGNORECASE)
_NINE_HOLES_PLAYED_RE = re.compile(
    r"\b(?:(?:9|nine)[ -]holes? played|played (?:9|nine) holes?|(?:9|nine)[ -]hole round)\b", re.IGNORECASE
)
_CHOSEN_PLAYER_RE = re.compile(r"\bi am player (\d{1,2})\b", re.IGNORECASE)
_STAT_ROW_LIMITS = {"putts": 6, "shots": 10}
_MIN_HOLES_ADDING_UP = 3
_STAT_ROW_WORDS = {
    "putt": "putts", "putts": "putts", "shot": "shots", "shots": "shots", "gir": "gir", "fir": "fairways",
    "fairway": "fairways", "fairways": "fairways", "fw": "fairways", "points": "points", "pts": "points",
    "stableford": "points", "net": "net",
}

_CIRCLED_TO_DIGIT = {
    "①": "1", "②": "2", "③": "3", "④": "4", "⑤": "5",
    "⑥": "6", "⑦": "7", "⑧": "8", "⑨": "9",
    "❶": "1", "❷": "2", "❸": "3", "❹": "4", "❺": "5",
    "❻": "6", "❼": "7", "❽": "8", "❾": "9",
    "➀": "1", "➁": "2", "➂": "3", "➃": "4", "➄": "5",
    "➅": "6", "➆": "7", "➇": "8", "➈": "9",
    "⓪": "0", "⓿": "0",
}


def _tokenize_nameish(value: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", (value or "").lower())


def _name_matches_tokens(candidate_text: str, preferred_name: str) -> bool:
    candidate_tokens = _tokenize_nameish(candidate_text)
    preferred_tokens = _tokenize_nameish(preferred_name)
    if not candidate_tokens or not preferred_tokens:
        return False

    # Single-letter names match an isolated token, or two chars when OCR reads the cell border as a stroke ("lD").
    if len(preferred_tokens) == 1 and len(preferred_tokens[0]) == 1:
        letter = preferred_tokens[0]
        return any(
            token == letter or (len(token) == 2 and token[0] in "il1" and token[1] == letter)
            for token in candidate_tokens
        )

    width = len(preferred_tokens)
    return any(
        candidate_tokens[i:i + width] == preferred_tokens
        for i in range(len(candidate_tokens) - width + 1)
    )


def _first_data_col(col_map: Dict[int, int]) -> int:
    return min(col_map.values()) if col_map else 1


def _label_cells(cells: List[str], col_map: Dict[int, int]) -> List[str]:
    return cells[: _first_data_col(col_map)]


def _row_matches_name(cells: List[str], col_map: Dict[int, int], name: str) -> bool:
    return any(_name_matches_tokens(cell, name) for cell in _label_cells(cells, col_map))


def _label_has_name_text(cells: List[str], col_map: Dict[int, int]) -> bool:
    return any(any(ch.isalpha() for ch in cell) for cell in _label_cells(cells, col_map))


def _stat_of_row(cells: List[str], col_map: Dict[int, int]) -> Optional[str]:
    words = _tokenize_nameish(" ".join(_label_cells(cells, col_map)))
    return next((_STAT_ROW_WORDS[word] for word in words if word in _STAT_ROW_WORDS), None)


def _labels_a_golfer(cells: List[str], col_map: Dict[int, int]) -> bool:
    return _label_has_name_text(cells, col_map) and _stat_of_row(cells, col_map) is None


def _par_row_evidence(cells: List[str], col_map: Dict[int, int]) -> Optional[str]:
    values = _extract_values_by_col_map(cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=10))
    if len(values) < HOLES_PER_NINE or any(v is None or not 3 <= v <= 6 for v in values.values()):
        return None
    holes = sorted(values)
    nines = [holes[i:i + 9] for i in range(0, len(holes), 9)]
    if any(len(nine) != HOLES_PER_NINE for nine in nines):
        return None
    checked_subtotals = 0
    for nine in nines:
        total = sum(values[h] for h in nine)
        if not 27 <= total <= 45:
            return None
        next_col = col_map[nine[-1]] + 1
        if next_col < len(cells):
            subtotal = _parse_int_cell(cells[next_col], max_abs=99)
            if subtotal is not None:
                if subtotal != total:
                    return None
                checked_subtotals += 1
    if len(holes) == HOLES_PER_ROUND and not 60 <= sum(values.values()) <= 80:
        return None
    if checked_subtotals == 0:
        return None
    return f"values 3-6 with {checked_subtotals} matching subtotal(s)"


def _is_candidate_row(
    cells: List[str], col_map: Dict[int, int], *, to_par: bool, missing_allowed: int = 2, needs_high_index: bool = False
) -> bool:
    if max(col_map.values()) >= len(cells):
        return False
    if _identify_row_label(cells, _first_data_col(col_map)) in {"separator", "hole", "par", "handicap", "tee"}:
        return False
    if _looks_like_handicap_values(cells, col_map, needs_high_index=needs_high_index) or (
        to_par and _par_row_evidence(cells, col_map)
    ):
        return False
    values = _extract_values_by_col_map(cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=18))
    if all(values[hole] == hole for hole in col_map):
        return False
    values = _extract_values_by_col_map(cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=15))
    return sum(v is not None for v in values.values()) >= len(col_map) - missing_allowed


def _candidate_rows(
    raw_lines: List[str], col_map: Dict[int, int], row_hints: dict
) -> List[Tuple[int, List[str]]]:
    to_par = bool(row_hints.get("score_to_par"))
    unplayed = len(col_map) - min(len(col_map), HOLES_PER_NINE) if row_hints.get("nine_holes_played") else 0
    out: List[Tuple[int, List[str]]] = []
    for idx, line in enumerate(raw_lines):
        cells = _split_pipe_row(line)
        if cells and _is_candidate_row(cells, col_map, to_par=to_par, missing_allowed=2 + unplayed):
            out.append((idx, cells))
    return out


def _player_blocks(
    candidates: List[Tuple[int, List[str]]],
    raw_lines: List[str],
    row_hints: dict,
) -> List[List[Tuple[int, List[str]]]]:
    pipe_indexes = [i for i, line in enumerate(raw_lines) if _split_pipe_row(line)]
    position = {idx: n for n, idx in enumerate(pipe_indexes)}
    runs: List[List[Tuple[int, List[str]]]] = []
    for idx, cells in candidates:
        if runs and position[idx] == position[runs[-1][-1][0]] + 1:
            runs[-1].append((idx, cells))
        else:
            runs.append([(idx, cells)])
    size = len(row_hints.get("row_order") or []) or 1
    blocks: List[List[Tuple[int, List[str]]]] = []
    for run in runs:
        if len(run) > size:
            blocks.extend(run[i:i + size] for i in range(0, len(run), size))
        else:
            blocks.append(run)
    return blocks


def _name_row_of_block(
    block: List[Tuple[int, List[str]]], row_hints: dict, diagnostics: List[str], *, use: str, which: str
) -> Optional[int]:
    row_order = row_hints.get("row_order") or []
    name_on_row = row_hints.get("name_on_row")
    position = row_order.index(name_on_row) if name_on_row in row_order else 0
    if position >= len(block):
        diagnostics.append(f"{use} refused: {which} has {len(block)} row(s), layout needs {position + 1}")
        return None
    diagnostics.append(f"{use}: used {which} ({len(block)} rows) at line {block[position][0]}")
    return block[position][0]


def _unlabeled_player_anchor(
    blocks: List[List[Tuple[int, List[str]]]],
    col_map: Dict[int, int],
    row_hints: dict,
    diagnostics: List[str],
) -> Optional[int]:
    unlabeled = [b for b in blocks if not any(_label_has_name_text(cells, col_map) for _, cells in b)]
    if len(unlabeled) != 1:
        diagnostics.append(
            f"missing-name fallback refused: {len(unlabeled)} unlabeled player block(s) among {len(blocks)}"
        )
        return None
    return _name_row_of_block(
        unlabeled[0], row_hints, diagnostics, use="missing-name fallback", which="the only unlabeled player block"
    )


PlayerLayout = Tuple[int, int]


def _player_rows(
    raw_lines: List[str], col_map: Dict[int, int], row_hints: dict, diagnostics: List[str]
) -> Optional[List[Tuple[int, List[str]]]]:
    to_par = bool(row_hints.get("score_to_par"))
    played = min(len(col_map), HOLES_PER_NINE) if row_hints.get("nine_holes_played") else len(col_map)
    row_order = row_hints.get("row_order") or []
    counted: List[Tuple[int, List[str]]] = []
    too_sparse: List[int] = []
    partly_scored: List[int] = []
    hole_rows: List[int] = []
    for idx, line in enumerate(raw_lines):
        cells = _split_pipe_row(line)
        if not cells:
            continue
        if _identify_row_label(cells, _first_data_col(col_map)) == "hole":
            hole_rows.append(idx)
        if not _is_candidate_row(
            cells, col_map, to_par=to_par, missing_allowed=len(col_map) - 1, needs_high_index=True
        ):
            if _is_blank_golfer_row(cells, col_map):
                too_sparse.append(idx)
            continue
        stat = _stat_of_row(cells, col_map)
        if _looks_like_handicap_values(cells, col_map, complete=False, needs_high_index=True) or (
            stat and stat not in row_order
        ):
            continue
        values = _extract_values_by_col_map(cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=15))
        if 2 * sum(v is not None for v in values.values()) >= played:
            counted.append((idx, cells))
        elif not _has_yardage_values(cells, col_map):
            too_sparse.append(idx)
            partly_scored.append(idx)
    first = counted[0][0] if counted else -1
    header = max((idx for idx in hole_rows if idx < first), default=-1)
    among_players = [
        idx for idx in too_sparse
        if counted and idx < counted[-1][0] and (idx > first or (idx in partly_scored and idx > header >= 0))
    ]
    if among_players:
        diagnostics.append(f"players not numbered: the row at line {among_players[0]} is too sparse to count as one")
        return None
    return counted


def _is_blank_golfer_row(cells: List[str], col_map: Dict[int, int]) -> bool:
    values = _extract_values_by_col_map(cells, col_map, parse_fn=_parse_int_cell)
    return (
        _labels_a_golfer(cells, col_map)
        and _identify_row_label(cells, _first_data_col(col_map)) == "score_candidate"
        and all(value is None for value in values.values())
    )


def _has_yardage_values(cells: List[str], col_map: Dict[int, int]) -> bool:
    values = _extract_values_by_col_map(cells, col_map, parse_fn=_parse_int_cell)
    return any(value is not None and value > 15 for value in values.values())


def _named_rows(rows: List[Tuple[int, List[str]]], col_map: Dict[int, int]) -> List[int]:
    return [n for n, (_, cells) in enumerate(rows) if _labels_a_golfer(cells, col_map)]


def _layout_fits(
    rows: List[Tuple[int, List[str]]], col_map: Dict[int, int], row_hints: dict, layout: PlayerLayout
) -> bool:
    size, name_at = layout
    row_order = row_hints.get("row_order") or []
    expected = {n: name_at for n in _named_rows(rows, col_map)} | {
        n: row_order.index(stat) for n, (_, cells) in enumerate(rows) if (stat := _stat_of_row(cells, col_map))
    }
    return all(n % size == at for n, at in expected.items())


def _reads_as_stat(cells: List[str], col_map: Dict[int, int], stat: str) -> bool:
    numbers = _extract_values_by_col_map(cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=15))
    in_range = _extract_values_by_col_map(
        cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=_STAT_ROW_LIMITS[stat])
    )
    present = [hole for hole, value in numbers.items() if value is not None]
    return 2 * sum(in_range[hole] is not None for hole in present) >= len(present)


def _stat_rows_read(
    rows: List[Tuple[int, List[str]]], col_map: Dict[int, int], row_hints: dict, layout: PlayerLayout
) -> bool:
    size, name_at = layout
    row_order = row_hints.get("row_order") or []
    name_on_row = row_hints.get("name_on_row")
    name_pos = row_order.index(name_on_row) if name_on_row in row_order else 0
    for start in range(0, len(rows), size):
        for stat in _STAT_ROW_LIMITS:
            if stat not in row_order:
                continue
            at = start + name_at + row_order.index(stat) - name_pos
            if start <= at < min(start + size, len(rows)) and not _reads_as_stat(rows[at][1], col_map, stat):
                return False
    return True


def _player_layout(
    rows: List[Tuple[int, List[str]]], col_map: Dict[int, int], row_hints: dict
) -> Optional[PlayerLayout]:
    named = _named_rows(rows, col_map)
    if len(named) >= 2:
        size = named[1] - named[0]
        if (
            all(later - earlier == size for earlier, later in pairwise(named))
            and named[0] < size
            and len(rows) == named[-1] + size - named[0]
            and _layout_fits(rows, col_map, row_hints, (size, named[0]))
        ):
            return size, named[0]
    row_order = row_hints.get("row_order") or []
    size = len(row_order) or 1
    name_on_row = row_hints.get("name_on_row")
    name_at = row_order.index(name_on_row) if name_on_row in row_order else 0
    layout = (
        (len(rows), named[0] if named else min(name_at, len(rows) - 1))
        if len(rows) <= size and len(named) <= 1
        else (size, name_at)
    )
    if not _layout_fits(rows, col_map, row_hints, layout):
        return None
    if _stat_rows_read(rows, col_map, row_hints, layout):
        return layout
    one_row_each = (1, 0)
    return one_row_each if _layout_fits(rows, col_map, row_hints, one_row_each) else None


def _card_players(
    halves: List[Tuple[List[str], Dict[int, int]]], row_hints: dict, diagnostics: List[str]
) -> Optional[List[List[Optional[int]]]]:
    layout: Optional[PlayerLayout] = None
    anchors_by_half: List[List[int]] = []
    for lines, col_map in halves:
        rows = _player_rows(lines, col_map, row_hints, diagnostics)
        if rows is None:
            return None
        if rows and layout and not (
            _layout_fits(rows, col_map, row_hints, layout) and _stat_rows_read(rows, col_map, row_hints, layout)
        ):
            diagnostics.append("players not numbered: the tables lay out their players' rows differently")
            return None
        layout = layout or (_player_layout(rows, col_map, row_hints) if rows else None)
        if rows and (layout is None or len(rows) % layout[0]):
            diagnostics.append(f"players not numbered: {len(rows)} player row(s) do not split into players")
            return None
        anchors_by_half.append(
            [rows[start + layout[1]][0] for start in range(0, len(rows), layout[0])] if layout and rows else []
        )
    counts = {len(anchors) for anchors in anchors_by_half if anchors or not row_hints.get("nine_holes_played")}
    if len(counts) > 1:
        diagnostics.append(f"players not numbered: the tables hold {sorted(counts)} players")
        return None
    players = max(counts, default=0)
    return [[anchors[n] if anchors else None for anchors in anchors_by_half] for n in range(players)]


def _name_on_card(halves: List[Tuple[List[str], Dict[int, int]]], name: str) -> bool:
    return any(
        _row_matches_name(_split_pipe_row(line) or [line], col_map, name) for lines, col_map in halves for line in lines
    )


def _golfers_on_card(text: str, halves: List[Tuple[List[str], Dict[int, int]]], row_hints: dict) -> bool:
    if halves:
        return _card_players(halves, row_hints, []) != []
    lines = _normalize_lines(text)
    return _extract_score_row(lines, None, _extract_tee_rows(lines), _extract_handicap_row(lines)[0])[0] is not None


def _named_anchors(lines: List[str], col_map: Dict[int, int], name: str) -> List[int]:
    rows = [(idx, cells) for idx, line in enumerate(lines) if len(cells := _split_pipe_row(line)) >= 2]
    named = [(idx, cells) for idx, cells in rows if _row_matches_name(cells, col_map, name)]
    scored = [
        idx for idx, cells in named
        if any(v is not None for v in _extract_values_by_col_map(cells, col_map, parse_fn=_parse_int_cell).values())
    ]
    return scored or [idx for idx, _ in named]


def _golfer_anchors(
    halves: List[Tuple[List[str], Dict[int, int]]], name: Optional[str], chosen: Optional[int], row_hints: dict
) -> Optional[List[Optional[int]]]:
    if name:
        named = [_named_anchors(lines, col_map, name) for lines, col_map in halves]
        return None if any(len(rows) > 1 for rows in named) else [next(iter(rows), None) for rows in named]
    players = _card_players(halves, row_hints, []) or []
    if chosen is None:
        return players[0] if len(players) == 1 else None
    return players[chosen - 1] if 1 <= chosen <= len(players) else None


def _score_cells(cells: List[str], col_map: Dict[int, int], row_hints: dict) -> Tuple[Dict[int, Optional[int]], bool]:
    values = _extract_values_by_col_map(cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=15))
    to_par = bool(row_hints.get("score_to_par")) or any(v is not None and v <= 0 for v in values.values())
    return (_extract_values_by_col_map(cells, col_map, parse_fn=_parse_to_par_cell) if to_par else values), to_par


def _golfer_block(
    lines: List[str], col_map: Dict[int, int], anchor: int, row_hints: dict
) -> Optional[Dict[str, List[str]]]:
    row_order, name_on_row = row_hints["row_order"], row_hints["name_on_row"]
    if name_on_row not in row_order or "score" not in row_order:
        return {"score": _split_pipe_row(lines[anchor])}
    rows = [(idx, cells) for idx, line in enumerate(lines) if len(cells := _split_pipe_row(line)) >= 2]
    start = next(n for n, (idx, _) in enumerate(rows) if idx == anchor) - row_order.index(name_on_row)
    block = rows[start:start + len(row_order)] if start >= 0 else []
    if len(block) < len(row_order) or any(
        idx != anchor and (
            _labels_a_golfer(cells, col_map)
            or _identify_row_label(cells, _first_data_col(col_map)) != "score_candidate"
        )
        for idx, cells in block
    ):
        return {"score": _split_pipe_row(lines[anchor])} if name_on_row == "score" else None
    return dict(zip(row_order, (cells for _, cells in block)))


def _holes_adding_up(
    block: Dict[str, List[str]], lines: List[str], col_map: Dict[int, int], row_hints: dict
) -> List[bool]:
    if not {"shots", "putts"} <= set(block):
        return []
    scores, to_par = _score_cells(block["score"], col_map, row_hints)
    par_row = next((
        cells for line in lines
        if (cells := _split_pipe_row(line)) and _identify_row_label(cells, _first_data_col(col_map)) == "par"
    ), [])
    pars, shots, putts = (
        _extract_values_by_col_map(cells, col_map, parse_fn=_parse_int_cell)
        for cells in (par_row, block["shots"], block["putts"])
    )
    return [
        score + (pars[hole] or 0 if to_par else 0) == (shots[hole] or 0) + (putts[hole] or 0)
        for hole, score in scores.items() if score is not None
    ]


def _score_cells_in_place(
    lines: List[str], col_map: Dict[int, int], anchor: int, row_hints: dict
) -> Optional[Dict[int, Optional[int]]]:
    block = _golfer_block(lines, col_map, anchor, row_hints)
    if block is None or max(col_map.values()) >= len(block["score"]):
        return None
    adding_up = _holes_adding_up(block, lines, col_map, row_hints)
    named_on_score = row_hints["name_on_row"] in (None, "score") or len(block) == 1
    if not named_on_score and (sum(adding_up) < _MIN_HOLES_ADDING_UP or 2 * sum(adding_up) <= len(adding_up)):
        return None
    scores, _ = _score_cells(block["score"], col_map, row_hints)
    unread = [hole for hole, score in scores.items() if score is None]
    under_unread = [_parse_int_cell(block["score"][col_map[hole]]) for hole in unread]
    total_slid_in = any(value is not None and abs(value) > 15 for value in under_unread)
    row_may_have_slid = any(
        nine[-1] in unread and any(scores.get(hole) is not None for hole in nine) for nine in (FRONT_NINE, BACK_NINE)
    )
    if total_slid_in or (row_may_have_slid and not (adding_up and all(adding_up))):
        return None
    return scores


def _unread_holes(
    halves: List[Tuple[List[str], Dict[int, int]]], name: Optional[str], chosen: Optional[int], row_hints: dict
) -> List[int]:
    values: Dict[int, Optional[int]] = {}
    for (lines, col_map), anchor in zip(halves, _golfer_anchors(halves, name, chosen, row_hints) or []):
        if anchor is None:
            continue
        scores = _score_cells_in_place(lines, col_map, anchor, row_hints)
        if scores is None:
            return []
        values |= scores
    if row_hints["nine_holes_played"]:
        front, back = (sum(values.get(hole) is not None for hole in nine) for nine in (FRONT_NINE, BACK_NINE))
        if front == back:
            return []
        values = {hole: values[hole] for hole in (FRONT_NINE if front > back else BACK_NINE) if hole in values}
    unread = [hole for hole, value in values.items() if value is None]
    return sorted(unread) if len(unread) < len(values) else []


def as_chosen_player(user_context: Optional[str], player: int) -> str:
    return f"{user_context or ''}. I am player {player}"


def parse_mistral_scorecard_rows(
    markdown_text: str,
    *,
    user_context: Optional[str] = None,
) -> ParsedScorecardRows:
    parsed = _parse_rows(markdown_text, user_context=user_context)
    parsed.nine_holes_played = _extract_row_hints(user_context)["nine_holes_played"]
    return parsed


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
    sections = _split_sections(raw_lines)
    nine_holes_played = bool(row_hints_2d.get("nine_holes_played"))
    single_map = None if sections else _find_hole_column_map(raw_lines, nine_holes_played=nine_holes_played)
    halves = [(lines, col_map) for lines, col_map, _ in sections] if sections else (
        [(raw_lines, single_map)] if single_map else []
    )
    minimums = [4, max(4, len(sections[1][1]) - 2)] if sections else [9]

    def _no_player_read() -> ParsedScorecardRows:
        return _finish(ParsedScorecardRows(
            player_choices=player_choices,
            several_players=several_players,
            warnings=["Could not read the chosen player's row" if chosen_player else "Choose which player you are"],
        ))

    def _count_players() -> None:
        nonlocal player_choices, several_players
        players = _card_players(halves, row_hints_2d, diag)
        several_players = players is None or len(players) > 1
        player_choices = len(players) if players and len(players) > 1 else 0

    def _read_chosen() -> Optional[ParsedScorecardRows]:
        players = _card_players(halves, row_hints_2d, diag)
        if players is None or not 1 <= (chosen_player or 0) <= len(players):
            diag.append(f"chosen player {chosen_player} refused: the card numbers {len(players or [])} player(s)")
            return None
        reads: List[ParsedScorecardRows] = []
        for (lines, col_map), anchor, min_scores in zip(halves, players[(chosen_player or 0) - 1], minimums):
            if anchor is None:
                continue
            read, _ = _extract_2d_from_raw_lines(
                lines, col_map, None, row_hints_2d, min_scores=min_scores,
                forced_anchor_line_idx=anchor, exact_anchor=True, diagnostics=diag,
            )
            if read is None:
                return None
            reads.append(read)
        return _merge_parsed_halves(*reads) if len(reads) == 2 else reads[0]

    def _finish(result: ParsedScorecardRows) -> ParsedScorecardRows:
        result.markdown = text
        result.diagnostics = diag + [d for d in result.diagnostics if d not in diag]
        _apply_field_suppression(result, row_hints_2d)
        return _with_what_went_wrong(result)

    def _with_what_went_wrong(result: ParsedScorecardRows) -> ParsedScorecardRows:
        if player_choices or any(value is not None for value in result.score_row):
            return result
        if player_name_2d and not _name_on_card(halves or [(raw_lines, {})], player_name_2d):
            result.name_not_found = _golfers_on_card(text, halves, row_hints_2d)
        else:
            result.unread_holes = _unread_holes(halves, player_name_2d, chosen_player, row_hints_2d)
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
            blocks = _player_blocks(_candidate_rows(lines, col_map, row_hints_2d), lines, row_hints_2d)
            fallback = _unlabeled_player_anchor(blocks, col_map, row_hints_2d, diag)
            if fallback is not None:
                result, anchor_idx = _extract_2d_from_raw_lines(
                    lines, col_map, player_name_2d, row_hints_2d, min_scores=min_scores,
                    forced_anchor_line_idx=fallback, exact_anchor=True, diagnostics=diag,
                )
                if result is not None:
                    result.player_row_found = False
        return result, anchor_idx

    if chosen_player:
        chosen = _read_chosen()
        return _finish(chosen) if chosen is not None else _no_player_read()
    if not player_name_2d:
        _count_players()
        if several_players:
            diag.append(f"no name and several players ({player_choices or 'not numbered'}): the golfer chooses")
            return _no_player_read()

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
            paired = _paired_back_anchor(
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
            if row_hints_2d.get("nine_holes_played"):
                diag.append("nine holes played: keeping the front nine alone")
                return _finish(front_result)
            diag.append("back nine could not be paired with the front nine")

        if front_result is None and row_hints_2d.get("nine_holes_played"):
            back_only, _ = _extract_half(back_lines, back_map, min_scores=4)
            if back_only is not None:
                diag.append("nine holes played: the back nine alone")
                return _finish(back_only)

        if player_name_2d and front_result is None:
            front_in_back, back_front_anchor = _extract_2d_from_raw_lines(
                back_lines, front_map, player_name_2d, row_hints_2d, min_scores=4,
                require_name_match=True, diagnostics=diag,
            )
            if front_in_back is not None and back_front_anchor >= 0:
                unlabeled = _find_unlabeled_section_col_map(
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
            name_found = front_result is not None and front_result.player_row_found
            if not name_found:
                _count_players()
            return _finish(ParsedScorecardRows(
                player_name=player_name_2d,
                player_row_found=name_found,
                player_choices=player_choices,
                several_players=several_players,
                warnings=["Player score row is incomplete across split tables"],
            ))

    col_map = single_map or _find_hole_column_map(raw_lines, nine_holes_played=nine_holes_played)
    if col_map is not None:
        result_2d, _ = _extract_half(raw_lines, col_map, min_scores=9)
        if result_2d is not None:
            return _finish(result_2d)
        if player_name_2d:
            named_row_present = any(
                (cells := _split_pipe_row(line)) and _row_matches_name(cells, col_map, player_name_2d)
                for line in raw_lines
            )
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


def _split_pipe_row(line: str) -> List[str]:
    s = line.strip()
    if "|" not in s:
        return []
    s = s.strip("|")
    return [c.strip() for c in s.split("|")]


def _find_col_map_in_lines(lines: List[str], *, min_holes: int = 9) -> Optional[Dict[int, int]]:
    for line in lines:
        cells = _split_pipe_row(line)
        if len(cells) < min_holes + 1:
            continue
        col_map: Dict[int, int] = {}
        for col_idx, cell in enumerate(cells):
            try:
                n = int(cell)
            except ValueError:
                continue
            if 1 <= n <= 18:
                col_map[n] = col_idx
        if len(col_map) < min_holes:
            continue
        sorted_holes = sorted(col_map.keys())
        if sorted_holes != list(range(sorted_holes[0], sorted_holes[0] + len(sorted_holes))):
            continue
        if any(col_map[sorted_holes[i + 1]] <= col_map[sorted_holes[i]] for i in range(len(sorted_holes) - 1)):
            continue
        return col_map
    return None


def _find_hole_column_map(raw_lines: List[str], *, nine_holes_played: bool = False) -> Optional[Dict[int, int]]:
    col_map = _find_col_map_in_lines(raw_lines)
    if col_map is None:
        return None
    if min(col_map.keys()) != 1 and not (nine_holes_played and min(col_map) == HOLES_PER_NINE + 1):
        return None
    return col_map


def _split_pipe_blocks(raw_lines: List[str]) -> List[List[str]]:
    blocks: List[List[str]] = []
    current: List[str] = []
    for line in raw_lines:
        if _split_pipe_row(line):
            current.append(line)
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def _looks_like_handicap_values(
    cells: List[str], col_map: Dict[int, int], *, complete: bool = True, needs_high_index: bool = False
) -> bool:
    values = _extract_values_by_col_map(cells, col_map, parse_fn=_parse_int_cell)
    nums = [value for value in values.values() if value is not None]
    return (
        bool(nums)
        and (len(nums) == len(col_map) or not complete)
        and len(set(nums)) == len(nums)
        and all(1 <= value <= 18 for value in nums)
        and any(value > (15 if needs_high_index else 9) for value in nums)
        and (not needs_high_index or sum(value > 10 for value in nums) > 1)
    )


def _split_sections(
    raw_lines: List[str],
) -> Optional[Tuple[Tuple[List[str], Dict[int, int], int], Tuple[List[str], Dict[int, int], int]]]:
    blocks = _split_pipe_blocks(raw_lines)
    front_at = back_at = None
    front_map = back_map = None
    for n, block in enumerate(blocks):
        for m, line in enumerate(block):
            col_map = _find_col_map_in_lines([line], min_holes=9)
            if col_map is None:
                continue
            holes = sorted(col_map)
            if holes[0] == 1 and holes[-1] <= 9 and front_at is None:
                front_at, front_map = (n, m), col_map
            elif holes[0] >= 10 and holes[-1] <= 18 and back_at is None:
                back_at, back_map = (n, m), col_map
    if front_at is None or back_at is None or front_map is None or back_map is None:
        return None
    if front_at[0] == back_at[0]:
        block = blocks[front_at[0]]
        cut = max(front_at[1], back_at[1])
        first, second = block[:cut], block[cut:]
        if front_at[1] < back_at[1]:
            front_blocks, back_blocks = [first], [second]
        else:
            front_blocks, back_blocks = [second], [first]
        rest = blocks[front_at[0] + 1:]
        headed = front_at[0]
    else:
        front_blocks, back_blocks = [blocks[front_at[0]]], [blocks[back_at[0]]]
        rest = [block for n, block in enumerate(blocks) if n not in (front_at[0], back_at[0])]
        headed = min(front_at[0], back_at[0])
    # Mistral splits rows into headerless blocks: IN+TOT subtotals vote back nine, OUT front, else the previous block.
    current = "front" if front_at[0] <= back_at[0] else "back"
    for n, block in enumerate(blocks):
        if n < headed or block not in rest:
            continue
        vote = _half_vote(block)
        if vote:
            current = vote
        (front_blocks if current == "front" else back_blocks).append(block)
    front_header = _header_cells(front_blocks, front_map)
    back_header = _header_cells(back_blocks, back_map)
    front_blocks = [_align_block(block, front_header) for block in front_blocks]
    back_blocks = [_align_block(block, back_header) for block in back_blocks]

    def _section(section_blocks: List[List[str]], col_map: Dict[int, int]) -> Tuple[List[str], Dict[int, int], int]:
        lines = [line for block in section_blocks for line in block]
        header = next(i for i, line in enumerate(lines) if _find_col_map_in_lines([line], min_holes=9) == col_map)
        return lines, col_map, header

    return _section(front_blocks, front_map), _section(back_blocks, back_map)


def _half_vote(block: List[str]) -> Optional[str]:
    front = back = 0
    for line in block:
        cells = _split_pipe_row(line)
        run = 0
        trailing = 0
        for cell in cells:
            value = _parse_int_cell(cell)
            if run < 9:
                run = run + 1 if value is not None else 0
            elif value is not None:
                trailing += 1
        if run >= 9:
            if trailing >= 2:
                back += 1
            elif trailing == 1:
                front += 1
    if front == back:
        return None
    return "front" if front > back else "back"


def _header_cells(blocks: List[List[str]], col_map: Dict[int, int]) -> Optional[List[str]]:
    for block in blocks:
        for line in block:
            if _find_col_map_in_lines([line], min_holes=9) == col_map:
                return _split_pipe_row(line)
    return None


def _align_block(block: List[str], header: Optional[List[str]]) -> List[str]:
    if header is None or any(_split_pipe_row(line) == header for line in block):
        return block
    rows = [_split_pipe_row(line) for line in block]
    aligned = align_rows_to_header(rows, header, None)
    return MistralOCRService.rows_to_markdown(aligned).splitlines() if aligned else block


def _paired_back_anchor(
    front_lines: List[str],
    front_map: Dict[int, int],
    front_anchor: int,
    back_lines: List[str],
    back_map: Dict[int, int],
    row_hints: dict,
    diagnostics: List[str],
) -> Optional[int]:
    front_rows = _candidate_rows(front_lines, front_map, row_hints)
    back_rows = _candidate_rows(back_lines, back_map, row_hints)
    ordinal = next((n for n, (idx, _) in enumerate(front_rows) if idx == front_anchor), None)
    if ordinal is None:
        diagnostics.append("front score row is not a complete player row; ordinal pairing skipped")
        return None
    if len(front_rows) != len(back_rows):
        diagnostics.append(
            f"split halves have {len(front_rows)} vs {len(back_rows)} player rows; ordinal pairing refused"
        )
        return None
    diagnostics.append(f"back nine row paired by ordinal {ordinal + 1} of {len(front_rows)}")
    return back_rows[ordinal][0]


def _find_unlabeled_section_col_map(
    lines: List[str],
    start_after_idx: int,
    *,
    start_hole: int = 10,
) -> Optional[Tuple[Dict[int, int], int]]:
    for i, line in enumerate(lines):
        if i <= start_after_idx:
            continue
        cells = _split_pipe_row(line)
        if len(cells) < HOLES_PER_NINE:
            continue
        try:
            int(cells[0].strip())
        except ValueError:
            continue
        try:
            par_vals = [int(cells[j].strip()) for j in range(HOLES_PER_NINE)]
        except (ValueError, IndexError):
            continue
        if all(3 <= v <= 6 for v in par_vals) and 25 <= sum(par_vals) <= 45:
            col_map = {start_hole + j: j for j in range(HOLES_PER_NINE)}
            return col_map, i
    return None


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


def _parse_int_cell(cell: str, *, max_abs: Optional[int] = None) -> Optional[int]:
    normalized = cell.replace("−", "-")
    for k, v in _CIRCLED_TO_DIGIT.items():
        normalized = normalized.replace(k, v)
    m = _INT_RE.search(normalized)
    if m is None:
        return None
    n = int(m.group())
    if max_abs is not None and abs(n) > max_abs:
        return None
    return n


def _parse_to_par_cell(cell: str) -> Optional[int]:
    normalized = cell.replace("−", "-")
    tokens = _TO_PAR_TOKEN_RE.findall(normalized)
    for tok in tokens:
        if tok in _CIRCLED_TO_DIGIT:
            digit = int(_CIRCLED_TO_DIGIT[tok])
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


def _extract_values_by_col_map(
    row_cells: List[str],
    col_map: Dict[int, int],
    *,
    parse_fn: Callable[[str], Optional[int]],
) -> Dict[int, Optional[int]]:
    result: Dict[int, Optional[int]] = {}
    for hole_num, col_idx in col_map.items():
        if col_idx >= len(row_cells):
            result[hole_num] = None
        else:
            result[hole_num] = parse_fn(row_cells[col_idx])
    return result


def _col_map_to_18_list(d: Dict[int, Optional[int]]) -> List[Optional[int]]:
    out: List[Optional[int]] = [None] * 18
    for hole_num, val in d.items():
        if 1 <= hole_num <= HOLES_PER_ROUND:
            out[hole_num - 1] = val
    return out


def _identify_row_label(cells: List[str], first_data_col: int = 1) -> str:
    if not cells:
        return "unknown"
    label = " ".join(cells[:max(1, first_data_col)]).lower().strip()
    if label and set(label).issubset({"-", ":", " "}):
        return "separator"
    if "hole" in label:
        return "hole"
    if "par" in label:
        return "par"
    if _HANDICAP_RE.search(label):
        return "handicap"
    if _ROMAN_RE.match(label) or label in {"blue", "white", "gold", "red", "black", "green", "combo"}:
        return "tee"
    return "score_candidate"


def _named_row_minimum(min_scores: int) -> int:
    return max(2, min_scores // 2)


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
    first_data_col = _first_data_col(col_map)

    classified: List[Tuple[str, List[str], int]] = []
    for i, line in enumerate(raw_lines):
        cells = _split_pipe_row(line)
        if len(cells) < 2:
            continue
        label = _identify_row_label(cells, first_data_col)
        classified.append((label, cells, i))

    for label, cells, _ in classified:
        if label == "par":
            d = _extract_values_by_col_map(cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=10))
            vals = _col_map_to_18_list(d)
            valid = [v for v in vals if v is not None and 3 <= v <= 6]
            if len(valid) >= (min_scores // 2 + 1):
                parsed.par_row = vals
            break
    if not parsed.par_row and row_hints.get("score_to_par"):
        for label, cells, raw_idx in classified:
            if label in ("separator", "hole", "handicap", "tee"):
                continue
            if preferred_name and _row_matches_name(cells, col_map, preferred_name):
                continue
            evidence = _par_row_evidence(cells, col_map)
            if evidence:
                parsed.par_row = _col_map_to_18_list(
                    _extract_values_by_col_map(cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=10))
                )
                diag.append(f"par row taken from line {raw_idx} by its values ({evidence}); label {cells[:first_data_col]!r}")
                break

    for label, cells, _ in classified:
        if label == "handicap":
            d = _extract_values_by_col_map(cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=18))
            parsed.handicap_row = _col_map_to_18_list(d)
            break

    for label, cells, _ in classified:
        if label in ("separator", "hole", "par", "handicap"):
            continue
        tee_label = cells[0].upper().strip()
        if not tee_label:
            continue
        d = _extract_values_by_col_map(cells, col_map, parse_fn=lambda c: _parse_int_cell(c))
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

    anchor_classified_idx: Optional[int] = None
    anchor_cells: Optional[List[str]] = None
    anchor_raw_line_idx: int = -1
    row_minimum = _named_row_minimum(min_scores) if exact_anchor else min_scores

    # OCR multi-line cells and differing row counts between front/back can shift rows by up to ±4.
    if forced_anchor_line_idx is not None and forced_anchor_line_idx >= 0:
        best_cls_i: Optional[int] = None
        best_count: int = 0
        window = (
            range(forced_anchor_line_idx, forced_anchor_line_idx + 1)
            if exact_anchor
            else range(max(0, forced_anchor_line_idx - 4), forced_anchor_line_idx + 5)
        )
        for cls_i, (label, cells, raw_idx) in enumerate(classified):
            if raw_idx not in window:
                continue
            if label in ("separator", "hole", "par", "handicap", "tee"):
                continue
            if "/" in cells[0]:
                continue
            d = _extract_values_by_col_map(cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=15))
            cnt = sum(1 for v in d.values() if v is not None)
            if cnt > best_count:
                best_count = cnt
                best_cls_i = cls_i
        if best_cls_i is not None and best_count >= row_minimum:
            anchor_classified_idx = best_cls_i
            anchor_cells = classified[best_cls_i][1]
            anchor_raw_line_idx = classified[best_cls_i][2]
        else:
            diag.append(
                f"no usable row at forced anchor line {forced_anchor_line_idx} "
                f"(best had {best_count} values, needed {row_minimum})"
            )
            if exact_anchor:
                return None, -1

    if anchor_cells is None:
        handicap_classified_idx = next(
            (i for i, (lbl, _, _) in enumerate(classified) if lbl == "handicap"), -1
        )

        if preferred_name:
            name_rows = 0
            for i, (_label, cells, raw_idx) in enumerate(classified):
                if not _row_matches_name(cells, col_map, preferred_name):
                    continue
                name_rows += 1
                d = _extract_values_by_col_map(
                    cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=15)
                )
                found = sum(1 for v in d.values() if v is not None)
                if found >= _named_row_minimum(min_scores):
                    anchor_classified_idx = i
                    anchor_cells = cells
                    parsed.player_row_found = True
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
                d = _extract_values_by_col_map(cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=15))
                if sum(1 for v in d.values() if v is not None) >= min_scores:
                    anchor_classified_idx = i
                    anchor_cells = cells
                    break

        if anchor_cells is not None and anchor_classified_idx is not None:
            anchor_raw_line_idx = classified[anchor_classified_idx][2]

    if anchor_cells is None:
        diag.append("no player score row found below the handicap row")
        return None, -1

    logger.info(
        "2D extract: anchor at classified_idx=%s raw_line=%s cells=%s",
        anchor_classified_idx, anchor_raw_line_idx, anchor_cells,
    )

    if row_hints.get("score_to_par"):
        score_parse_fn: Callable[[str], Optional[int]] = _parse_to_par_cell
        parsed.score_to_par_hint = True
    else:
        score_parse_fn = lambda c: _parse_int_cell(c, max_abs=15)

    score_dict = _extract_values_by_col_map(anchor_cells, col_map, parse_fn=score_parse_fn)

    raw_score_vals = list(score_dict.values())
    if not row_hints.get("score_to_par") and any(v is not None and v <= 0 for v in raw_score_vals):
        score_dict = _extract_values_by_col_map(anchor_cells, col_map, parse_fn=_parse_to_par_cell)
        parsed.score_to_par_hint = True

    parsed.score_row = _col_map_to_18_list(score_dict)

    name_on_row: Optional[str] = row_hints.get("name_on_row")
    row_order: List[str] = row_hints.get("row_order") or []

    logger.debug(
        "2D extract: row_order=%s name_on_row=%s anchor_is_score_offset=0",
        row_order, name_on_row,
    )

    def _classified_at_offset(offset: int) -> Optional[List[str]]:
        if anchor_classified_idx is None:
            return None
        idx = anchor_classified_idx + offset
        if 0 <= idx < len(classified):
            return classified[idx][1]
        return None

    if name_on_row and row_order and name_on_row in row_order:
        name_pos = row_order.index(name_on_row)

        def _offset_for(row_type: str) -> Optional[int]:
            return row_order.index(row_type) - name_pos if row_type in row_order else None

        score_offset = _offset_for("score")
        putts_offset = _offset_for("putts")
        shots_offset = _offset_for("shots")

        logger.debug(
            "2D extract: name_pos=%d score_offset=%s putts_offset=%s shots_offset=%s",
            name_pos, score_offset, putts_offset, shots_offset,
        )

        if score_offset is not None:
            score_cells = _classified_at_offset(score_offset)
            logger.debug("2D extract: score_offset=%d", score_offset)
            if score_cells is not None:
                if row_hints.get("score_to_par"):
                    sd = _extract_values_by_col_map(score_cells, col_map, parse_fn=_parse_to_par_cell)
                else:
                    sd = _extract_values_by_col_map(score_cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=15))
                raw_sd = list(sd.values())
                if not row_hints.get("score_to_par") and any(v is not None and v <= 0 for v in raw_sd):
                    sd = _extract_values_by_col_map(score_cells, col_map, parse_fn=_parse_to_par_cell)
                    parsed.score_to_par_hint = True
                parsed.score_row = _col_map_to_18_list(sd)

        if putts_offset is not None:
            putts_cells = _classified_at_offset(putts_offset)
            logger.debug("2D extract: putts_offset=%d", putts_offset)
            if putts_cells is not None:
                d = _extract_values_by_col_map(
                    putts_cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=_STAT_ROW_LIMITS["putts"])
                )
                parsed.putts_row = _col_map_to_18_list(d)
                logger.debug("2D extract: putts_values_detected=%d", sum(v is not None for v in parsed.putts_row))

        if shots_offset is not None:
            shots_cells = _classified_at_offset(shots_offset)
            logger.debug("2D extract: shots_offset=%d", shots_offset)
            if shots_cells is not None:
                d = _extract_values_by_col_map(
                    shots_cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=_STAT_ROW_LIMITS["shots"])
                )
                parsed.shots_to_green_row = _col_map_to_18_list(d)
                logger.debug("2D extract: shots_values_detected=%d", sum(v is not None for v in parsed.shots_to_green_row))

        parsed.sign_evidence_trusted = (
            putts_offset is not None
            and shots_offset is not None
            and sum(value is not None for value in parsed.putts_row) == len(col_map)
            and sum(value is not None for value in parsed.shots_to_green_row) == len(col_map)
        )

    else:
        logger.debug("2D extract: no row_order/name_on_row, using default putts scan")
        if anchor_classified_idx is not None:
            found_putts = False
            for label, cells, _ in classified[anchor_classified_idx + 1:anchor_classified_idx + 6]:
                if label in ("separator", "hole", "par", "handicap", "tee"):
                    continue
                d = _extract_values_by_col_map(
                    cells, col_map, parse_fn=lambda c: _parse_int_cell(c, max_abs=_STAT_ROW_LIMITS["putts"])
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

    score_count = sum(1 for v in parsed.score_row if v is not None)
    named_row_scores = min(len(col_map), HOLES_PER_NINE) if row_hints.get("nine_holes_played") else len(col_map)
    required_scores = named_row_scores if require_name_match and player_name else row_minimum
    if score_count < required_scores:
        diag.append(
            f"score row at line {anchor_raw_line_idx} has {score_count} of {required_scores} required hole values"
        )
        return None, -1

    if not parsed.sign_evidence_trusted:
        parsed.sign_evidence_trusted = _sign_evidence_is_consistent(parsed, len(col_map))

    logger.debug(
        "2D extract: final score=%s putts=%s shots=%s",
        [v for v in parsed.score_row if v is not None],
        [v for v in parsed.putts_row if v is not None],
        [v for v in parsed.shots_to_green_row if v is not None],
    )

    return parsed, anchor_raw_line_idx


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
        "nine_holes_played": bool(_NINE_HOLES_PLAYED_RE.search(ctx)),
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
    for k, v in _CIRCLED_TO_DIGIT.items():
        replaced = replaced.replace(k, v)
    nums = [int(x) for x in _INT_RE.findall(replaced)]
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
        if _HANDICAP_RE.search(line):
            nums = [n for n in _line_ints(line, max_abs=18) if 1 <= n <= 18]
            return i, nums
    return None, []


def _extract_tee_rows(lines: List[str]) -> List[Tuple[str, List[int]]]:
    rows: List[Tuple[str, List[int]]] = []
    for line in lines:
        lower = line.lower()
        if _HANDICAP_RE.search(lower) or "hole" in lower or "par" in lower:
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
            if not _name_matches_tokens(lines[i], preferred_name):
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
        for k, v in _CIRCLED_TO_DIGIT.items():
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
        if tok in _CIRCLED_TO_DIGIT:
            digit = int(_CIRCLED_TO_DIGIT[tok])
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

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import pairwise
from typing import Dict, List, Optional, Set, Tuple

from models.hole import HOLES_PER_NINE
from services.scorecard_table import (
    extract_values_by_col_map,
    first_data_column,
    identify_row_label,
    par_row_evidence,
    parse_int_cell,
    parse_to_par_cell,
    split_pipe_row,
)


_CELL_BORDER_MISREADS = "il1"
MAX_MOVED_CELLS = 2
STAT_ROW_LIMITS = {"putts": 6, "shots": 10}
_STAT_ROW_WORDS = {
    "putt": "putts", "putts": "putts", "shot": "shots", "shots": "shots", "gir": "gir", "fir": "fairways",
    "fairway": "fairways", "fairways": "fairways", "fw": "fairways", "points": "points", "pts": "points",
    "stableford": "points", "net": "net",
}
_ROW_LABEL_WORDS = {
    *_STAT_ROW_WORDS, "score", "scores", "strokes", "gross", "total", "to", "par", "green", "greens", "in", "regulation", "hit",
}

_PRINTED_LABELS = {"separator", "hole", "par", "handicap", "tee"}
_EMPTY_MARKS = " -–—._:"
_SHORTEST_YARDAGE = 100
_PRINTED_WORD = re.compile(r"[^\W\d_]{4,}")

PlayerLayout = Tuple[int, int]
Half = Tuple[List[str], Dict[int, int]]


def _tokenize_nameish(value: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", (value or "").lower())


def _is_letter_behind_cell_border(token: str, letter: str) -> bool:
    return len(token) == 2 and token[0] in _CELL_BORDER_MISREADS and token[1] == letter


def _matches_initial(tokens: List[str], letter: str) -> bool:
    return any(token == letter or _is_letter_behind_cell_border(token, letter) for token in tokens)


def name_matches_tokens(candidate_text: str, preferred_name: str) -> bool:
    candidate_tokens = _tokenize_nameish(candidate_text)
    preferred_tokens = _tokenize_nameish(preferred_name)
    if not candidate_tokens or not preferred_tokens:
        return False

    if len(preferred_tokens) == 1 and len(preferred_tokens[0]) == 1:
        return _matches_initial(candidate_tokens, preferred_tokens[0])

    width = len(preferred_tokens)
    return any(
        candidate_tokens[i:i + width] == preferred_tokens
        for i in range(len(candidate_tokens) - width + 1)
    )


def _label_cells(cells: List[str], col_map: Dict[int, int]) -> List[str]:
    return cells[: first_data_column(col_map)]


def row_matches_name(cells: List[str], col_map: Dict[int, int], name: str) -> bool:
    return any(name_matches_tokens(cell, name) for cell in _label_cells(cells, col_map))


def _label_has_name_text(cells: List[str], col_map: Dict[int, int]) -> bool:
    return any(any(ch.isalpha() for ch in cell) for cell in _label_cells(cells, col_map))



def _stat_of_row(cells: List[str], col_map: Dict[int, int]) -> Optional[str]:
    words = _tokenize_nameish(" ".join(_label_cells(cells, col_map)))
    return next((_STAT_ROW_WORDS[word] for word in words if word in _STAT_ROW_WORDS), None)



def labels_a_golfer(cells: List[str], col_map: Dict[int, int]) -> bool:
    return _label_has_name_text(cells, col_map) and _stat_of_row(cells, col_map) is None


def golfer_in_label(cells: List[str], col_map: Dict[int, int]) -> Set[str]:
    return set(re.findall(r"[^\W\d_]+", " ".join(_label_cells(cells, col_map)).lower())) - _ROW_LABEL_WORDS


def labels_another_golfer(cells: List[str], anchor: List[str], col_map: Dict[int, int], name: Optional[str]) -> bool:
    if name and row_matches_name(cells, col_map, name):
        return False
    return golfer_in_label(cells, col_map) not in (set(), golfer_in_label(anchor, col_map))


def _looks_like_handicap_values(cells: List[str], col_map: Dict[int, int]) -> bool:
    values = extract_values_by_col_map(cells, col_map, parse_fn=parse_int_cell)
    nums = [value for value in values.values() if value is not None]
    return (
        len(set(nums)) == len(nums)
        and all(1 <= value <= 18 for value in nums)
        and any(value > 15 for value in nums)
        and sum(value > 10 for value in nums) > 1
    )


def _is_candidate_row(cells: List[str], col_map: Dict[int, int], *, to_par: bool) -> bool:
    if max(col_map.values()) >= len(cells) + MAX_MOVED_CELLS:
        return False
    if identify_row_label(cells, first_data_column(col_map)) in _PRINTED_LABELS:
        return False
    if _looks_like_handicap_values(cells, col_map) or (to_par and par_row_evidence(cells, col_map)):
        return False
    values = extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=18))
    if all(values[hole] == hole for hole in col_map):
        return False
    values = extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=15))
    return any(v is not None for v in values.values())


def _player_blocks(
    candidates: List[Tuple[int, List[str]]],
    raw_lines: List[str],
    row_hints: dict,
) -> List[List[Tuple[int, List[str]]]]:
    pipe_indexes = [i for i, line in enumerate(raw_lines) if split_pipe_row(line)]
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



def unlabeled_player_anchor(
    raw_lines: List[str],
    col_map: Dict[int, int],
    row_hints: dict,
    diagnostics: List[str],
) -> Optional[int]:
    rows = _player_rows(raw_lines, col_map, row_hints, diagnostics)
    if rows is None:
        return None
    blocks = _player_blocks(rows, raw_lines, row_hints)
    size = len(row_hints.get("row_order") or []) or 1
    if any(len(block) != size for block in blocks):
        diagnostics.append(f"missing-name fallback refused: a player does not have {size} row(s)")
        return None
    unlabeled = [b for b in blocks if not any(_label_has_name_text(cells, col_map) for _, cells in b)]
    if len(unlabeled) != 1:
        diagnostics.append(
            f"missing-name fallback refused: {len(unlabeled)} unlabeled player block(s) among {len(blocks)}"
        )
        return None
    return _name_row_of_block(
        unlabeled[0], row_hints, diagnostics, use="missing-name fallback", which="the only unlabeled player block"
    )


@dataclass(frozen=True)
class _GolferLine:
    at: int
    cells: List[str]
    names: Set[str]
    written: bool


@dataclass(frozen=True)
class _Nine:
    lines: List[_GolferLine]
    labeled: List[_GolferLine]
    col_map: Dict[int, int]
    unlabeled_print: List[int]

    @property
    def written(self) -> List[_GolferLine]:
        return [line for line in self.lines if line.written]

    @property
    def places(self) -> List[bool]:
        filled = [line.written for line in self.lines]
        return filled[:len(filled) - filled[::-1].index(True)] if True in filled else []

    def scores(self, *, to_par: bool) -> List[Dict[int, Optional[int]]]:
        parse = parse_to_par_cell if to_par else parse_int_cell
        return [extract_values_by_col_map(line.cells, self.col_map, parse_fn=parse) for line in self.written]


@dataclass(frozen=True)
class SplitNines:
    front: _Nine
    back: _Nine
    uneven: bool = False
    in_order: bool = False

    @property
    def names_agree(self) -> bool:
        front, back = ([line.names for line in nine.written] for nine in (self.front, self.back))
        same_row = all(a <= b or b <= a for a, b in zip(front, back))
        return same_row and not any(a and a != b and a in back for a, b in zip(front, back))

    def across(self, at: int, name: Optional[str], *, to_front: bool = False) -> Optional[int]:
        here, there = (self.back, self.front) if to_front else (self.front, self.back)
        place = next((n for n, line in enumerate(here.written) if line.at == at), None)
        if not self.in_order or place is None:
            return None
        partner = there.written[place]
        named = [n for n, line in enumerate(there.written) if name and row_matches_name(line.cells, there.col_map, name)]
        if named:
            return partner.at if place in named else None
        if partner.names not in (set(), here.written[place].names):
            return None
        return partner.at if self.names_agree else None

    def only_golfer_without_a_name(self, at: int, name: str, *, on_front: bool) -> bool:
        there = self.back if on_front else self.front
        if not there.labeled or self.across(at, name, to_front=not on_front) is not None:
            return True
        return not there.written and all(row_matches_name(line.cells, there.col_map, name) for line in there.labeled)


def _is_printed_row(cells: List[str], col_map: Dict[int, int]) -> bool:
    if identify_row_label(cells, first_data_column(col_map)) in _PRINTED_LABELS:
        return True
    values = extract_values_by_col_map(cells, col_map, parse_fn=parse_int_cell)
    numbers = [value for value in values.values() if value is not None]
    return (
        2 * sum(value >= _SHORTEST_YARDAGE for value in numbers) > len(numbers)
        or all(values[hole] == hole for hole in col_map)
        or (len(numbers) >= len(col_map) - 2 and _looks_like_handicap_values(cells, col_map))
    )


def _is_written(cells: List[str], col_map: Dict[int, int]) -> bool:
    total = max(col_map.values()) + 1
    filled = [cells[col] for col in col_map.values() if col < len(cells) and cells[col].strip(_EMPTY_MARKS)]
    one_printed_word = len(filled) == 1 and _PRINTED_WORD.search(filled[0]) is not None
    values = extract_values_by_col_map(cells, col_map, parse_fn=parse_int_cell)
    numbers = [value for value in values.values() if value is not None]
    not_scores = 2 * sum(abs(value) > 15 for value in numbers) > len(numbers) or _looks_like_handicap_values(cells, col_map)
    return (bool(filled) and not one_printed_word and not not_scores) or (total < len(cells) and parse_int_cell(cells[total]) is not None)


def _printed_par_total(half: Half) -> Optional[int]:
    lines, col_map = half
    for cells in map(split_pipe_row, lines):
        if cells and identify_row_label(cells, first_data_column(col_map)) == "par":
            pars = extract_values_by_col_map(cells, col_map, parse_fn=parse_int_cell).values()
            return sum(par or 0 for par in pars)
    return None


def _par_row_without_a_label(half: Half, other: Half, *, to_par: bool) -> Tuple[Optional[int], bool]:
    lines, col_map = half
    other_total = _printed_par_total(other)
    if _printed_par_total(half) is not None or (other_total is None and not to_par):
        return None, True
    total_at = max(col_map.values()) + 1
    alike = [
        (idx, [*cells, ""]) for idx, cells in enumerate(map(split_pipe_row, lines))
        if cells and not _is_printed_row(cells, col_map) and par_row_evidence(cells, col_map)
    ]
    pars = alike if to_par else [
        (idx, cells) for idx, cells in alike
        if parse_int_cell(cells[total_at + 1]) == (parse_int_cell(cells[total_at]) or 0) + (other_total or 0)
    ]
    return pars[0][0] if len(pars) == 1 else None, len(pars) == 1 or not alike


def _is_unlabeled_handicap_row(line: str, col_map: Dict[int, int]) -> bool:
    cells = split_pipe_row(line)
    values = extract_values_by_col_map(cells, col_map, parse_fn=parse_int_cell).values()
    one_of_each = len({value for value in values if value is not None and 1 <= value <= 18}) == len(col_map)
    has_total = any(parse_int_cell(cell) is not None for cell in cells[max(col_map.values(), default=0) + 1:])
    return one_of_each and not has_total and not any(cell.strip(_EMPTY_MARKS) for cell in cells[:first_data_column(col_map)])


def _golfers_nine(half: Half, par_row: Optional[int]) -> _Nine:
    lines, col_map = half
    found: List[_GolferLine] = []
    labeled: List[_GolferLine] = []
    unlabeled_print = [idx for idx, line in enumerate(lines) if idx == par_row or _is_unlabeled_handicap_row(line, col_map)]
    for idx, line in enumerate(lines):
        cells = split_pipe_row(line)
        if not cells or idx in unlabeled_print or identify_row_label(cells, first_data_column(col_map)) == "par":
            continue
        if not _is_printed_row(cells, col_map):
            found.append(_GolferLine(idx, cells, golfer_in_label(cells, col_map), _is_written(cells, col_map)))
            labeled += [found[-1]] if found[-1].names else []
        elif not any(row.written for row in found):
            found = []
    return _Nine(found, labeled, col_map, unlabeled_print)


def line_up_nines(front: Half, back: Half, row_hints: dict, diagnostics: List[str]) -> SplitNines:
    to_par = bool(row_hints.get("score_to_par"))
    pars = [_par_row_without_a_label(*halves, to_par=to_par) for halves in ((front, back), (back, front))]
    nines = [_golfers_nine(half, par_row) for half, (par_row, _) in zip((front, back), pars)]
    if not all(clear for _, clear in pars):
        diagnostics.append("split halves not matched: a row without a label may be the par row or a golfer's")
        return SplitNines(*nines)
    counts = [len(nine.written) for nine in nines]
    if counts[0] != counts[1]:
        diagnostics.append(f"split halves have {counts[0]} vs {counts[1]} score rows")
        return SplitNines(*nines, uneven=True)
    in_order = nines[0].places == nines[1].places
    diagnostics.append(f"split halves have {counts[0]} score rows each, {'in' if in_order else 'not in'} the same places")
    return SplitNines(*nines, in_order=in_order)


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
        cells = split_pipe_row(line)
        if not cells:
            continue
        if identify_row_label(cells, first_data_column(col_map)) == "hole":
            hole_rows.append(idx)
        if not _is_candidate_row(cells, col_map, to_par=to_par):
            if _is_blank_golfer_row(cells, col_map):
                too_sparse.append(idx)
            continue
        stat = _stat_of_row(cells, col_map)
        if stat and stat not in row_order:
            continue
        values = extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=15))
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
    values = extract_values_by_col_map(cells, col_map, parse_fn=parse_int_cell)
    return (
        labels_a_golfer(cells, col_map)
        and identify_row_label(cells, first_data_column(col_map)) == "score_candidate"
        and all(value is None for value in values.values())
    )


def _has_yardage_values(cells: List[str], col_map: Dict[int, int]) -> bool:
    values = extract_values_by_col_map(cells, col_map, parse_fn=parse_int_cell)
    return any(value is not None and value > 15 for value in values.values())


def _named_rows(rows: List[Tuple[int, List[str]]], col_map: Dict[int, int]) -> List[int]:
    return [n for n, (_, cells) in enumerate(rows) if labels_a_golfer(cells, col_map)]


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
    numbers = extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=15))
    in_range = extract_values_by_col_map(
        cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=STAT_ROW_LIMITS[stat])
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
        for stat in STAT_ROW_LIMITS:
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


def _without_rows(half: Half, rows: List[int]) -> Half:
    lines, col_map = half
    return ["" if idx in rows else line for idx, line in enumerate(lines)], col_map


def card_players(
    halves: List[Tuple[List[str], Dict[int, int]]], row_hints: dict, diagnostics: List[str]
) -> Optional[List[List[Optional[int]]]]:
    if len(halves) == 2:
        nines = line_up_nines(*halves, row_hints, [])
        one_nine_is_enough = row_hints.get("nine_holes_played") and not (nines.front.written and nines.back.written)
        if not (nines.in_order and nines.names_agree) and not one_nine_is_enough:
            diagnostics.append("players not numbered: the nines do not line up")
            return None
        halves = [_without_rows(half, nine.unlabeled_print) for half, nine in zip(halves, (nines.front, nines.back))]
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

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from services.scorecard_hints import RowHints
from services.scorecard_table import (
    extract_values_by_col_map,
    first_data_column,
    identify_row_label,
    par_row_evidence,
    parse_int_cell,
    split_pipe_row,
)


_CELL_BORDER_MISREADS = "il1"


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


def _looks_like_handicap_values(cells: List[str], col_map: Dict[int, int]) -> bool:
    values = extract_values_by_col_map(cells, col_map, parse_fn=parse_int_cell)
    nums = [value for value in values.values() if value is not None]
    return (
        len(nums) == len(col_map)
        and len(set(nums)) == len(nums)
        and all(1 <= value <= 18 for value in nums)
        and any(value > 9 for value in nums)
    )


def _is_candidate_row(
    cells: List[str], col_map: Dict[int, int], *, to_par: bool, missing_allowed: int = 2
) -> bool:
    if max(col_map.values()) >= len(cells):
        return False
    if identify_row_label(cells, first_data_column(col_map)) in {"separator", "hole", "par", "handicap", "tee"}:
        return False
    if _looks_like_handicap_values(cells, col_map) or (to_par and par_row_evidence(cells, col_map)):
        return False
    values = extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=18))
    if all(values[hole] == hole for hole in col_map):
        return False
    values = extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=15))
    return sum(v is not None for v in values.values()) >= len(col_map) - missing_allowed


def _candidate_rows(
    raw_lines: List[str], col_map: Dict[int, int], row_hints: RowHints
) -> List[Tuple[int, List[str]]]:
    to_par = row_hints.score_to_par
    out: List[Tuple[int, List[str]]] = []
    for idx, line in enumerate(raw_lines):
        cells = split_pipe_row(line)
        if cells and _is_candidate_row(cells, col_map, to_par=to_par):
            out.append((idx, cells))
    return out


def _player_blocks(
    candidates: List[Tuple[int, List[str]]],
    raw_lines: List[str],
    row_hints: RowHints,
) -> List[List[Tuple[int, List[str]]]]:
    pipe_indexes = [i for i, line in enumerate(raw_lines) if split_pipe_row(line)]
    position = {idx: n for n, idx in enumerate(pipe_indexes)}
    runs: List[List[Tuple[int, List[str]]]] = []
    for idx, cells in candidates:
        if runs and position[idx] == position[runs[-1][-1][0]] + 1:
            runs[-1].append((idx, cells))
        else:
            runs.append([(idx, cells)])
    size = len(row_hints.row_order) or 1
    blocks: List[List[Tuple[int, List[str]]]] = []
    for run in runs:
        if len(run) > size:
            blocks.extend(run[i:i + size] for i in range(0, len(run), size))
        else:
            blocks.append(run)
    return blocks


def unlabeled_player_anchor(
    raw_lines: List[str],
    col_map: Dict[int, int],
    row_hints: RowHints,
    diagnostics: List[str],
) -> Optional[int]:
    blocks = _player_blocks(_candidate_rows(raw_lines, col_map, row_hints), raw_lines, row_hints)
    unlabeled = [b for b in blocks if not any(_label_has_name_text(cells, col_map) for _, cells in b)]
    if len(unlabeled) != 1:
        diagnostics.append(
            f"missing-name fallback refused: {len(unlabeled)} unlabeled player block(s) among {len(blocks)}"
        )
        return None
    block = unlabeled[0]
    row_order = row_hints.row_order
    name_on_row = row_hints.name_on_row
    position = row_order.index(name_on_row) if name_on_row in row_order else 0
    if position >= len(block):
        diagnostics.append(
            f"missing-name fallback refused: unlabeled block has {len(block)} row(s), layout needs {position + 1}"
        )
        return None
    diagnostics.append(
        f"missing-name fallback: used the only unlabeled player block ({len(block)} rows) at line {block[position][0]}"
    )
    return block[position][0]


def paired_back_anchor(
    front_lines: List[str],
    front_map: Dict[int, int],
    front_anchor: int,
    back_lines: List[str],
    back_map: Dict[int, int],
    row_hints: RowHints,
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

from __future__ import annotations

import re
from statistics import mode
from typing import Dict, List, Optional, Tuple

from models.hole import HOLES_PER_NINE, HOLES_PER_ROUND
from models.hole_layout import BACK_NINE
from services.mistral_ocr_service import MistralOCRService, align_rows_to_header
from services.scorecard_table import parse_int_cell, split_pipe_row

Section = Tuple[List[str], Dict[int, int], int]


def find_hole_column_map(raw_lines: List[str], *, nine_holes_played: bool = False) -> Optional[Dict[int, int]]:
    col_map = _find_col_map_in_lines(raw_lines)
    if col_map is None:
        return None
    if min(col_map.keys()) != 1 and not (nine_holes_played and min(col_map) == HOLES_PER_NINE + 1):
        return None
    return col_map


def printed_hole_count(markdown: str) -> Optional[int]:
    printed = {
        hole
        for line in markdown.splitlines()
        for hole in _find_col_map_in_lines([line], min_holes=HOLES_PER_NINE) or ()
    }
    return HOLES_PER_ROUND if printed >= set(range(1, HOLES_PER_ROUND + 1)) else None


def starts_at_hole_ten(markdown: str) -> bool:
    for line in markdown.splitlines():
        numbers = [int(number) for number in re.findall(r"\d+", line)]
        if [number for number in numbers if number in BACK_NINE] == list(BACK_NINE):
            return True
        if sum(number <= 15 for number in numbers) >= HOLES_PER_NINE and not re.search(r"handicap|hdcp|hcp", line.lower()):
            return False
    return False


def split_sections(raw_lines: List[str]) -> Optional[Tuple[Section, Section]]:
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
    current = "front" if front_at[0] <= back_at[0] else "back"
    for n, block in enumerate(blocks):
        if n < headed or block not in rest:
            continue
        half = _half_by_subtotal_columns(block)
        if half:
            current = half
        (front_blocks if current == "front" else back_blocks).append(block)
    front_header = header_cells(front_blocks, front_map)
    back_header = header_cells(back_blocks, back_map)
    front_blocks = [_align_block(block, front_header) for block in front_blocks]
    back_blocks = [_align_block(block, back_header) for block in back_blocks]

    def _section(section_blocks: List[List[str]], col_map: Dict[int, int]) -> Section:
        lines = [line for block in section_blocks for line in block]
        header = next(i for i, line in enumerate(lines) if _find_col_map_in_lines([line], min_holes=9) == col_map)
        return lines, col_map, header

    return _section(front_blocks, front_map), _section(back_blocks, back_map)


def find_unlabeled_section_col_map(
    lines: List[str],
    start_after_idx: int,
    *,
    start_hole: int = 10,
) -> Optional[Tuple[Dict[int, int], int]]:
    for i, line in enumerate(lines):
        if i <= start_after_idx:
            continue
        cells = split_pipe_row(line)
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


def _find_col_map_in_lines(lines: List[str], *, min_holes: int = 9) -> Optional[Dict[int, int]]:
    for line in lines:
        cells = split_pipe_row(line)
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


def _split_pipe_blocks(raw_lines: List[str]) -> List[List[str]]:
    blocks: List[List[str]] = []
    current: List[str] = []
    for line in raw_lines:
        if split_pipe_row(line):
            current.append(line)
        elif current:
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def _half_by_subtotal_columns(block: List[str]) -> Optional[str]:
    out_rows = in_and_tot_rows = 0
    rows = [split_pipe_row(line) for line in block]
    usual_width = mode(len(cells) for cells in rows)
    for cells in rows:
        subtotals = _subtotals_after_nine_holes(cells) if len(cells) == usual_width else None
        if subtotals is not None and subtotals >= 2:
            in_and_tot_rows += 1
        elif subtotals == 1:
            out_rows += 1
    if out_rows == in_and_tot_rows:
        return None
    return "front" if out_rows > in_and_tot_rows else "back"


def _subtotals_after_nine_holes(cells: List[str]) -> Optional[int]:
    run = 0
    subtotals = 0
    for cell in cells:
        value = parse_int_cell(cell)
        if run < HOLES_PER_NINE:
            run = run + 1 if value is not None else 0
        elif value is not None:
            subtotals += 1
    return subtotals if run >= HOLES_PER_NINE else None


def every_row_fits_its_header(lines: List[str], col_map: Dict[int, int]) -> bool:
    header = header_cells([lines], col_map)
    return header is not None and all(len(cells) in (0, len(header)) for cells in map(split_pipe_row, lines))


def header_cells(blocks: List[List[str]], col_map: Dict[int, int]) -> Optional[List[str]]:
    for block in blocks:
        for line in block:
            if _find_col_map_in_lines([line], min_holes=9) == col_map:
                return split_pipe_row(line)
    return None


def _align_block(block: List[str], header: Optional[List[str]]) -> List[str]:
    if header is None or any(split_pipe_row(line) == header for line in block):
        return block
    rows = [split_pipe_row(line) for line in block]
    aligned = align_rows_to_header(rows, header, None)
    return MistralOCRService.rows_to_markdown(aligned).splitlines() if aligned else block

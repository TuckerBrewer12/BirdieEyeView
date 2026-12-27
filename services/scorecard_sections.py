from __future__ import annotations

import re
from statistics import mode
from typing import Dict, List, Optional, Tuple

from models.hole import HOLES_PER_NINE, HOLES_PER_ROUND
from models.hole_layout import BACK_NINE, FRONT_NINE
from services.mistral_ocr_service import MistralOCRService, align_rows_to_header
from services.scorecard_table import first_data_column, identify_row_label, parse_int_cell, split_pipe_row

Section = Tuple[List[str], Dict[int, int]]

NEXT_PHOTO = "<!-- next photo -->"
_NOT_HOLE_LABELS = {"par", "handicap", "tee"}


def find_hole_column_map(raw_lines: List[str], *, nine_holes_played: bool = False) -> Optional[Dict[int, int]]:
    col_map = _find_col_map_in_lines(raw_lines)
    if col_map is None:
        return None
    if min(col_map.keys()) != 1 and not (nine_holes_played and min(col_map) == HOLES_PER_NINE + 1):
        return None
    return col_map


def printed_nines(lines: List[str]) -> Dict[int, Section]:
    blocks = _split_pipe_blocks(lines)
    sections = {nine[0]: _section_of_nine(blocks, nine) for nine in (FRONT_NINE, BACK_NINE)}
    return {first_hole: section for first_hole, section in sections.items() if section}


def _section_of_nine(blocks: List[List[str]], nine: Tuple[int, ...]) -> Optional[Section]:
    for n, block in enumerate(blocks):
        for line in block:
            printed = _printed_holes(line)
            if set(nine) <= set(printed):
                header = split_pipe_row(line)
                other_holes = [col for hole, col in printed.items() if hole not in nine]
                aligned = [row for block in blocks[n:] for row in _align_block(block, header)]
                rows = [_without_columns(row, other_holes, len(header)) for row in aligned]
                return rows, {hole: printed[hole] for hole in nine}
    return None


def _printed_holes(line: str) -> Dict[int, int]:
    col_map = _find_col_map_in_lines([line])
    if col_map is None or identify_row_label(split_pipe_row(line), first_data_column(col_map)) in _NOT_HOLE_LABELS:
        return {}
    return col_map


def _without_columns(line: str, columns: List[int], width: int) -> str:
    cells = split_pipe_row(line)
    if not columns or len(cells) != width:
        return line
    return MistralOCRService.rows_to_markdown([["" if col in columns else cell for col, cell in enumerate(cells)]])


def _sections_by_photo(raw_lines: List[str]) -> Optional[Tuple[Section, Section]]:
    at = raw_lines.index(NEXT_PHOTO)
    front = printed_nines(raw_lines[:at]).get(FRONT_NINE[0])
    back = printed_nines(raw_lines[at + 1:]).get(BACK_NINE[0])
    return (front, back) if front and back else None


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
    if NEXT_PHOTO in raw_lines:
        return _sections_by_photo(raw_lines)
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
    front_lines, back_lines = ([line for block in blocks for line in block] for blocks in (front_blocks, back_blocks))
    return (front_lines, front_map), (back_lines, back_map)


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

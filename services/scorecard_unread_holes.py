from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from models.hole_layout import BACK_NINE, FRONT_NINE
from services.scorecard_player_rows import card_players, labels_a_golfer, row_matches_name
from services.scorecard_table import (
    extract_values_by_col_map,
    first_data_column,
    identify_row_label,
    parse_int_cell,
    parse_to_par_cell,
    split_pipe_row,
)

_MIN_HOLES_ADDING_UP = 3


def name_on_card(halves: List[Tuple[List[str], Dict[int, int]]], name: str) -> bool:
    return any(
        row_matches_name(split_pipe_row(line) or [line], col_map, name) for lines, col_map in halves for line in lines
    )


def _named_anchors(lines: List[str], col_map: Dict[int, int], name: str) -> List[int]:
    rows = [(idx, cells) for idx, line in enumerate(lines) if len(cells := split_pipe_row(line)) >= 2]
    named = [(idx, cells) for idx, cells in rows if row_matches_name(cells, col_map, name)]
    scored = [
        idx for idx, cells in named
        if any(v is not None for v in extract_values_by_col_map(cells, col_map, parse_fn=parse_int_cell).values())
    ]
    return scored or [idx for idx, _ in named]


def _golfer_anchors(
    halves: List[Tuple[List[str], Dict[int, int]]], name: Optional[str], chosen: Optional[int], row_hints: dict
) -> Optional[List[Optional[int]]]:
    if name:
        named = [_named_anchors(lines, col_map, name) for lines, col_map in halves]
        return None if any(len(rows) > 1 for rows in named) else [next(iter(rows), None) for rows in named]
    players = card_players(halves, row_hints, []) or []
    if chosen is None:
        return players[0] if len(players) == 1 else None
    return players[chosen - 1] if 1 <= chosen <= len(players) else None


def _score_cells(cells: List[str], col_map: Dict[int, int], row_hints: dict) -> Tuple[Dict[int, Optional[int]], bool]:
    values = extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=15))
    to_par = bool(row_hints.get("score_to_par")) or any(v is not None and v <= 0 for v in values.values())
    return (extract_values_by_col_map(cells, col_map, parse_fn=parse_to_par_cell) if to_par else values), to_par


def _golfer_block(
    lines: List[str], col_map: Dict[int, int], anchor: int, row_hints: dict
) -> Optional[Dict[str, List[str]]]:
    row_order, name_on_row = row_hints["row_order"], row_hints["name_on_row"]
    if name_on_row not in row_order or "score" not in row_order:
        return {"score": split_pipe_row(lines[anchor])}
    rows = [(idx, cells) for idx, line in enumerate(lines) if len(cells := split_pipe_row(line)) >= 2]
    start = next(n for n, (idx, _) in enumerate(rows) if idx == anchor) - row_order.index(name_on_row)
    block = rows[start:start + len(row_order)] if start >= 0 else []
    if len(block) < len(row_order) or any(
        idx != anchor and (
            labels_a_golfer(cells, col_map)
            or identify_row_label(cells, first_data_column(col_map)) != "score_candidate"
        )
        for idx, cells in block
    ):
        return {"score": split_pipe_row(lines[anchor])} if name_on_row == "score" else None
    return dict(zip(row_order, (cells for _, cells in block)))


def _holes_adding_up(
    block: Dict[str, List[str]], lines: List[str], col_map: Dict[int, int], row_hints: dict
) -> List[bool]:
    if not {"shots", "putts"} <= set(block):
        return []
    scores, to_par = _score_cells(block["score"], col_map, row_hints)
    par_row = next((
        cells for line in lines
        if (cells := split_pipe_row(line)) and identify_row_label(cells, first_data_column(col_map)) == "par"
    ), [])
    pars, shots, putts = (
        extract_values_by_col_map(cells, col_map, parse_fn=parse_int_cell)
        for cells in (par_row, block["shots"], block["putts"])
    )

    def adds_up(hole: int, score: int) -> bool:
        par, to_green, putted = pars[hole] if to_par else 0, shots[hole], putts[hole]
        if par is None or to_green is None or putted is None:
            return False
        return score + par == to_green + putted

    return [adds_up(hole, score) for hole, score in scores.items() if score is not None]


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
    under_unread = [parse_int_cell(block["score"][col_map[hole]]) for hole in unread]
    total_slid_in = any(value is not None and abs(value) > 15 for value in under_unread)
    row_may_have_slid = any(
        nine[-1] in unread and any(scores.get(hole) is not None for hole in nine) for nine in (FRONT_NINE, BACK_NINE)
    )
    if total_slid_in or (row_may_have_slid and not (adding_up and all(adding_up))):
        return None
    return scores


def find_unread_holes(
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

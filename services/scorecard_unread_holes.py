from __future__ import annotations

from functools import partial
from typing import Dict, List, Optional, Set, Tuple

from models.hole_layout import BACK_NINE, FRONT_NINE
from services.scorecard_player_rows import (
    STAT_ROW_LIMITS,
    card_players,
    labels_another_golfer,
    row_matches_name,
)
from services.scorecard_row_positions import MIN_HOLES_ADDING_UP, Values, breakdown_checks, printed_total
from services.scorecard_table import (
    extract_values_by_col_map,
    first_data_column,
    identify_row_label,
    parse_int_cell,
    parse_to_par_cell,
    split_pipe_row,
)

_HIGHEST_SCORE = 15


def name_on_card(halves: List[Tuple[List[str], Dict[int, int]]], name: str) -> bool:
    return any(
        row_matches_name(split_pipe_row(line) or [line], col_map, name) for lines, col_map in halves for line in lines
    )


def named_rows_with_values(lines: List[str], col_map: Dict[int, int], name: str) -> List[int]:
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
        named = [named_rows_with_values(lines, col_map, name) for lines, col_map in halves]
        return None if any(len(rows) > 1 for rows in named) else [next(iter(rows), None) for rows in named]
    players = card_players(halves, row_hints, []) or []
    if chosen is None:
        return players[0] if len(players) == 1 else None
    return players[chosen - 1] if 1 <= chosen <= len(players) else None


def golfer_rows(
    table: List[List[str]], anchor: int, col_map: Dict[int, int], name: Optional[str], row_hints: dict
) -> Optional[Dict[str, List[str]]]:
    row_order, name_on_row = row_hints["row_order"], row_hints["name_on_row"]
    rows = {"score": table[anchor]}
    if name_on_row in row_order:
        start = anchor - row_order.index(name_on_row)
        places = {kind: start + row_order.index(kind) for kind in row_order}
        if not 0 <= places.get("score", anchor) < len(table):
            return None
        rows |= {kind: table[at] for kind, at in places.items() if 0 <= at < len(table)}
    if not any(labels_another_golfer(cells, table[anchor], col_map, name) for cells in rows.values()):
        return rows
    return {"score": table[anchor]} if rows["score"] is table[anchor] else None


def score_row_names_another_golfer(
    table: List[List[str]], anchor: int, col_map: Dict[int, int], name: Optional[str], row_hints: dict
) -> bool:
    row_order, name_on_row = row_hints["row_order"], row_hints["name_on_row"]
    if name_on_row not in row_order or "score" not in row_order:
        return False
    at = anchor - row_order.index(name_on_row) + row_order.index("score")
    return 0 <= at < len(table) and labels_another_golfer(table[at], table[anchor], col_map, name)


def another_golfer_on_score_row(
    halves: List[Tuple[List[str], Dict[int, int]]], name: Optional[str], chosen: Optional[int], row_hints: dict
) -> bool:
    for (lines, col_map), anchor in zip(halves, _golfer_anchors(halves, name, chosen, row_hints) or []):
        if anchor is None:
            continue
        table = [(idx, cells) for idx, line in enumerate(lines) if len(cells := split_pipe_row(line)) >= 2]
        at = next(n for n, (idx, _) in enumerate(table) if idx == anchor)
        if score_row_names_another_golfer([cells for _, cells in table], at, col_map, name, row_hints):
            return True
    return False


def read_rows(
    rows: Dict[str, List[str]], col_map: Dict[int, int], row_hints: dict
) -> Tuple[Dict[str, Values], bool]:
    values = {
        kind: extract_values_by_col_map(
            cells, col_map, parse_fn=partial(parse_int_cell, max_abs=STAT_ROW_LIMITS.get(kind, _HIGHEST_SCORE))
        )
        for kind, cells in rows.items()
    }
    to_par = bool(row_hints["score_to_par"]) or any(v is not None and v <= 0 for v in values["score"].values())
    if to_par:
        values["score"] = extract_values_by_col_map(rows["score"], col_map, parse_fn=parse_to_par_cell)
    return values, to_par


def row_is_surely_the_golfers(values: Dict[str, Values], pars: Values, *, to_par: bool, named_on_score: bool) -> bool:
    if named_on_score:
        return True
    if not {"shots", "putts"} <= set(values):
        return False
    scored = [hole for hole, score in values["score"].items() if score is not None]
    adding_up = sum(breakdown_checks(values, scored, pars, birdies_may_lack_a_minus=to_par))
    return adding_up >= MIN_HOLES_ADDING_UP and 2 * adding_up > len(scored)


def _a_blank_may_hide_a_move(values: Dict[str, Values], holes: List[int], pars: Values, *, to_par: bool) -> bool:
    def conflicts(order: List[Optional[int]]) -> int:
        moved = {**values, "score": dict(zip(holes, order))}
        return breakdown_checks(moved, holes, pars, birdies_may_lack_a_minus=to_par).count(False)

    scores = [values["score"][hole] for hole in holes]
    as_it_stands = conflicts(scores)
    without_one_blank = (scores[:at] + scores[at + 1:] for at, score in enumerate(scores) if score is None)
    return as_it_stands > 1 or any(
        conflicts([*rest[:at], None, *rest[at:]]) < as_it_stands for rest in without_one_blank for at in range(len(holes))
    )


def holes_that_may_have_slid(
    values: Dict[str, Values], score_cells: List[str], col_map: Dict[int, int], pars: Values, *, to_par: bool
) -> Set[int]:
    scores = values["score"]
    has_breakdown = {"shots", "putts"} <= set(values)
    printed = extract_values_by_col_map(score_cells, col_map, parse_fn=parse_int_cell)
    slid: Set[int] = set()
    for nine in (FRONT_NINE, BACK_NINE):
        holes = [hole for hole in nine if hole in scores]
        read = [hole for hole in holes if scores[hole] is not None]
        if len(read) in (0, len(holes)):
            continue
        total_slid_in = any(abs(printed[hole] or 0) > _HIGHEST_SCORE for hole in holes if scores[hole] is None)
        every_hole_adds_up = has_breakdown and (
            sum(breakdown_checks(values, read, pars, birdies_may_lack_a_minus=to_par)) == len(read)
        )
        total = printed_total(score_cells, col_map, holes[-1])
        total_in_place = total is not None and (to_par or total > _HIGHEST_SCORE)
        last_hole_in_place = scores[holes[-1]] is not None or every_hole_adds_up or total_in_place
        if total_slid_in or not last_hole_in_place or (
            has_breakdown and _a_blank_may_hide_a_move(values, holes, pars, to_par=to_par)
        ):
            slid.update(holes)
    return slid


def _score_cells_in_place(
    lines: List[str], col_map: Dict[int, int], anchor: int, name: Optional[str], row_hints: dict
) -> Optional[Dict[int, Optional[int]]]:
    table = [(idx, cells) for idx, line in enumerate(lines) if len(cells := split_pipe_row(line)) >= 2]
    at = next(n for n, (idx, _) in enumerate(table) if idx == anchor)
    rows = golfer_rows([cells for _, cells in table], at, col_map, name, row_hints)
    if rows is None or max(col_map.values()) >= len(rows["score"]):
        return None
    values, to_par = read_rows(rows, col_map, row_hints)
    par_row = next((cells for _, cells in table if identify_row_label(cells, first_data_column(col_map)) == "par"), [])
    pars = extract_values_by_col_map(par_row, col_map, parse_fn=parse_int_cell) if to_par else dict.fromkeys(col_map, 0)
    named_on_score = rows["score"] is table[at][1]
    if not row_is_surely_the_golfers(values, pars, to_par=to_par, named_on_score=named_on_score):
        return None
    return None if holes_that_may_have_slid(values, rows["score"], col_map, pars, to_par=to_par) else values["score"]


def find_unread_holes(
    halves: List[Tuple[List[str], Dict[int, int]]], name: Optional[str], chosen: Optional[int], row_hints: dict
) -> List[int]:
    values: Dict[int, Optional[int]] = {}
    for (lines, col_map), anchor in zip(halves, _golfer_anchors(halves, name, chosen, row_hints) or []):
        if anchor is None:
            continue
        scores = _score_cells_in_place(lines, col_map, anchor, name, row_hints)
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

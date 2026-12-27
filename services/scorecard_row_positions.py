from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations, combinations_with_replacement
from typing import Dict, List, Optional, Sequence, Set, Tuple

from models.hole_layout import BACK_NINE, FRONT_NINE
from services.scorecard_player_rows import MAX_MOVED_CELLS, STAT_ROW_LIMITS
from services.scorecard_table import first_data_column, parse_int_cell, parse_to_par_cell

MIN_HOLES_ADDING_UP = 3
_MIN_CONFLICTS_ENDED = 2
_HIGHEST_HOLE_VALUE = 20

Cells = List[str]
Values = Dict[int, Optional[int]]
Breakdown = Tuple[Optional[int], Optional[int], Optional[int]]


def breakdown_checks(
    combination: Dict[str, Values], holes: Sequence[int], pars: Values, *, birdies_may_lack_a_minus: bool
) -> List[bool]:
    checks = []
    for hole in holes:
        score, shots, putts = (combination[kind][hole] for kind in ("score", "shots", "putts"))
        par = pars[hole]
        if score is not None and shots is not None and putts is not None and par is not None:
            worked_out = shots + putts - par
            checks.append(worked_out == score or (birdies_may_lack_a_minus and (score, worked_out) == (1, -1)))
    return checks


def printed_total(cells: Cells, col_map: Dict[int, int], last_hole: int, after: int = 1) -> Optional[int]:
    col = col_map.get(last_hole, len(cells)) + after
    return parse_int_cell(cells[col]) if col < len(cells) and col not in col_map.values() else None


@dataclass(frozen=True)
class PlacedRows:
    values: Dict[str, Values]
    calculated: Set[int] = field(default_factory=set)
    unplaced: Set[int] = field(default_factory=set)


@dataclass(frozen=True)
class _Table:
    col_map: Dict[int, int]
    width: int
    pars: Values
    to_par: bool

    def nines(self) -> List[List[int]]:
        halves = ([hole for hole in nine if hole in self.col_map] for nine in (FRONT_NINE, BACK_NINE))
        return [nine for nine in halves if nine]

    def values(self, kind: str, cells: Cells) -> Values:
        limit = STAT_ROW_LIMITS.get(kind, 15)
        in_strokes = kind != "score" or not self.to_par
        return {
            hole: parse_int_cell(cells[col], max_abs=limit) if in_strokes else parse_to_par_cell(cells[col])
            for hole, col in self.col_map.items()
        }

    def in_place(self, cells: Cells) -> bool:
        out_and_ten = self.col_map.get(9), self.col_map.get(10)
        gap = range(out_and_ten[0] + 2, out_and_ten[1]) if None not in out_and_ten else ()
        return (
            len(cells) == self.width
            and all(parse_int_cell(cells[col]) is None for col in gap)
            and all(abs(parse_int_cell(cells[col]) or 0) <= _HIGHEST_HOLE_VALUE for col in self.col_map.values())
        )

    def totals(self, cells: Cells) -> List[Optional[int]]:
        return [printed_total(cells, self.col_map, 9), *(printed_total(cells, self.col_map, 18, after=n) for n in (1, 2))]

    def matches(self, total: Optional[int], scores: Sequence[Optional[int]], holes: Sequence[int]) -> bool:
        if total is None or None in scores:
            return False
        pars = [self.pars[hole] for hole in holes]
        return total in {sum(scores), None if None in pars else sum(scores) + sum(pars)}

    def totals_agree(self, cells: Cells) -> bool:
        *nines, total = self.totals(cells)
        return self.matches(total, nines, list(self.col_map))

    def nine_matches_its_total(self, cells: Cells, nine: List[int]) -> bool:
        values = self.values("score", cells)
        total = printed_total(cells, self.col_map, 9 if nine[0] < 10 else 18)
        return self.matches(total, [values[hole] for hole in nine], nine)

    def readings(self, cells: Cells, cuts: int, blanks: int, cuttable: Sequence[int]) -> List[Cells]:
        first = first_data_column(self.col_map)
        named = [col for col, cell in enumerate(cells[:first]) if any(ch.isalpha() for ch in cell)]
        start = named[-1] + 1 if named else 0
        found: List[Cells] = []
        for cut in combinations([col for col in cuttable if col >= start], cuts):
            kept = [col for col in range(len(cells)) if col not in cut]
            for places in combinations_with_replacement(range(start, len(kept) + 1), blanks):
                order: List[Optional[int]] = list(kept)
                for place in reversed(places):
                    order.insert(place, None)
                reading = ["" if col is None else cells[col] for col in order]
                a_value_became_a_label = any(col is not None and col >= first and cells[col] for col in order[:first])
                if not a_value_became_a_label and reading not in found and self.in_place(reading):
                    found.append(reading)
        return found

    def moves_agreeing_with_the_totals(self, cells: Cells) -> List[Cells]:
        totals = self.totals(cells)
        if all(total is None for total in totals):
            return []
        blank = [col for col, cell in enumerate(cells) if not cell and col not in self.col_map.values()]
        agrees = self.totals_agree(cells)
        return [
            reading for reading in self.readings(cells, 1, 1, blank)
            if self.totals(reading) == totals or (self.totals_agree(reading) and not agrees)
        ]

    def moves_ending_conflicts(self, cells: Cells, stats: Dict[str, Values]) -> List[Cells]:
        if {"shots", "putts"} - set(stats):
            return []

        def conflicts(reading: Cells) -> List[int]:
            combination = {**stats, "score": self.values("score", reading)}
            return [
                breakdown_checks(combination, nine, self.pars, birdies_may_lack_a_minus=self.to_par).count(False)
                for nine in self.nines()
            ]

        as_it_stands = conflicts(cells)
        if max(as_it_stands) < _MIN_CONFLICTS_ENDED:
            return []
        totals = self.totals(cells)
        prints_totals = any(total is not None for total in totals)
        blank = [col for col, cell in enumerate(cells) if not cell]
        return [
            reading for reading in self.readings(cells, 1, 1, blank)
            if (prints_totals or self.totals(reading) == totals) and any(
                before - after >= max(_MIN_CONFLICTS_ENDED, before / 2)
                for before, after in zip(as_it_stands, conflicts(reading))
            )
        ]

    def hidden_moves(self, cells: Cells, stats: Dict[str, Values]) -> List[Cells]:
        holes = list(self.col_map.values())
        moves = self.moves_agreeing_with_the_totals(cells) + self.moves_ending_conflicts(cells, stats)
        return [move for move in moves if [move[col] for col in holes] != [cells[col] for col in holes]]

    def possible_rows(self, cells: Cells) -> List[Cells]:
        if self.in_place(cells):
            return [cells]
        missing = self.width - len(cells)
        if abs(missing) > MAX_MOVED_CELLS:
            return []
        blank = [col for col, cell in enumerate(cells) if not cell]
        if missing == 0:
            return self.readings(cells, 1, 1, blank)
        return self.readings(cells, max(0, -missing), max(0, missing), blank)

    def breakdown(self, combination: Dict[str, Values], hole: int) -> Breakdown:
        score, shots, putts = (combination.get(kind, {}).get(hole) for kind in ("score", "shots", "putts"))
        par = self.pars[hole]
        if par is None or (score, shots, putts).count(None) > 1:
            return score, shots, putts
        if shots is not None and putts is not None:
            return shots + putts - par, shots, putts
        if self.to_par and score == 1:
            return score, shots, putts
        return (score, score + par - putts, putts) if shots is None else (score, shots, score + par - shots)

    def adds_up(self, combination: Dict[str, Values], nine: List[int], *, birdies_may_lack_a_minus: bool) -> bool:
        checks = breakdown_checks(combination, nine, self.pars, birdies_may_lack_a_minus=birdies_may_lack_a_minus)
        return len(checks) >= MIN_HOLES_ADDING_UP and all(checks)


def place_rows(
    rows: Dict[str, Cells], col_map: Dict[int, int], width: int, *, pars: Values, to_par: bool
) -> Optional[PlacedRows]:
    table = _Table(col_map, width, pars, to_par)
    possible = {kind: table.possible_rows(cells) for kind, cells in rows.items()}
    if possible["score"] == [rows["score"]]:
        stats = {kind: table.values(kind, rows[kind]) for kind in rows if kind != "score" and possible[kind] == [rows[kind]]}
        possible["score"] += table.hidden_moves(rows["score"], stats)
    fitting = {kind for kind, cells in rows.items() if possible[kind] == [cells]}
    if fitting == set(rows):
        return None

    possible["score"] = [cells for cells in possible["score"] if table.totals_agree(cells)] or possible["score"]
    readings: Dict[str, List[Values]] = {}
    for kind, options in possible.items():
        values = [table.values(kind, cells) for cells in options]
        readings[kind] = [value for n, value in enumerate(values) if value not in values[:n]]
    has_breakdown = {"score", "shots", "putts"} <= set(rows)
    moved = [kind for kind in rows if kind not in fitting]
    read_as_is = {kind: values[0] for kind, values in readings.items() if values}
    combinations_with_moves = [
        read_as_is | {moved[0]: values} for values in readings[moved[0]]
    ] if has_breakdown and len(moved) == 1 else []

    placed = PlacedRows({kind: dict.fromkeys(col_map) for kind in rows})
    for nine in table.nines():
        proven = [
            combination for combination in combinations_with_moves
            if table.adds_up(combination, nine, birdies_may_lack_a_minus=to_par and moved == ["score"])
        ]
        settled = {tuple(table.breakdown(combination, hole) for hole in nine) for combination in proven}
        if len(settled) == 1:
            for hole in nine:
                for kind in rows:
                    read = [combination[kind][hole] for combination in proven]
                    placed.values[kind][hole] = None if None in read else read[0]
                worked_out = table.breakdown(proven[0], hole)[0]
                if placed.values["score"][hole] is None and worked_out is not None:
                    placed.values["score"][hole] = worked_out
                    placed.calculated.add(hole)
        else:
            same = len({tuple(values[hole] for hole in nine) for values in readings["score"]}) == 1
            matches_total = any(table.nine_matches_its_total(cells, nine) for cells in possible["score"])
            if "score" in fitting or (same and matches_total):
                for kind in {*fitting, "score"}:
                    placed.values[kind].update({hole: readings[kind][0][hole] for hole in nine})
        played = not readings["score"] or any(values[hole] is not None for values in readings["score"] for hole in nine)
        if played and "score" not in fitting:
            placed.unplaced.update(hole for hole in nine if placed.values["score"][hole] is None)
    if has_breakdown and to_par:
        for hole, score in placed.values["score"].items():
            if score == 1 and None in (placed.values["shots"][hole], placed.values["putts"][hole]):
                placed.values["score"][hole] = None
                placed.unplaced.add(hole)
    return placed

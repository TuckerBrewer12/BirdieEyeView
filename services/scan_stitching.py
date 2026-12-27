from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Literal, Optional, Set

from models.hole_layout import BACK_NINE, FRONT_NINE
from services.gemini_table_merger import merge_split_tables
from services.mistral_scorecard_parser import ParsedScorecardRows
from services.scan_assembly import ScanAssembly, ScanNoteKind

StitchReason = Literal["missing_values", "holes_not_adding_up", "no_scores"]
_SHIFTED_ROW_HOLES = 3
_CONTRADICTS_SCORE = {
    ScanNoteKind.BREAKDOWN_CONFLICT, ScanNoteKind.PUTTS_EXCEED_STROKES, ScanNoteKind.SHOTS_EXCEED_STROKES,
}


@dataclass(frozen=True)
class ScanRead:
    parsed: ParsedScorecardRows
    assembly: ScanAssembly

    @property
    def scored_holes(self) -> Dict[int, Dict]:
        return {
            hole["hole_number"]: hole
            for hole in self.assembly.round["hole_scores"]
            if hole["strokes"] is not None
        }

    @property
    def missing_values(self) -> int:
        return sum(hole[field] is None for hole in self.scored_holes.values() for field in self.parsed.recorded_fields)

    @property
    def conflicting_holes(self) -> List[int]:
        return [number for number in self.scored_holes if self.adds_up(number) is False]

    @property
    def unplaced_holes(self) -> Set[int]:
        return set(self.parsed.unplaced_holes) - set(self.scored_holes)

    @property
    def unread_holes(self) -> Set[Optional[int]]:
        return {note.hole for note in self.assembly.notes if note.kind is ScanNoteKind.STROKES_MISSING}

    @property
    def doubts(self) -> int:
        fields = ("strokes", *self.parsed.recorded_fields)
        blanks = sum(hole[field] is None for hole in self.assembly.round["hole_scores"] for field in fields)
        return blanks + len(self.conflicting_holes)

    @property
    def contradicted_scores(self) -> Set[int]:
        return {note.hole for note in self.assembly.notes if note.kind in _CONTRADICTS_SCORE and note.hole is not None}

    @property
    def row_looks_shifted(self) -> bool:
        conflicts = set(self.conflicting_holes)
        return any(conflicts.issuperset(range(hole, hole + _SHIFTED_ROW_HOLES)) for hole in conflicts)

    def repeats_a_row_of(self, first: ScanRead) -> bool:
        for nine in (FRONT_NINE, BACK_NINE):
            new = self.scored_holes.keys() & set(nine)
            if new and not first.scored_holes.keys() & set(nine) and any(
                all(row[hole - 1] == self.parsed.score_row[hole - 1] for hole in new) for row in first.parsed.rows_on_card
            ):
                return True
        return False

    def adds_up(self, number: int) -> Optional[bool]:
        hole = self.scored_holes.get(number)
        if hole is None or number in self.assembly.calculated or None in (hole["putts"], hole["shots_to_green"]):
            return None
        return hole["strokes"] == hole["shots_to_green"] + hole["putts"]


def stitch_reason(read: ScanRead) -> Optional[StitchReason]:
    parsed = read.parsed
    if parsed.chosen_by_number or parsed.uneven_nines or parsed.nines_unmatched:
        return None
    if not read.scored_holes:
        golfer_unclear = parsed.several_players or parsed.name_not_found
        one_blank_hole = len(parsed.unread_holes) == 1
        return None if golfer_unclear or one_blank_hole or "|" not in parsed.markdown else "no_scores"
    if read.missing_values or len(read.unread_holes - read.unplaced_holes) > 1:
        return "missing_values"
    if read.unplaced_holes and {"putts", "shots_to_green"} <= set(parsed.recorded_fields):
        return "missing_values"
    return "holes_not_adding_up" if read.row_looks_shifted else None


def _keeps_hole(first: ScanRead, stitched: ScanRead, number: int, *, score_may_change: bool) -> bool:
    before, after = first.scored_holes[number], stitched.scored_holes.get(number)
    if after is None:
        return False
    if any(before[field] is not None and after[field] is None for field in first.parsed.recorded_fields):
        return False
    if first.adds_up(number):
        return all(after[field] == before[field] for field in ("strokes", "putts", "shots_to_green"))
    if number in first.assembly.calculated or after["strokes"] == before["strokes"]:
        return True
    return score_may_change and stitched.adds_up(number) is True


def is_better_read(first: ScanRead, stitched: ScanRead) -> bool:
    if not stitched.scored_holes or stitched.row_looks_shifted or stitched.repeats_a_row_of(first):
        return False
    if any(number in stitched.scored_holes and not stitched.adds_up(number) for number in first.unplaced_holes):
        return False
    name_matched = stitched.parsed.player_row_found
    if not first.scored_holes:
        named = first.parsed.player_name or stitched.parsed.player_name
        return name_matched or not named
    if first.parsed.player_row_found and not name_matched:
        return False
    both_matched = first.parsed.player_row_found and name_matched
    contradicted = first.contradicted_scores
    if not all(
        _keeps_hole(first, stitched, number, score_may_change=both_matched and number in contradicted)
        for number in first.scored_holes
    ):
        return False
    return stitched.doubts < first.doubts


async def stitch_tables(markdown: str, reason: StitchReason, diagnostics: List[str]) -> Optional[str]:
    diagnostics.append(f"table merge requested: {reason}")
    stitched = await merge_split_tables(markdown, diagnostics=diagnostics)
    return stitched if stitched != markdown else None

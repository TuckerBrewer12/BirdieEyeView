from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Literal, Optional, Set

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
        return [number for number, hole in self.scored_holes.items() if _adds_up(hole) is False]

    @property
    def contradicted_scores(self) -> Set[int]:
        return {note.hole for note in self.assembly.notes if note.kind in _CONTRADICTS_SCORE and note.hole is not None}

    @property
    def row_looks_shifted(self) -> bool:
        conflicts = set(self.conflicting_holes)
        return any(conflicts.issuperset(range(hole, hole + _SHIFTED_ROW_HOLES)) for hole in conflicts)


def _adds_up(hole: Dict) -> Optional[bool]:
    putts, shots = hole["putts"], hole["shots_to_green"]
    if putts is None or shots is None:
        return None
    return hole["strokes"] == shots + putts


def stitch_reason(read: ScanRead) -> Optional[StitchReason]:
    parsed = read.parsed
    if parsed.chosen_by_number:
        return None
    if not read.scored_holes:
        golfer_unclear = parsed.several_players or parsed.name_not_found
        one_blank_hole = len(parsed.unread_holes) == 1
        return None if golfer_unclear or one_blank_hole or "|" not in parsed.markdown else "no_scores"
    if read.missing_values:
        return "missing_values"
    return "holes_not_adding_up" if read.row_looks_shifted else None


def _keeps_hole(before: Dict, after: Optional[Dict], fields: List[str], *, score_may_change: bool) -> bool:
    if after is None:
        return False
    if any(before[field] is not None and after[field] is None for field in fields):
        return False
    if _adds_up(before):
        return all(after[field] == before[field] for field in ("strokes", "putts", "shots_to_green"))
    return after["strokes"] == before["strokes"] or (score_may_change and _adds_up(after) is True)


def is_better_read(first: ScanRead, stitched: ScanRead) -> bool:
    if not stitched.scored_holes or stitched.row_looks_shifted:
        return False
    name_matched = stitched.parsed.player_row_found
    if not first.scored_holes:
        named = first.parsed.player_name or stitched.parsed.player_name
        return name_matched or not named
    if first.parsed.player_row_found and not name_matched:
        return False
    both_matched = first.parsed.player_row_found and name_matched
    contradicted = first.contradicted_scores
    after = stitched.scored_holes
    if not all(
        _keeps_hole(
            hole, after.get(number), first.parsed.recorded_fields,
            score_may_change=both_matched and number in contradicted,
        )
        for number, hole in first.scored_holes.items()
    ):
        return False
    return (
        stitched.missing_values + len(stitched.conflicting_holes)
        < first.missing_values + len(first.conflicting_holes)
    )


async def stitch_tables(markdown: str, reason: StitchReason, diagnostics: List[str]) -> Optional[str]:
    diagnostics.append(f"table merge requested: {reason}")
    stitched = await merge_split_tables(markdown, diagnostics=diagnostics)
    return stitched if stitched != markdown else None

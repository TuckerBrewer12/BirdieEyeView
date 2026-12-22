from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

_NAME_RE = re.compile(r"\bmy name is\s+([a-z0-9][a-z0-9 '.\-]{0,40})\b", re.IGNORECASE)
_ROW_NAME_RE = re.compile(r"\b(?:scan|read|use)\s+([a-z0-9][a-z0-9 '\-]{1,40})\s+row\b", re.IGNORECASE)
_NAME_ON_ROW_RE = re.compile(r"name on (shots?(?: to green)?|putts?|score)\s+row", re.IGNORECASE)
_SIMPLE_ROW_ORDER_RE = re.compile(r"row order:\s*([a-z ,]+?)(?:\.|$)", re.IGNORECASE)

_SINGLE_ROW_PHRASES = (
    "only one row",
    "one row only",
    "single row",
    "row only",
    "final score only",
    "only final score",
    "final scores only",
)
_NO_PUTTS_PHRASES = ("no putting", "no putts", "without putting", "without putts", "no putt data")
_NO_GIR_PHRASES = (
    "no gir",
    "without gir",
    "no g.i.r",
    "without g.i.r",
    "no greens in regulation",
    "without greens in regulation",
)


@dataclass(frozen=True)
class RowHints:
    name_on_row: Optional[str] = None
    row_order: List[str] = field(default_factory=list)
    row_order_explicit: bool = False
    score_to_par: bool = False
    single_score_row: bool = False
    suppress_putts: bool = False
    suppress_gir: bool = False


def read_player_name(user_context: Optional[str]) -> Optional[str]:
    ctx = (user_context or "").strip()
    if not ctx:
        return None
    m = _NAME_RE.search(ctx) or _ROW_NAME_RE.search(ctx)
    if not m:
        return None
    name = m.group(1).strip()
    if "." in name:
        name = name[: name.index(".")].strip()
    return " ".join(w.capitalize() for w in name.split()) or None


def read_row_hints(user_context: Optional[str]) -> RowHints:
    ctx = (user_context or "").lower()
    single_score_row = any(phrase in ctx for phrase in _SINGLE_ROW_PHRASES)
    return RowHints(
        name_on_row=_row_type(_NAME_ON_ROW_RE.search(user_context or "")),
        row_order=_row_order(user_context or ""),
        row_order_explicit=(
            not single_score_row
            and ("first row" in ctx or "first is" in ctx)
            and ("second row" in ctx or "second is" in ctx)
            and ("third row" in ctx or "third is" in ctx)
            and ("shots onto green" in ctx or "shots to green" in ctx)
            and ("putts" in ctx)
            and ("score" in ctx or "final score" in ctx)
        ),
        score_to_par=("to par" in ctx) or ("scored to par" in ctx) or ("score-to-par" in ctx),
        single_score_row=single_score_row,
        suppress_putts=any(phrase in ctx for phrase in _NO_PUTTS_PHRASES),
        suppress_gir=any(phrase in ctx for phrase in _NO_GIR_PHRASES),
    )


def _row_type(match: Optional[re.Match[str]]) -> Optional[str]:
    if not match:
        return None
    raw = match.group(1).lower()
    if "shot" in raw or "green" in raw:
        return "shots"
    if "putt" in raw:
        return "putts"
    return "score"


def _row_order(ctx: str) -> List[str]:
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

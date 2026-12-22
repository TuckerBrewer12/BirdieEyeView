from __future__ import annotations

import re
from typing import Callable, Dict, List, Optional

from models.hole import HOLES_PER_NINE, HOLES_PER_ROUND

INT_RE = re.compile(r"(?<!\d)-?\d{1,4}(?!\d)")
HANDICAP_RE = re.compile(r"\b(handicap|hdcp|hcp|h\.c\.p)\b", re.IGNORECASE)
TO_PAR_TOKEN_RE = re.compile(r"[+\-−]?\d+|[①②③④⑤⑥⑦⑧⑨❶❷❸❹❺❻❼❽❾➀➁➂➃➄➅➆➇➈⓿⓪]|[eE]")
_ROMAN_RE = re.compile(r"^(?:i|ii|iii|iv|v|vi|vii|viii|ix|x)$", re.IGNORECASE)

CIRCLED_TO_DIGIT = {
    "①": "1", "②": "2", "③": "3", "④": "4", "⑤": "5",
    "⑥": "6", "⑦": "7", "⑧": "8", "⑨": "9",
    "❶": "1", "❷": "2", "❸": "3", "❹": "4", "❺": "5",
    "❻": "6", "❼": "7", "❽": "8", "❾": "9",
    "➀": "1", "➁": "2", "➂": "3", "➃": "4", "➄": "5",
    "➅": "6", "➆": "7", "➇": "8", "➈": "9",
    "⓪": "0", "⓿": "0",
}


def split_pipe_row(line: str) -> List[str]:
    s = line.strip()
    if "|" not in s:
        return []
    s = s.strip("|")
    return [c.strip() for c in s.split("|")]


def first_data_column(col_map: Dict[int, int]) -> int:
    return min(col_map.values()) if col_map else 1


def parse_int_cell(cell: str, *, max_abs: Optional[int] = None) -> Optional[int]:
    normalized = cell.replace("−", "-")
    for k, v in CIRCLED_TO_DIGIT.items():
        normalized = normalized.replace(k, v)
    m = INT_RE.search(normalized)
    if m is None:
        return None
    n = int(m.group())
    if max_abs is not None and abs(n) > max_abs:
        return None
    return n


def parse_to_par_cell(cell: str) -> Optional[int]:
    normalized = cell.replace("−", "-")
    tokens = TO_PAR_TOKEN_RE.findall(normalized)
    for tok in tokens:
        if tok in CIRCLED_TO_DIGIT:
            digit = int(CIRCLED_TO_DIGIT[tok])
            return -digit if digit > 0 else 0
        if tok in {"E", "e"}:
            return 0
        try:
            n = int(tok)
            if -9 <= n <= 9:
                return n
        except ValueError:
            continue
    return None


def extract_values_by_col_map(
    row_cells: List[str],
    col_map: Dict[int, int],
    *,
    parse_fn: Callable[[str], Optional[int]],
) -> Dict[int, Optional[int]]:
    result: Dict[int, Optional[int]] = {}
    for hole_num, col_idx in col_map.items():
        if col_idx >= len(row_cells):
            result[hole_num] = None
        else:
            result[hole_num] = parse_fn(row_cells[col_idx])
    return result


def identify_row_label(cells: List[str], first_data_col: int = 1) -> str:
    if not cells:
        return "unknown"
    label = " ".join(cells[:max(1, first_data_col)]).lower().strip()
    if label and set(label).issubset({"-", ":", " "}):
        return "separator"
    if "hole" in label:
        return "hole"
    if "par" in label:
        return "par"
    if HANDICAP_RE.search(label):
        return "handicap"
    if _ROMAN_RE.match(label) or label in {"blue", "white", "gold", "red", "black", "green", "combo"}:
        return "tee"
    return "score_candidate"


def par_row_evidence(cells: List[str], col_map: Dict[int, int]) -> Optional[str]:
    values = extract_values_by_col_map(cells, col_map, parse_fn=lambda c: parse_int_cell(c, max_abs=10))
    if len(values) < HOLES_PER_NINE or any(v is None or not 3 <= v <= 6 for v in values.values()):
        return None
    holes = sorted(values)
    nines = [holes[i:i + 9] for i in range(0, len(holes), 9)]
    if any(len(nine) != HOLES_PER_NINE for nine in nines):
        return None
    checked_subtotals = 0
    for nine in nines:
        total = sum(values[h] for h in nine)
        if not 27 <= total <= 45:
            return None
        next_col = col_map[nine[-1]] + 1
        if next_col < len(cells):
            subtotal = parse_int_cell(cells[next_col], max_abs=99)
            if subtotal is not None:
                if subtotal != total:
                    return None
                checked_subtotals += 1
    if len(holes) == HOLES_PER_ROUND and not 60 <= sum(values.values()) <= 80:
        return None
    if checked_subtotals == 0:
        return None
    return f"values 3-6 with {checked_subtotals} matching subtotal(s)"

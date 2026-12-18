from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

from analytics import eligibility as el
from analytics.score_types import SCORE_KINDS, SCORE_TYPE_ORDER, score_type_from_to_par
from analytics.verdicts import putts_verdict
from models.hole import HOLES_PER_ROUND
from models.hole_layout import BACK_NINE, FRONT_NINE
from models.hole_score import HoleScore
from models.round import Round

MIN_CONSISTENCY_OBSERVATIONS = 3


@dataclass
class _HoleVisits:
    number: int
    par: Optional[int]
    visits: List[Tuple[HoleScore, Optional[int]]] = field(default_factory=list)

    @property
    def strokes(self) -> List[int]:
        return [score.strokes for score, _ in self.visits]


def _by_hole(observations) -> List[_HoleVisits]:
    by_number: Dict[int, _HoleVisits] = {}
    for _, score, par in observations:
        by_number.setdefault(score.hole_number, _HoleVisits(score.hole_number, par)).visits.append((score, par))
    return [by_number[number] for number in sorted(by_number)]


def _scored_holes_any_par(rounds: Iterable[Round]):
    for round_obj in rounds:
        for score in el.scored_holes(round_obj):
            yield round_obj, score, el.hole_par(round_obj, score.hole_number)


def score_variance_by_hole(rounds: Iterable[Round]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for hole in _by_hole(el.observed_holes(rounds)):
        strokes = hole.strokes
        mean_score = sum(strokes) / len(strokes)
        variance = sum((score - mean_score) ** 2 for score in strokes) / len(strokes)
        rows.append(
            {
                "hole_number": hole.number,
                "par": hole.par,
                "sample_size": len(strokes),
                "average_score": mean_score,
                "score_variance": variance,
                "score_std_dev": math.sqrt(variance),
            }
        )

    ranked = [row for row in rows if row["sample_size"] >= MIN_CONSISTENCY_OBSERVATIONS]
    ranked.sort(key=lambda row: (-row["score_std_dev"], row["hole_number"]))
    for rank, row in enumerate(ranked, start=1):
        row["variance_rank"] = rank
    unranked = [row for row in rows if row["sample_size"] < MIN_CONSISTENCY_OBSERVATIONS]
    for row in unranked:
        row["variance_rank"] = None
    return ranked + unranked


def average_score_relative_to_par_by_hole(rounds: Iterable[Round]) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for hole in _by_hole(el.observed_holes(rounds)):
        strokes = hole.strokes
        to_par = [score.strokes - par for score, par in hole.visits]
        results.append(
            {
                "hole_number": hole.number,
                "par": hole.par,
                "average_score": sum(strokes) / len(strokes),
                "average_to_par": sum(to_par) / len(to_par),
                "sample_size": len(strokes),
            }
        )
    return results


def course_difficulty_profile_by_hole(rounds: Iterable[Round]) -> List[Dict[str, Any]]:
    return _ranked_by_difficulty(average_score_relative_to_par_by_hole(rounds))


def _ranked_by_difficulty(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = sorted(rows, key=lambda row: (-row["average_to_par"], row["hole_number"]))
    for index, row in enumerate(rows, start=1):
        row["difficulty_rank"] = index
    return rows


def gir_percentage_by_hole(rounds: Iterable[Round]) -> List[Dict[str, Any]]:
    recorded = (visit for visit in _scored_holes_any_par(rounds) if visit[1].green_in_regulation is not None)
    results: List[Dict[str, Any]] = []
    for hole in _by_hole(recorded):
        rate = el.Rate(sum(1 for score, _ in hole.visits if score.green_in_regulation), len(hole.visits))
        results.append(
            {
                "hole_number": hole.number,
                "par": hole.par,
                "gir_hits": rate.successes,
                "sample_size": rate.opportunities,
                "gir_percentage": rate.percentage,
            }
        )
    return results


def average_putts_by_hole(rounds: Iterable[Round]) -> List[Dict[str, Any]]:
    recorded = (visit for visit in _scored_holes_any_par(rounds) if visit[1].putts is not None)
    results: List[Dict[str, Any]] = []
    for hole in _by_hole(recorded):
        putts = [score.putts for score, _ in hole.visits]
        results.append(
            {
                "hole_number": hole.number,
                "par": hole.par,
                "average_putts": sum(putts) / len(putts),
                "sample_size": len(putts),
            }
        )
    return results


def score_type_distribution_by_hole(rounds: Iterable[Round]) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for hole in _by_hole(el.observed_holes(rounds)):
        counts = Counter(score_type_from_to_par(score.strokes - par) for score, par in hole.visits)
        sample_size = len(hole.visits)
        row: Dict[str, Any] = {"hole_number": hole.number, "par": hole.par, "sample_size": sample_size}
        for name in SCORE_TYPE_ORDER:
            row[name] = (counts[name] / sample_size) * 100.0
        results.append(row)
    return results


def course_hole_stats(rounds: Iterable[Round]) -> List[Dict[str, Any]]:
    rounds = list(rounds)
    to_par = {row["hole_number"]: row for row in average_score_relative_to_par_by_hole(rounds)}
    rank = {row["hole_number"]: row["difficulty_rank"] for row in _ranked_by_difficulty(list(to_par.values()))}
    spread = {row["hole_number"]: row for row in score_variance_by_hole(rounds)}
    greens = {row["hole_number"]: row for row in gir_percentage_by_hole(rounds)}
    putts = {row["hole_number"]: row for row in average_putts_by_hole(rounds)}
    mix = {row["hole_number"]: row for row in score_type_distribution_by_hole(rounds)}
    rows: List[Dict[str, Any]] = []
    for hole_number in sorted(to_par):
        row = to_par[hole_number]
        played = row["sample_size"]
        kinds = mix.get(hole_number)
        average_putts = putts[hole_number]["average_putts"] if hole_number in putts else None
        rows.append(
            {
                "hole_number": hole_number,
                "par": row["par"],
                "sample_size": played,
                "average_score": row["average_score"],
                "average_to_par": row["average_to_par"],
                "difficulty_rank": rank[hole_number],
                "score_std_dev": spread[hole_number]["score_std_dev"] if played >= 2 and hole_number in spread else None,
                "gir_percentage": greens[hole_number]["gir_percentage"] if hole_number in greens else None,
                "average_putts": average_putts,
                "putts_verdict": putts_verdict(average_putts),
                "score_mix": {
                    kind: kinds[name] if kinds else 0.0
                    for kind, name in zip(SCORE_KINDS, SCORE_TYPE_ORDER)
                },
            }
        )
    return rows


def gir_percentage_nines(by_hole: List[Dict[str, Any]]) -> Dict[str, Optional[float]]:
    def share(holes: range) -> Optional[float]:
        rows = [row for row in by_hole if row["hole_number"] in holes]
        samples = sum(row["sample_size"] for row in rows)
        return sum(row["gir_hits"] for row in rows) / samples * 100.0 if samples else None

    return {"front_nine": share(FRONT_NINE), "back_nine": share(BACK_NINE), "total": share(range(1, HOLES_PER_ROUND + 1))}


def hole_to_par_nines(by_hole: List[Dict[str, Any]]) -> Dict[str, Optional[float]]:
    def total(holes: range) -> Optional[float]:
        averages = [row["average_to_par"] for row in by_hole if row["hole_number"] in holes]
        return sum(averages) if averages else None

    return {"front_nine": total(FRONT_NINE), "back_nine": total(BACK_NINE), "total": total(range(1, HOLES_PER_ROUND + 1))}

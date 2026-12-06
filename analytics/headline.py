from typing import Any, Dict, List, Optional

from analytics import greens
from analytics import handicap
from analytics import putting
from analytics import windows
from analytics.verdicts import change_verdict
from models import Round

RECENT_ROUNDS = 5

METRICS = (
    ("scoring_average", True, 1),
    ("gir_percentage", False, 0),
    ("average_putts", True, 1),
    ("scrambling_percentage", False, 0),
    ("three_putt_rate", True, 0),
)


def _average(values: List[float]) -> float:
    return sum(values) / len(values)


def headline_figure(
    metric: str, value: Optional[float], series: List[Optional[float]], lower_is_better: bool, digits: int
) -> Dict[str, Any]:
    recorded = [v for v in series if v is not None]
    change: Optional[float] = None
    if len(recorded) >= RECENT_ROUNDS:
        change = handicap.round_half_up(_average(recorded[-RECENT_ROUNDS:]) - _average(recorded), digits)
    return {
        "metric": metric,
        "value": value,
        "change": change,
        "verdict": change_verdict(change, lower_is_better),
        "trend": windows.rolling_average(recorded, RECENT_ROUNDS),
    }


def headline(
    rounds: List[Round], kpis: Dict[str, Optional[float]], round_totals: Optional[List[Round]] = None
) -> List[Dict[str, Any]]:
    totals = rounds if round_totals is None else round_totals
    series: Dict[str, List[Optional[float]]] = {
        "scoring_average": [r.calculate_total_score() for r in totals],
        "gir_percentage": [row["gir_percentage"] for row in greens.gir_per_round(rounds)],
        "average_putts": [row["total_putts"] for row in putting.putts_per_round(totals)],
        "scrambling_percentage": [row["scrambling_percentage"] for row in greens.scrambling_per_round(rounds)],
        "three_putt_rate": [
            row["three_putt_percentage"] if row["holes_with_putt_data"] else None
            for row in putting.three_putts_per_round(totals)
        ],
    }
    return [
        headline_figure(metric, kpis.get(metric), series[metric], lower_is_better, digits)
        for metric, lower_is_better, digits in METRICS
    ]

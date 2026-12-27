from datetime import date
from typing import List

from analytics import best_rounds
from analytics import dashboard
from analytics import handicap as hcap
from analytics import scoring
from analytics import verdicts
from analytics import windows
from analytics.player_history import PlayerHistory
from api.round_responses import round_summary
from api.stats_schemas import DashboardResponse
from models import Round
from models.hole import HOLES_PER_NINE, HOLES_PER_ROUND


def dashboard_response(summaries: List[Round], history: PlayerHistory, today: date) -> DashboardResponse:
    eighteen = dashboard.format_totals(summaries, HOLES_PER_ROUND)
    nine = dashboard.format_totals(summaries, HOLES_PER_NINE)

    best = best_rounds.best_round(summaries)
    best_summary = round_summary(best) if best else None

    last_20 = history.last_full_rounds(20)
    handicap_rounds = history.last_complete_rounds(hcap.WHS_WINDOW)
    handicap_trend = history.handicap_rows(handicap_rounds)
    whs_rounds = history.index_rounds
    scoring_change = dashboard.scoring_average_change(last_20)

    return DashboardResponse(
        total_rounds=len(summaries), scoring_average=eighteen["average"],
        average_putts=eighteen["average_putts"], average_gir=eighteen["average_gir"],
        scoring_average_nine=nine["average"], best_round_nine=nine["best"],
        best_round_nine_id=nine["best_id"], best_round_nine_course=nine["best_course"],
        average_putts_nine=nine["average_putts"], average_gir_nine=nine["average_gir"],
        best_round=eighteen["best"],
        best_round_id=best_summary.id if best_summary else None,
        best_round_course=best_summary.course_name if best_summary else None,
        best_round_to_par=best_summary.to_par if best_summary else None,
        best_round_date=best_summary.date if best_summary else None,
        handicap_index=history.handicap_index,
        recent_rounds=[round_summary(r) for r in summaries[:4]],
        scoring_average_l5=dashboard.scoring_average(last_20, dashboard.RECENT_ROUNDS),
        scoring_average_change=scoring_change,
        scoring_average_verdict=verdicts.change_verdict(scoring_change),
        handicap_change=dashboard.handicap_change(history.rounds, history.handicap_rows(history.rounds), today),
        recent_score_mix=dashboard.score_mix(last_20[-dashboard.RECENT_ROUNDS:])["percentages"],
        whs=dashboard.whs_breakdown(
            whs_rounds, history.handicap_rows(whs_rounds), hcap.score_differentials_per_round(whs_rounds),
            history.index_window,
        ),
        score_trend=scoring.score_trend_with_rolling_average(last_20),
        handicap_trend=[
            {**row, "in_window": windows.in_window(r, reference_date=today)}
            for r, row in zip(handicap_rounds, handicap_trend)
        ],
        rounds_this_year=dashboard.rounds_this_year(summaries, today),
    )

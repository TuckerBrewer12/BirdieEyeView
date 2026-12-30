from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional

from analytics import eligibility as el
from analytics.settled_round import round_fact
from models.hole import HOLES_PER_NINE, HOLES_PER_ROUND
from models.hole_layout import FRONT_NINE, BACK_NINE
from models.round import Round


def _format_date_short(dt: datetime) -> str:
    return f"{dt.year}/{dt.month}/{dt.day}"


def _course_label(round_obj: Round) -> Optional[str]:
    if round_obj.course and round_obj.course.name:
        return round_obj.course.name
    return round_obj.course_name_played


def _milestone_event(round_obj: Optional[Round]) -> Optional[Dict[str, Optional[str]]]:
    if round_obj is None or round_obj.date is None:
        return None
    return {
        "date": _format_date_short(round_obj.date),
        "course": _course_label(round_obj) or "Unknown Course",
        "round_id": str(round_obj.id) if round_obj.id else None,
    }


SCORE_BREAK_THRESHOLDS = [120, 110, 100, 95, 90, 85, 80, 75, 70, 65, 60]
PUTT_BREAK_THRESHOLDS = list(range(45, 20, -3))
GIR_BREAK_THRESHOLDS = list(range(3, 19, 3))


@round_fact
def _tally(round_obj: Round) -> Dict[str, int]:
    holes = round_obj.scored_with_par()
    to_pars = [score.strokes - par for score, par in holes if par is not None]
    putts = [score.putts for score, _ in holes if score.putts is not None]
    return {
        "holes": len(holes),
        "birdies": to_pars.count(-1),
        "eagles": to_pars.count(-2),
        "albatrosses": sum(1 for to_par in to_pars if to_par <= -3),
        "hole_in_ones": sum(1 for score, _ in holes if score.strokes == 1),
        "pars": to_pars.count(0),
        "bogeys": to_pars.count(1),
        "double_bogeys": to_pars.count(2),
        "triple_bogeys": to_pars.count(3),
        "quad_bogeys_plus": sum(1 for to_par in to_pars if to_par >= 4),
        "gir": sum(1 for score, _ in holes if score.green_in_regulation),
        "one_putts": putts.count(1),
        "three_putts": sum(1 for count in putts if count >= 3),
    }


def _first_round(rounds: List[Round], predicate) -> Optional[Round]:
    return next((r for r in rounds if predicate(r)), None)


def _best_round(rounds: List[Round], metric, *, lower: bool) -> tuple[Optional[float], Optional[Round]]:
    best_value: Optional[float] = None
    best: Optional[Round] = None
    for round_obj in rounds:
        value = metric(round_obj)
        if value is None:
            continue
        if best_value is None or (value < best_value if lower else value > best_value):
            best_value, best = value, round_obj
    return best_value, best


def _streak(rounds: List[Round], hits) -> tuple[int, Optional[Dict[str, Optional[str]]]]:
    best = 0
    best_round: Optional[Round] = None
    current = 0
    for round_obj in rounds:
        for hit in hits(round_obj.scored_with_par()):
            if not hit:
                current = 0
                continue
            current += 1
            if current > best:
                best, best_round = current, round_obj
    return best, _milestone_event(best_round)


def _lowest_nine_holes(rounds: List[Round]) -> tuple[Optional[int], Optional[Round]]:
    def best_nine(round_obj: Round) -> Optional[int]:
        by_hole = {score.hole_number: score.strokes for score in el.scored_holes(round_obj)}
        nines = [
            sum(by_hole[n] for n in numbers)
            for numbers in (FRONT_NINE, BACK_NINE)
            if all(n in by_hole for n in numbers)
        ]
        return min(nines) if nines else None

    return _best_round(rounds, best_nine, lower=True)


def _round_gir_percentage(round_obj: Round) -> Optional[float]:
    holes = len(el.scored_holes(round_obj))
    gir = round_obj.get_total_gir()
    return (gir / holes) * 100 if holes and gir is not None else None


def _with_pars(rounds: List[Round]) -> List[Round]:
    return [r for r in rounds if r.total_to_par() is not None]


def _with_putts(rounds: List[Round]) -> List[Round]:
    return [r for r in rounds if r.get_total_putts() is not None]


def _scoring_records(complete: List[Round], eighteen: List[Round], nine: List[Round], *, lifetime: bool):
    total = lambda r: r.calculate_total_score()
    birdies = lambda r: _tally(r)["birdies"]
    eagles = lambda r: _tally(r)["eagles"]
    lowest, lowest_round = _best_round(eighteen, total, lower=True)
    lowest_nine, lowest_nine_round = _best_round(nine, total, lower=True)
    most_birdies, birdie_round = _best_round(_with_pars(complete), birdies, lower=False)
    most_gir, gir_round = _best_round(complete, lambda r: r.get_total_gir(), lower=False)
    fewest_putts, putts_round = _best_round(eighteen, lambda r: r.get_total_putts(), lower=True)
    values = {
        "lowest_round": lowest,
        "lowest_round_nine": lowest_nine,
        "most_birdies_in_round": most_birdies,
        "most_gir_in_round": most_gir,
        "fewest_putts_in_round": fewest_putts,
    }
    events = {
        "lowest_round": _milestone_event(lowest_round),
        "lowest_round_nine": _milestone_event(lowest_nine_round),
        "most_birdies_in_round": _milestone_event(birdie_round),
        "most_gir_in_round": _milestone_event(gir_round),
        "fewest_putts_in_round": _milestone_event(putts_round),
    }
    if lifetime:
        highest, highest_round = _best_round(eighteen, total, lower=False)
        lowest_9, lowest_9_round = _lowest_nine_holes(complete)
        most_eagles, eagle_round = _best_round(_with_pars(complete), eagles, lower=False)
        values.update(highest_round=highest, lowest_9_holes=lowest_9, most_eagles_in_round=most_eagles)
        events.update(
            highest_round=_milestone_event(highest_round),
            lowest_9_holes=_milestone_event(lowest_9_round),
            most_eagles_in_round=_milestone_event(eagle_round),
        )
    return values, events


def _career_totals(rounds: List[Round], *, lifetime: bool) -> Dict[str, Any]:
    counts: Counter[str] = Counter()
    for round_obj in rounds:
        counts.update(_tally(round_obj))
    if not lifetime:
        return {
            "rounds_played": len(rounds),
            **{key: counts[key] for key in (
                "birdies", "eagles", "albatrosses", "hole_in_ones", "gir",
                "double_bogeys", "triple_bogeys", "quad_bogeys_plus", "three_putts",
            )},
        }
    return {
        "total_rounds_played": len(rounds),
        "total_holes_played": counts["holes"],
        "total_birdies": counts["birdies"],
        "total_eagles": counts["eagles"],
        "total_albatrosses": counts["albatrosses"],
        "total_hole_in_ones": counts["hole_in_ones"],
        "total_pars": counts["pars"],
        "total_bogeys": counts["bogeys"],
        "total_double_bogeys": counts["double_bogeys"],
        "total_triple_bogeys": counts["triple_bogeys"],
        "total_quad_bogeys_plus": counts["quad_bogeys_plus"],
        "total_gir": counts["gir"],
        "total_3_putts": counts["three_putts"],
    }


def _streaks(rounds: List[Round]):
    found = {
        "longest_birdie_streak": _streak(rounds, lambda holes: [par is not None and s.strokes - par == -1 for s, par in holes]),
        "longest_par_streak": _streak(rounds, lambda holes: [par is not None and s.strokes <= par for s, par in holes]),
        "most_gir_in_a_row": _streak(rounds, lambda holes: [s.green_in_regulation for s, _ in holes]),
        "longest_2_putt_or_less_streak": _streak(rounds, lambda holes: [s.putts is not None and s.putts <= 2 for s, _ in holes]),
    }
    return {key: value for key, (value, _) in found.items()}, {key: event for key, (_, event) in found.items()}


def _home_course(rounds: List[Round], home_course_id: Optional[str]) -> Dict[str, Any]:
    matched = [r for r in rounds if home_course_id and r.course and str(r.course.id) == str(home_course_id)]
    if not matched:
        return {"home_course_name": None, "most_rounds_played": 0, "lowest_score": None, "lowest_score_round": None}
    home = matched[0].course
    layout = home.get_expected_holes()
    holes = el.NINE if layout is not None and len(layout) == HOLES_PER_NINE else el.EIGHTEEN
    lowest, lowest_round = _best_round(el.complete_rounds(matched, holes), lambda r: r.calculate_total_score(), lower=True)
    return {
        "home_course_name": home.name or "Home Course",
        "most_rounds_played": len(matched),
        "lowest_score": lowest,
        "lowest_score_round": lowest_round,
    }


def notable_achievements(
    rounds: Iterable[Round],
    *,
    reference_date: Optional[datetime] = None,
    days: int = 365,
    home_course_id: Optional[str] = None,
) -> Dict[str, Any]:
    moment = reference_date or datetime.now(timezone.utc)
    if not isinstance(moment, datetime):
        moment = datetime.combine(moment, datetime.min.time())
    now = el.comparable_datetime(moment)
    cutoff = now - timedelta(days=days)
    rounds_list = el.chronological(rounds)
    result = _notable_achievements(rounds_list, now, cutoff, days, home_course_id)
    by_id = {str(r.id): r for r in rounds_list if r.id is not None}
    def mark(value, key=None):
        if isinstance(value, dict):
            if "round_id" in value and "date" in value and key in ("achievement", "first_round_under_par", "first_eagle", "first_hole_in_one"):
                round_obj = by_id.get(str(value["round_id"])) or next((r for r in rounds_list if r.date and _format_date_short(r.date) == value["date"]), None)
                value["in_window"] = bool(round_obj and round_obj.date and cutoff <= el.comparable_datetime(round_obj.date) <= now)
            for name, child in list(value.items()):
                mark(child, name)
        elif isinstance(value, list):
            for child in value:
                mark(child, key)
    mark(result)
    result["round_milestones"]["lifetime"]["under_par_position"] = under_par_position(SCORE_BREAK_THRESHOLDS, usual_par(rounds_list))
    return result


def _notable_achievements(rounds_list, now, cutoff, days, home_course_id) -> Dict[str, Any]:
    def in_window(round_obj: Optional[Round]) -> bool:
        return (
            round_obj is not None
            and round_obj.date is not None
            and cutoff <= el.comparable_datetime(round_obj.date) <= now
        )

    rounds_year = [r for r in rounds_list if in_window(r)]
    windows = {}
    for name, window_rounds in (("lifetime", rounds_list), ("one_year", rounds_year)):
        complete = el.complete_rounds(window_rounds)
        windows[name] = {
            "rounds": window_rounds,
            "complete": complete,
            "eighteen": el.complete_rounds(window_rounds, el.EIGHTEEN),
            "nine": el.complete_rounds(window_rounds, el.NINE),
        }
    life, year = windows["lifetime"], windows["one_year"]

    life_records, life_record_events = _scoring_records(life["complete"], life["eighteen"], life["nine"], lifetime=True)
    year_records, year_record_events = _scoring_records(year["complete"], year["eighteen"], year["nine"], lifetime=False)
    life_streaks, life_streak_events = _streaks(life["rounds"])
    year_streaks, year_streak_events = _streaks(year["rounds"])
    home_life = _home_course(life["rounds"], home_course_id)
    home_year = _home_course(year["rounds"], home_course_id)

    one_putts = lambda r: _tally(r)["one_putts"]
    three_putts = lambda r: _tally(r)["three_putts"]

    def putting(window):
        fewest, fewest_round = _best_round(window["eighteen"], lambda r: r.get_total_putts(), lower=True)
        putting_rounds = _with_putts(window["complete"])
        most_one, one_round = _best_round(putting_rounds, one_putts, lower=False)
        most_three, three_round = _best_round(putting_rounds, three_putts, lower=False)
        values = {"fewest_putts_in_round": fewest, "most_1_putts_in_round": most_one, "most_3_putts_in_round": most_three}
        events = {
            "fewest_putts_in_round": _milestone_event(fewest_round),
            "most_1_putts_in_round": _milestone_event(one_round),
            "most_3_putts_in_round": _milestone_event(three_round),
        }
        return values, events

    putt_values, putt_events = putting(life)
    year_putt_values, year_putt_events = putting(year)
    putt_break_rounds = {
        threshold: _first_round(life["eighteen"], lambda r, t=threshold: (r.get_total_putts() or t) < t)
        for threshold in PUTT_BREAK_THRESHOLDS
    }
    putt_values["putt_breaks"] = [
        {"threshold": threshold, "achievement": _milestone_event(r)} for threshold, r in putt_break_rounds.items()
    ]
    year_putt_values["putting_milestones_achieved_from_lifetime_set"] = sum(
        1 for r in putt_break_rounds.values() if in_window(r)
    )

    gir_break_rounds = {
        threshold: _first_round(life["eighteen"], lambda r, t=threshold: (gir := r.get_total_gir()) is not None and gir >= t)
        for threshold in GIR_BREAK_THRESHOLDS
    }
    highest_gir_pct, highest_gir_pct_round = _best_round(life["complete"], _round_gir_percentage, lower=False)
    year_gir_pct, year_gir_pct_round = _best_round(year["complete"], _round_gir_percentage, lower=False)
    year_best_gir, year_best_gir_round = _best_round(year["complete"], lambda r: r.get_total_gir(), lower=False)

    score_break_rounds = {
        threshold: _first_round(
            life["eighteen"], lambda r, t=threshold: r.calculate_total_score() < t
        )
        for threshold in SCORE_BREAK_THRESHOLDS
    }
    under_par_round = _first_round(life["complete"], lambda r: (to_par := r.total_to_par()) is not None and to_par < 0)
    first_under_par = None
    if under_par_round is not None and under_par_round.date is not None:
        first_under_par = {"score": under_par_round.calculate_total_score(), **_milestone_event(under_par_round)}
    first_rounds = {
        "first_eagle": _first_round(life["rounds"], lambda r: _tally(r)["eagles"] > 0),
        "first_hole_in_one": _first_round(life["rounds"], lambda r: _tally(r)["hole_in_ones"] > 0),
    }

    new_records = [f"break_{t}" for t, r in score_break_rounds.items() if in_window(r)]
    if in_window(under_par_round) and first_under_par is not None:
        new_records.append("first_round_under_par")
    new_records += [key for key, r in first_rounds.items() if in_window(r)]

    return {
        "scoring_records": {"lifetime": life_records, "one_year": year_records},
        "scoring_records_events": {"lifetime": life_record_events, "one_year": year_record_events},
        "career_totals": {
            "lifetime": _career_totals(life["rounds"], lifetime=True),
            "one_year": _career_totals(year["rounds"], lifetime=False),
        },
        "best_performance_streaks": {"lifetime": life_streaks, "one_year": year_streaks},
        "best_performance_streaks_events": {"lifetime": life_streak_events, "one_year": year_streak_events},
        "home_course_records": {
            "lifetime": {
                "home_course_name": home_life["home_course_name"],
                "lowest_score_on_home_course": home_life["lowest_score"],
                "most_rounds_played_at_home_course": home_life["most_rounds_played"],
            },
            "one_year": {
                "home_course_name": home_year["home_course_name"] or home_life["home_course_name"],
                "lowest_score_on_home_course": home_year["lowest_score"],
            },
        },
        "home_course_records_events": {
            "lifetime": {"lowest_score_on_home_course": _milestone_event(home_life["lowest_score_round"])},
            "one_year": {"lowest_score_on_home_course": _milestone_event(home_year["lowest_score_round"])},
        },
        "putting_milestones": {"lifetime": putt_values, "one_year": year_putt_values},
        "putting_milestones_events": {"lifetime": putt_events, "one_year": year_putt_events},
        "gir_milestones": {
            "lifetime": {
                "gir_breaks": [
                    {"threshold": t, "achievement": _milestone_event(r)} for t, r in gir_break_rounds.items()
                ],
                "highest_gir_percentage_in_round": highest_gir_pct,
                "most_gir_in_round": life_records["most_gir_in_round"],
            },
            "one_year": {
                "best_gir_round": _milestone_event(year_best_gir_round),
                "best_gir_in_round": year_best_gir,
                "highest_gir_percentage": year_gir_pct,
                "gir_milestones_achieved_from_lifetime_set": sum(1 for r in gir_break_rounds.values() if in_window(r)),
            },
        },
        "gir_milestones_events": {
            "lifetime": {
                "highest_gir_percentage_in_round": _milestone_event(highest_gir_pct_round),
                "most_gir_in_round": life_record_events["most_gir_in_round"],
            },
            "one_year": {
                "best_gir_round": _milestone_event(year_best_gir_round),
                "highest_gir_percentage": _milestone_event(year_gir_pct_round),
            },
        },
        "round_milestones": {
            "lifetime": {
                "score_breaks": [
                    {"threshold": t, "achievement": _milestone_event(r)} for t, r in score_break_rounds.items()
                ],
                "first_round_under_par": first_under_par,
                **{key: _milestone_event(r) for key, r in first_rounds.items()},
            },
            "one_year": {
                "new_personal_records_achieved_count": len(new_records),
                "new_personal_records_achieved": new_records,
            },
        },
        "window_days": days,
    }


def under_par_position(thresholds: List[int], par: int) -> int:
    return sum(1 for threshold in thresholds if threshold >= par)


def usual_par(rounds: Iterable[Round]) -> int:
    pars = [p for p in (r.played_par() for r in rounds if r.holes_played() >= HOLES_PER_ROUND) if p is not None]
    return Counter(pars).most_common(1)[0][0] if pars else 72

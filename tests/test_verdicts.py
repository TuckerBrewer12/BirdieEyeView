from analytics.verdicts import change_verdict, comparison_verdict, putts_verdict


def test_change_verdict_reads_a_fall_as_good():
    assert change_verdict(-1.2) == "good"
    assert change_verdict(0.4) == "bad"
    assert change_verdict(0.0) == "neutral"
    assert change_verdict(None) is None
    assert change_verdict(2.1, lower_is_better=False) == "good"
    assert change_verdict(-0.5, lower_is_better=False) == "bad"


def test_putts_read_against_two_a_hole_to_a_tenth():
    assert putts_verdict(1.6) == "good"
    assert putts_verdict(2.4) == "bad"
    assert putts_verdict(2.04) == "neutral"
    assert putts_verdict(None) is None


def test_a_comparison_reads_a_lower_figure_as_ahead_unless_higher_is_better():
    assert comparison_verdict(-0.25) == "ahead"
    assert comparison_verdict(0.2) == "behind"
    assert comparison_verdict(0.0) == "even"
    assert comparison_verdict(None) is None
    assert comparison_verdict(4.0, higher_is_better=True) == "ahead"
    assert comparison_verdict(-11.0, higher_is_better=True) == "behind"

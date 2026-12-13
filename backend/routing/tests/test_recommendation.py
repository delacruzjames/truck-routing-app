import pytest

from routing.recommendation import recommend, summarize_route
from routing.risk import RiskLevel

L, M, H, S, NT = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)
HOUR = 3600


def summary(route_id, duration_h=10, **miles):
    """miles like low=100, high=20 -> one checkpoint per level with that many segment miles."""
    levels = {'low': L, 'moderate': M, 'high': H, 'severe': S, 'no_travel': NT}
    checkpoints = [(m, levels[name]) for name, m in miles.items()]
    return summarize_route(route_id, sum(miles.values()), duration_h * HOUR, checkpoints)


def test_summary_adds_segment_miles_per_level():
    s = summarize_route('A', 100, HOUR, [(12.5, L), (25, M), (25, H), (25, H), (12.5, S)])
    assert s.miles_by_level[L] == 12.5
    assert s.miles_by_level[H] == 50
    assert s.severe_miles == 12.5
    assert s.worst_level == S


def test_average_risk_is_mile_weighted():
    # 90 Low miles and 10 Severe miles: (0*90 + 3*10) / 100
    s = summary('A', low=90, severe=10)
    assert s.average_risk == pytest.approx(0.3)


def test_no_travel_counts_as_severe_miles():
    s = summary('A', low=80, severe=5, no_travel=15)
    assert s.severe_miles == 20
    assert s.no_travel_miles == 15


def test_fewest_severe_miles_wins_even_if_slower():
    result = recommend([
        summary('A', duration_h=8, low=90, severe=10),
        summary('B', duration_h=12, low=100, high=40),
    ])
    assert result.route_id == 'B'
    assert result.ranking == ['B', 'A']
    assert 'fewest Severe miles (0 vs 10 on Route A)' in result.reason


def test_high_miles_break_a_severe_tie():
    result = recommend([
        summary('A', duration_h=8, low=60, high=40),
        summary('B', duration_h=11, low=90, high=10),
    ])
    assert result.route_id == 'B'
    assert 'fewest High miles (10 vs 40 on Route A)' in result.reason


def test_average_risk_breaks_a_severe_and_high_tie():
    result = recommend([
        summary('A', duration_h=8, low=20, moderate=80),
        summary('B', duration_h=11, low=90, moderate=10),
    ])
    assert result.route_id == 'B'
    assert 'lowest average risk (0.10 vs 0.80 on Route A)' in result.reason


def test_travel_time_breaks_a_full_weather_tie():
    result = recommend([
        summary('A', duration_h=12, low=100),
        summary('B', duration_h=10, low=100),
        summary('C', duration_h=17, low=100),
    ])
    assert result.ranking == ['B', 'A', 'C']
    assert 'wins on travel time (10 h 00 min vs 12 h 00 min on Route A)' in result.reason
    assert result.warning is None


def test_any_no_travel_ranks_after_passable_routes():
    # B has fewer Severe-or-worse miles overall, but part of it is No Travel.
    result = recommend([
        summary('A', low=70, severe=30),
        summary('B', low=95, no_travel=5),
    ])
    assert result.ranking == ['A', 'B']
    assert 'avoids No Travel conditions' in result.reason
    assert 'Severe weather' in result.warning


def test_warning_when_every_route_has_no_travel():
    result = recommend([summary('A', low=90, no_travel=10), summary('B', low=80, no_travel=20)])
    assert result.route_id == 'A'
    assert 'No Travel' in result.warning


def test_float_noise_does_not_decide_a_tie():
    result = recommend([
        summary('A', duration_h=10, low=99.99, severe=0.01),
        summary('B', duration_h=9, low=100),
    ])
    assert result.route_id == 'B'


def test_single_route():
    result = recommend([summary('A', low=100)])
    assert result.route_id == 'A'
    assert 'only route' in result.reason


def test_no_routes_raises():
    with pytest.raises(ValueError):
        recommend([])

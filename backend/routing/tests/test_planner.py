from types import SimpleNamespace

from routing.checkpoints import route_miles, split_line
from routing.planner import risk_segments
from routing.risk import RiskLevel
from routing.services.routing import Route

# Equator, 1 degree apart; scaled so each leg is 50 miles.
LINE = [[0.0, 0.0], [0.0, 1.0], [0.0, 2.0]]
ROUTE = Route(geometry=LINE, distance_miles=100, duration_s=7200)


def scored(segment_miles, level):
    return SimpleNamespace(checkpoint=SimpleNamespace(segment_miles=segment_miles), risk=SimpleNamespace(level=level))


def test_split_line_interpolates_cut_points():
    pieces = split_line(LINE, route_miles(ROUTE), [25, 75])
    assert len(pieces) == 3
    assert pieces[0] == [[0.0, 0.0], [0.0, 0.5]]
    assert pieces[1] == [[0.0, 0.5], [0.0, 1.0], [0.0, 1.5]]
    assert pieces[2] == [[0.0, 1.5], [0.0, 2.0]]


def test_split_line_without_cuts_returns_the_whole_line():
    assert split_line(LINE, route_miles(ROUTE), []) == [LINE]


def test_risk_segments_merge_neighbours_with_the_same_level():
    checkpoints = [
        scored(12.5, RiskLevel.LOW),
        scored(25, RiskLevel.LOW),
        scored(25, RiskLevel.HIGH),
        scored(25, RiskLevel.HIGH),
        scored(12.5, RiskLevel.LOW),
    ]
    segments = risk_segments(ROUTE, checkpoints)
    assert [s['level'] for s in segments] == ['Low', 'High', 'Low']
    assert segments[0]['geometry'] == [[0.0, 0.0], [0.0, 0.75]]
    assert segments[1]['geometry'] == [[0.0, 0.75], [0.0, 1.75]]
    assert segments[2]['geometry'] == [[0.0, 1.75], [0.0, 2.0]]


def test_risk_segments_single_level_is_one_line():
    segments = risk_segments(ROUTE, [scored(50, RiskLevel.MODERATE), scored(50, RiskLevel.MODERATE)])
    assert segments == [{'level': 'Moderate', 'geometry': [[0.0, 0.0], [0.0, 2.0]]}]

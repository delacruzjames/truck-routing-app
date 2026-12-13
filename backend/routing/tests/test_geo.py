import pytest

from routing.geo import bearing_degrees, destination_point, haversine_miles, midpoint, simplify


def test_simplify_drops_points_on_a_straight_line():
    line = [[39.0, -104.0 + i * 0.001] for i in range(1001)]
    assert simplify(line) == [[39.0, -104.0], [39.0, -103.0]]


def test_simplify_keeps_corners_and_rounds():
    line = [[39.0, -104.0], [39.0, -103.5], [39.123456789, -103.5], [39.5, -103.5]]
    assert simplify(line) == [[39.0, -104.0], [39.0, -103.5], [39.5, -103.5]]
    assert simplify([[39.123456789, -104.0]]) == [[39.12346, -104.0]]


def test_simplify_stays_within_tolerance():
    # A zigzag 5 m off the line is smoothed out; one 50 m off is kept.
    small = [[39.0 + (0.00005 if i % 2 else 0), -104.0 + i * 0.001] for i in range(11)]
    big = [[39.0 + (0.0005 if i == 5 else 0), -104.0 + i * 0.001] for i in range(11)]
    assert len(simplify(small)) == 2
    assert [39.0005, -103.995] in simplify(big)

DENVER = (39.7392, -104.9903)
SALT_LAKE = (40.7608, -111.8910)


def test_haversine_matches_known_distance():
    assert haversine_miles(DENVER, SALT_LAKE) == pytest.approx(371, abs=3)


def test_destination_point_round_trip():
    target = destination_point(DENVER, bearing_degrees(DENVER, SALT_LAKE), haversine_miles(DENVER, SALT_LAKE))
    assert haversine_miles(target, SALT_LAKE) < 0.5


def test_midpoint_is_equidistant():
    center = midpoint(DENVER, SALT_LAKE)
    assert haversine_miles(DENVER, center) == pytest.approx(haversine_miles(center, SALT_LAKE), abs=0.5)


def test_due_east_bearing():
    assert bearing_degrees((0, 0), (0, 1)) == pytest.approx(90)

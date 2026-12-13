import pytest

from routing.geo import bearing_degrees, destination_point, haversine_miles, midpoint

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

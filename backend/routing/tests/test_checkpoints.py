from datetime import datetime, timedelta, timezone

import pytest

from routing.checkpoints import build_checkpoints
from routing.services.routing import Route

DEPARTURE = datetime(2026, 12, 14, 8, 0, tzinfo=timezone.utc)
# Two equal legs along the equator; scaled to the reported 100 miles, the middle point is mile 50.
LINE = [[0.0, 0.0], [0.0, 1.0], [0.0, 2.0]]


def route(distance_miles=100, duration_s=7200, timeline=None, geometry=LINE):
    return Route(geometry=geometry, distance_miles=distance_miles, duration_s=duration_s, timeline=timeline)


def test_checkpoints_every_interval_including_origin_and_destination():
    checkpoints = build_checkpoints(route(), DEPARTURE, 25)
    assert [c.mile for c in checkpoints] == [0, 25, 50, 75, 100]
    assert [c.index for c in checkpoints] == [0, 1, 2, 3, 4]


def test_positions_are_interpolated_along_the_line():
    checkpoints = build_checkpoints(route(), DEPARTURE, 25)
    assert (checkpoints[0].lat, checkpoints[0].lon) == (0.0, 0.0)
    assert checkpoints[1].lon == pytest.approx(0.5)
    assert checkpoints[2].lon == pytest.approx(1.0)
    assert checkpoints[-1].lon == pytest.approx(2.0)


def test_constant_speed_eta_without_timeline():
    checkpoints = build_checkpoints(route(), DEPARTURE, 25)
    assert checkpoints[2].elapsed_s == pytest.approx(3600)
    assert checkpoints[2].eta == DEPARTURE + timedelta(hours=1)
    assert checkpoints[-1].eta == DEPARTURE + timedelta(hours=2)


def test_timeline_gives_uneven_speeds():
    # First half is fast (1000 s), second half slow (6200 s).
    checkpoints = build_checkpoints(route(timeline=[0, 1000, 7200]), DEPARTURE, 25)
    assert [round(c.elapsed_s) for c in checkpoints] == [0, 500, 1000, 4100, 7200]


def test_segment_miles_cover_the_whole_route():
    checkpoints = build_checkpoints(route(), DEPARTURE, 25)
    assert [c.segment_miles for c in checkpoints] == [12.5, 25, 25, 25, 12.5]
    assert sum(c.segment_miles for c in checkpoints) == pytest.approx(100)


def test_regular_checkpoint_right_before_destination_is_merged():
    checkpoints = build_checkpoints(route(distance_miles=50.3), DEPARTURE, 25)
    assert [round(c.mile, 1) for c in checkpoints] == [0, 25, 50.3]


@pytest.mark.parametrize('interval, count', [(10, 11), (25, 5), (50, 3)])
def test_interval_controls_checkpoint_count(interval, count):
    assert len(build_checkpoints(route(), DEPARTURE, interval)) == count


def test_invalid_interval_is_rejected():
    with pytest.raises(ValueError):
        build_checkpoints(route(), DEPARTURE, 15)


def test_single_point_route():
    checkpoints = build_checkpoints(route(distance_miles=0, geometry=[[1.0, 2.0]]), DEPARTURE, 10)
    assert len(checkpoints) == 1
    assert checkpoints[0].eta == DEPARTURE

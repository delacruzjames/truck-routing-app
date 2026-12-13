import pytest

from routing.services import routing
from routing.services.routing import RoutingError, get_route_options

from .conftest import FakeResponse

DENVER = (39.7392, -104.9903)
SALT_LAKE = (40.7608, -111.8910)
BOULDER = (40.0150, -105.2705)


def feature(distance_miles, duration_s):
    return {
        'geometry': {'coordinates': [[-104.99, 39.74], [-111.89, 40.76]]},
        'properties': {'summary': {'distance': distance_miles * routing.METERS_PER_MILE, 'duration': duration_s}},
    }


class FakeORS:
    """Returns queued responses in order and records each request body."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.bodies = []

    def __call__(self, url, json, headers, timeout):
        self.bodies.append(json)
        return self.responses.pop(0)


@pytest.fixture(autouse=True)
def api_key(settings):
    settings.ORS_API_KEY = 'test-key'


def install(monkeypatch, *responses):
    fake = FakeORS(*responses)
    monkeypatch.setattr(routing.requests, 'post', fake)
    return fake


def ok(*features):
    return FakeResponse({'features': list(features)})


def test_long_trip_builds_alternatives_from_detours(monkeypatch):
    fake = install(
        monkeypatch,
        ok(feature(520, 30000)),
        ok(feature(560, 32000)),
        ok(feature(600, 31000)),
    )
    routes = get_route_options(DENVER, SALT_LAKE)

    assert [round(r.distance_miles) for r in routes] == [520, 600, 560]  # sorted by duration
    assert 'alternative_routes' not in fake.bodies[0]
    assert len(fake.bodies[1]['coordinates']) == 3  # origin, via-point, destination
    assert fake.bodies[0]['coordinates'][0] == [DENVER[1], DENVER[0]]  # ORS wants [lon, lat]


def test_short_trip_uses_native_alternatives(monkeypatch):
    fake = install(monkeypatch, ok(feature(30, 2000), feature(33, 2200), feature(36, 2300)))
    routes = get_route_options(DENVER, BOULDER)

    assert len(routes) == 3
    assert fake.bodies[0]['alternative_routes']['target_count'] == 3
    assert len(fake.bodies) == 1


def test_duplicate_native_alternatives_are_replaced_by_detours(monkeypatch):
    install(
        monkeypatch,
        ok(feature(28, 2600), feature(35.3, 3700), feature(35.3, 3750)),
        ok(feature(40, 4000)),
    )
    routes = get_route_options(DENVER, BOULDER)
    assert [round(r.distance_miles, 1) for r in routes] == [28.0, 35.3, 40.0]


def test_near_identical_detour_is_discarded(monkeypatch):
    install(
        monkeypatch,
        ok(feature(520, 30000)),
        ok(feature(522, 30100)),  # within 1.5% of the first route
        ok(feature(560, 32000)),
        ok(feature(600, 33000)),
    )
    routes = get_route_options(DENVER, SALT_LAKE)
    assert [round(r.distance_miles) for r in routes] == [520, 560, 600]


def test_failed_detour_is_skipped(monkeypatch):
    install(
        monkeypatch,
        ok(feature(520, 30000)),
        FakeResponse({'error': {'message': 'Could not find routable point'}}, status_code=404),
        ok(feature(560, 32000)),
        ok(feature(600, 33000)),
    )
    assert len(get_route_options(DENVER, SALT_LAKE)) == 3


def test_main_route_error_is_reported(monkeypatch):
    install(monkeypatch, FakeResponse({'error': {'message': 'Quota exceeded'}}, status_code=429))
    with pytest.raises(RoutingError, match='429.*Quota exceeded'):
        get_route_options(DENVER, SALT_LAKE)


def test_missing_api_key(settings):
    settings.ORS_API_KEY = ''
    with pytest.raises(RoutingError, match='ORS_API_KEY'):
        get_route_options(DENVER, SALT_LAKE)


def test_results_are_cached(monkeypatch):
    fake = install(monkeypatch, ok(feature(30, 2000), feature(33, 2200), feature(36, 2300)))
    get_route_options(DENVER, BOULDER)
    get_route_options(DENVER, BOULDER)
    assert len(fake.bodies) == 1


def test_timeline_built_from_step_durations():
    feature_with_steps = {
        'geometry': {'coordinates': [[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]]},
        'properties': {
            'summary': {'distance': 222_000, 'duration': 3600},
            'segments': [
                {'steps': [{'way_points': [0, 1], 'duration': 600}]},
                {'steps': [{'way_points': [1, 2], 'duration': 3000}, {'way_points': [2, 2], 'duration': 0}]},
            ],
        },
    }
    route = routing._parse_feature(feature_with_steps)
    assert route.timeline == [0, 600, 3600]


def test_timeline_is_none_without_steps():
    assert routing._parse_feature(feature(30, 2000)).timeline is None


def test_steps_are_requested(monkeypatch):
    fake = install(monkeypatch, ok(feature(30, 2000), feature(33, 2200), feature(36, 2300)))
    get_route_options(DENVER, BOULDER)
    assert fake.bodies[0]['instructions'] is True


def test_geometry_is_converted_to_lat_lon(monkeypatch):
    install(monkeypatch, ok(feature(30, 2000), feature(33, 2200), feature(36, 2300)))
    route = get_route_options(DENVER, BOULDER)[0]
    assert route.geometry[0] == [39.74, -104.99]

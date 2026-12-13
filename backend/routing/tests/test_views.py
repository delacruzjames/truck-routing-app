from datetime import datetime, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from routing import planner, views
from routing.services.geocoding import GeocodingError, Place
from routing.services.routing import Route, RoutingError
from routing.services.weather import HourlyForecast, WeatherError

TRIP = {'origin': 'A', 'destination': 'B', 'load_lb': 30000}


def constant_forecast(wind=5.0, gust=10.0, rain=0.0, snow=0.0):
    start = int((timezone.now() - timedelta(days=1)).timestamp()) // 3600 * 3600
    times = [start + h * 3600 for h in range(24 * 9)]
    n = len(times)
    return HourlyForecast(times, [wind] * n, [gust] * n, [rain] * n, [snow] * n)


@pytest.fixture
def weather(monkeypatch):
    """Every checkpoint gets the same forecast; tests can replace `weather.forecast`."""
    class Stub:
        forecast = constant_forecast()
        calls = []

        def __call__(self, points):
            self.calls.append(points)
            return [self.forecast] * len(points)

    stub = Stub()
    monkeypatch.setattr(planner, 'get_hourly_forecasts', stub)
    return stub


@pytest.fixture
def one_route(monkeypatch):
    monkeypatch.setattr(views, 'geocode', lambda q: Place(q, 39.7, -105.0))
    monkeypatch.setattr(views, 'get_route_options', lambda o, d: [
        Route(geometry=[[0.0, 0.0], [0.0, 2.0]], distance_miles=100, duration_s=7200),
    ])


def post_trip(**overrides):
    return APIClient().post('/api/routes/plan', {**TRIP, **overrides}, format='json')


def test_assess_risk_returns_load_adjusted_level():
    response = APIClient().post(
        '/api/risk/assess',
        {'wind_mph': 40, 'rain_in_hr': 0.05, 'snow_in_hr': 0, 'load_lb': 45000},
        format='json',
    )
    assert response.status_code == 200
    assert response.json()['level'] == 'Severe'


def test_assess_risk_rejects_negative_values():
    response = APIClient().post(
        '/api/risk/assess',
        {'wind_mph': -1, 'rain_in_hr': 0, 'snow_in_hr': 0, 'load_lb': 0},
        format='json',
    )
    assert response.status_code == 400
    assert 'wind_mph' in response.json()


def test_plan_trip_returns_places_and_labeled_routes(monkeypatch, weather):
    places = {'Denver': Place('Denver, CO', 39.74, -104.99), 'Salt Lake City': Place('Salt Lake City, UT', 40.76, -111.89)}
    monkeypatch.setattr(views, 'geocode', lambda q: places[q])
    monkeypatch.setattr(views, 'get_route_options', lambda o, d: [
        Route(geometry=[[39.74, -104.99], [40.76, -111.89]], distance_miles=520.04, duration_s=30000.4),
        Route(geometry=[[39.74, -104.99], [40.76, -111.89]], distance_miles=560, duration_s=32000),
    ])

    response = post_trip(origin='Denver', destination='Salt Lake City')

    assert response.status_code == 200
    body = response.json()
    assert body['origin']['name'] == 'Denver, CO'
    assert body['load_lb'] == 30000
    assert [r['id'] for r in body['routes']] == ['A', 'B']
    assert body['routes'][0]['distance_miles'] == 520.0
    assert body['routes'][0]['duration_s'] == 30000
    assert body['interval_miles'] == 25
    checkpoints = body['routes'][0]['checkpoints']
    assert checkpoints[0]['mile'] == 0
    assert checkpoints[-1]['mile'] == 520.0
    assert len(checkpoints) == 22  # 0, 25, ..., 500, then the destination


def test_all_routes_share_one_batched_forecast_lookup(monkeypatch, weather):
    monkeypatch.setattr(views, 'geocode', lambda q: Place(q, 39.7, -105.0))
    monkeypatch.setattr(views, 'get_route_options', lambda o, d: [
        Route(geometry=[[0.0, 0.0], [0.0, 2.0]], distance_miles=100, duration_s=7200),
        Route(geometry=[[0.0, 0.0], [0.0, 2.0]], distance_miles=50, duration_s=3600),
    ])
    post_trip(interval_miles=50)
    assert len(weather.calls) == 1
    assert len(weather.calls[0]) == 3 + 2  # route A: 0, 50, 100; route B: 0, 50


def test_plan_trip_uses_requested_departure_and_interval(one_route, weather):
    departure = (timezone.now() + timedelta(hours=3)).replace(microsecond=0)

    response = post_trip(departure_time=departure.isoformat(), interval_miles=50)

    assert response.status_code == 200
    checkpoints = response.json()['routes'][0]['checkpoints']
    assert [c['mile'] for c in checkpoints] == [0, 50, 100]
    assert datetime.fromisoformat(checkpoints[-1]['eta']) == departure + timedelta(hours=2)


def test_checkpoints_include_weather_at_eta_and_risk(one_route, weather):
    weather.forecast = constant_forecast(wind=40, gust=55, rain=0.3)

    checkpoint = post_trip(load_lb=45000).json()['routes'][0]['checkpoints'][1]

    assert checkpoint['weather']['wind_mph'] == 40
    assert checkpoint['weather']['gust_mph'] == 55
    assert checkpoint['weather']['rain_in_hr'] == 0.3
    assert checkpoint['risk']['level'] == 'Severe'  # 40 mph + 45,000 lb
    assert checkpoint['risk']['rain'] == 'High'
    assert 'Load 45,000 lb raises wind risk from High to Severe' in checkpoint['risk']['reasons']


def test_response_includes_summaries_and_recommendation(monkeypatch, weather):
    monkeypatch.setattr(views, 'geocode', lambda q: Place(q, 39.7, -105.0))
    monkeypatch.setattr(views, 'get_route_options', lambda o, d: [
        Route(geometry=[[0.0, 0.0], [0.0, 2.0]], distance_miles=100, duration_s=9000),
        Route(geometry=[[0.0, 0.0], [0.0, 2.0]], distance_miles=100, duration_s=7200),
    ])

    body = post_trip().json()

    assert body['recommendation']['route_id'] == 'B'  # same weather, faster
    assert body['recommendation']['ranking'] == ['B', 'A']
    assert 'travel time' in body['recommendation']['reason']
    a, b = body['routes']
    assert (a['rank'], a['recommended']) == (2, False)
    assert (b['rank'], b['recommended']) == (1, True)
    assert b['summary']['miles_by_level']['Low'] == 100
    assert b['summary']['severe_miles'] == 0
    assert b['summary']['worst_level'] == 'Low'


def test_weather_heatmap_returns_hour_by_point_arrays(one_route, monkeypatch):
    from routing import heatmap
    monkeypatch.setattr(heatmap, 'get_hourly_forecasts', lambda points: [constant_forecast()] * len(points))

    response = APIClient().post('/api/weather/heatmap', TRIP, format='json')

    assert response.status_code == 200
    body = response.json()
    assert len(body['hours']) == len(body['risk']) == len(body['wind_mph'])
    assert len(body['risk'][0]) == len(body['points']) > 0


def test_weather_heatmap_requires_load():
    response = APIClient().post('/api/weather/heatmap', {'origin': 'A', 'destination': 'B'}, format='json')
    assert response.status_code == 400
    assert 'load_lb' in response.json()


def test_light_load_is_not_escalated(one_route, weather):
    weather.forecast = constant_forecast(wind=40)
    checkpoint = post_trip(load_lb=20000).json()['routes'][0]['checkpoints'][1]
    assert checkpoint['risk']['level'] == 'High'


@pytest.mark.parametrize('payload, field', [
    ({'interval_miles': 15}, 'interval_miles'),
    ({'departure_time': '2020-01-01T00:00:00Z'}, 'departure_time'),
    ({'departure_time': (timezone.now() + timedelta(days=8)).isoformat()}, 'departure_time'),
    ({'load_lb': -5}, 'load_lb'),
    ({'load_lb': None}, 'load_lb'),
])
def test_plan_trip_rejects_bad_trip_settings(payload, field):
    response = post_trip(**payload)
    assert response.status_code == 400
    assert field in response.json()


def test_load_is_required():
    response = APIClient().post('/api/routes/plan', {'origin': 'A', 'destination': 'B'}, format='json')
    assert response.status_code == 400
    assert 'load_lb' in response.json()


def test_plan_trip_unknown_place_is_400(monkeypatch):
    def fail(query):
        raise GeocodingError(f'Could not find location "{query}"')

    monkeypatch.setattr(views, 'geocode', fail)
    response = post_trip(origin='Nowhere')
    assert response.status_code == 400
    assert 'Could not find' in response.json()['location']


def test_plan_trip_routing_failure_is_502(monkeypatch):
    def fail(origin, destination):
        raise RoutingError('Routing failed (429): Quota exceeded')

    monkeypatch.setattr(views, 'geocode', lambda q: Place(q, 39.7, -105.0))
    monkeypatch.setattr(views, 'get_route_options', fail)
    response = post_trip()
    assert response.status_code == 502
    assert 'Quota exceeded' in response.json()['detail']


def test_weather_failure_is_502(one_route, monkeypatch):
    def fail(points):
        raise WeatherError('Weather service unavailable: timeout')

    monkeypatch.setattr(planner, 'get_hourly_forecasts', fail)
    response = post_trip()
    assert response.status_code == 502
    assert 'Weather service unavailable' in response.json()['detail']

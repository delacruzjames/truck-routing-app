from datetime import datetime, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from routing import views
from routing.services.geocoding import GeocodingError, Place
from routing.services.routing import Route, RoutingError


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


def test_route_options_returns_places_and_labeled_routes(monkeypatch):
    places = {'Denver': Place('Denver, CO', 39.74, -104.99), 'Salt Lake City': Place('Salt Lake City, UT', 40.76, -111.89)}
    monkeypatch.setattr(views, 'geocode', lambda q: places[q])
    monkeypatch.setattr(views, 'get_route_options', lambda o, d: [
        Route(geometry=[[39.74, -104.99], [40.76, -111.89]], distance_miles=520.04, duration_s=30000.4),
        Route(geometry=[[39.74, -104.99], [40.76, -111.89]], distance_miles=560, duration_s=32000),
    ])

    response = APIClient().post(
        '/api/routes/options', {'origin': 'Denver', 'destination': 'Salt Lake City'}, format='json'
    )

    assert response.status_code == 200
    body = response.json()
    assert body['origin']['name'] == 'Denver, CO'
    assert [r['id'] for r in body['routes']] == ['A', 'B']
    assert body['routes'][0]['distance_miles'] == 520.0
    assert body['routes'][0]['duration_s'] == 30000
    assert body['interval_miles'] == 25
    checkpoints = body['routes'][0]['checkpoints']
    assert checkpoints[0]['mile'] == 0
    assert checkpoints[-1]['mile'] == 520.0
    assert len(checkpoints) == 22  # 0, 25, ..., 500, then the destination


def test_route_options_uses_requested_departure_and_interval(monkeypatch):
    monkeypatch.setattr(views, 'geocode', lambda q: Place(q, 39.7, -105.0))
    monkeypatch.setattr(views, 'get_route_options', lambda o, d: [
        Route(geometry=[[0.0, 0.0], [0.0, 2.0]], distance_miles=100, duration_s=7200),
    ])
    departure = (timezone.now() + timedelta(hours=3)).replace(microsecond=0)

    response = APIClient().post(
        '/api/routes/options',
        {'origin': 'A', 'destination': 'B', 'departure_time': departure.isoformat(), 'interval_miles': 50},
        format='json',
    )

    assert response.status_code == 200
    checkpoints = response.json()['routes'][0]['checkpoints']
    assert [c['mile'] for c in checkpoints] == [0, 50, 100]
    assert datetime.fromisoformat(checkpoints[-1]['eta']) == departure + timedelta(hours=2)


@pytest.mark.parametrize('payload, field', [
    ({'interval_miles': 15}, 'interval_miles'),
    ({'departure_time': '2020-01-01T00:00:00Z'}, 'departure_time'),
    ({'departure_time': (timezone.now() + timedelta(days=8)).isoformat()}, 'departure_time'),
])
def test_route_options_rejects_bad_trip_settings(payload, field):
    response = APIClient().post('/api/routes/options', {'origin': 'A', 'destination': 'B', **payload}, format='json')
    assert response.status_code == 400
    assert field in response.json()


def test_route_options_unknown_place_is_400(monkeypatch):
    def fail(query):
        raise GeocodingError(f'Could not find location "{query}"')

    monkeypatch.setattr(views, 'geocode', fail)
    response = APIClient().post('/api/routes/options', {'origin': 'Nowhere', 'destination': 'X'}, format='json')
    assert response.status_code == 400
    assert 'Could not find' in response.json()['location']


def test_route_options_routing_failure_is_502(monkeypatch):
    def fail(origin, destination):
        raise RoutingError('Routing failed (429): Quota exceeded')

    monkeypatch.setattr(views, 'geocode', lambda q: Place(q, 39.7, -105.0))
    monkeypatch.setattr(views, 'get_route_options', fail)
    response = APIClient().post('/api/routes/options', {'origin': 'A', 'destination': 'B'}, format='json')
    assert response.status_code == 502
    assert 'Quota exceeded' in response.json()['detail']

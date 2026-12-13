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

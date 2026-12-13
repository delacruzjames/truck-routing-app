import pytest
import requests

from routing.services import geocoding
from routing.services.geocoding import GeocodingError, geocode

from .conftest import FakeResponse

DENVER_RESULT = [{'display_name': 'Denver, Colorado, United States', 'lat': '39.7392', 'lon': '-104.9903'}]


@pytest.fixture
def calls(monkeypatch):
    calls = []

    def fake_get(url, params, headers, timeout):
        calls.append(params)
        return FakeResponse(DENVER_RESULT if params['q'] == 'Denver' else [])

    monkeypatch.setattr(geocoding.requests, 'get', fake_get)
    return calls


def test_lat_lon_string_skips_network(calls):
    place = geocode(' 39.74, -104.99 ')
    assert place.point == (39.74, -104.99)
    assert calls == []


def test_out_of_range_coordinates_are_rejected(calls):
    with pytest.raises(GeocodingError, match='out of range'):
        geocode('95, 10')


def test_place_name_is_geocoded_and_cached(calls):
    first = geocode('Denver')
    second = geocode('denver')
    assert first.point == (39.7392, -104.9903)
    assert first.name.startswith('Denver')
    assert second == first
    assert len(calls) == 1
    assert calls[0]['countrycodes'] == 'us,ca'


def test_unknown_place_raises(calls):
    with pytest.raises(GeocodingError, match='Could not find'):
        geocode('Nowhereville')


def test_empty_query_raises(calls):
    with pytest.raises(GeocodingError, match='empty'):
        geocode('   ')


def test_network_failure_raises_geocoding_error(monkeypatch):
    def boom(*args, **kwargs):
        raise requests.ConnectionError('down')

    monkeypatch.setattr(geocoding.requests, 'get', boom)
    with pytest.raises(GeocodingError, match='unavailable'):
        geocode('Denver')

from datetime import datetime, timedelta, timezone

import pytest
import requests

from routing.services import weather
from routing.services.weather import HourlyForecast, WeatherError, get_hourly_forecasts, grid_cell

from .conftest import FakeResponse

START = datetime(2026, 12, 14, 0, 0, tzinfo=timezone.utc)
HOURS = 48


def hourly_payload(wind_base=10.0):
    times = [int((START + timedelta(hours=h)).timestamp()) for h in range(HOURS)]
    return {
        'hourly': {
            'time': times,
            'wind_speed_10m': [wind_base + h for h in range(HOURS)],
            'wind_gusts_10m': [wind_base + h + 10 for h in range(HOURS)],
            'rain': [0.01 * h for h in range(HOURS)],
            'snowfall': [None] * HOURS,
        }
    }


@pytest.fixture
def open_meteo(monkeypatch):
    """Fake Open-Meteo: one location returns an object, several return a list (like the real API)."""
    class Fake:
        calls = []

        def __call__(self, url, params, timeout):
            self.calls.append(params)
            count = len(params['latitude'].split(','))
            locations = [hourly_payload(wind_base=10.0 * (i + 1)) for i in range(count)]
            return FakeResponse(locations[0] if count == 1 else locations)

    fake = Fake()
    monkeypatch.setattr(weather.requests, 'get', fake)
    return fake


def forecast():
    return weather._parse_location(hourly_payload())


def test_nearest_hour_is_used():
    f = forecast()
    assert f.at(START + timedelta(hours=5, minutes=29)).time == START + timedelta(hours=5)
    assert f.at(START + timedelta(hours=5, minutes=31)).time == START + timedelta(hours=6)


def test_sample_values_for_that_hour():
    sample = forecast().at(START + timedelta(hours=3))
    assert sample.wind_mph == 13
    assert sample.gust_mph == 23
    assert sample.rain_in_hr == pytest.approx(0.03)


def test_missing_values_are_treated_as_zero():
    assert forecast().at(START).snow_in_hr == 0.0


def test_eta_outside_forecast_range_raises():
    with pytest.raises(WeatherError, match='No forecast'):
        forecast().at(START + timedelta(hours=HOURS + 2))


def test_grid_cell_snaps_nearby_points_together():
    assert grid_cell(39.7392, -104.9903) == grid_cell(39.7401, -104.9921) == (39.75, -105.0)


def test_requests_use_us_units_and_unix_time(open_meteo):
    get_hourly_forecasts([(39.74, -104.99)])
    params = open_meteo.calls[0]
    assert params['wind_speed_unit'] == 'mph'
    assert params['precipitation_unit'] == 'inch'
    assert params['timeformat'] == 'unixtime'
    assert params['hourly'] == 'wind_speed_10m,wind_gusts_10m,rain,snowfall'


def test_results_keep_input_order_and_share_cells(open_meteo):
    points = [(39.74, -104.99), (40.76, -111.89), (39.741, -104.991)]
    results = get_hourly_forecasts(points)
    assert len(open_meteo.calls) == 1
    assert len(open_meteo.calls[0]['latitude'].split(',')) == 2  # first and third share a cell
    assert results[0] is results[2]
    assert results[0].wind_mph[0] == 10
    assert results[1].wind_mph[0] == 20


def test_large_requests_are_chunked(open_meteo):
    points = [(30 + i * 0.1, -100.0) for i in range(weather.LOCATIONS_PER_REQUEST + 5)]
    assert len(get_hourly_forecasts(points)) == len(points)
    # Chunks are fetched in parallel, so calls may arrive in any order.
    assert sorted(len(c['latitude'].split(',')) for c in open_meteo.calls) == [5, weather.LOCATIONS_PER_REQUEST]


def test_forecasts_are_cached(open_meteo):
    get_hourly_forecasts([(39.74, -104.99)])
    get_hourly_forecasts([(39.74, -104.99), (40.76, -111.89)])
    assert [len(c['latitude'].split(',')) for c in open_meteo.calls] == [1, 1]


def test_network_failure_raises_weather_error(monkeypatch):
    def boom(*args, **kwargs):
        raise requests.ConnectionError('down')

    monkeypatch.setattr(weather.requests, 'get', boom)
    with pytest.raises(WeatherError, match='unavailable'):
        get_hourly_forecasts([(39.74, -104.99)])


def test_mismatched_location_count_raises(monkeypatch):
    monkeypatch.setattr(weather.requests, 'get', lambda url, params, timeout: FakeResponse([hourly_payload()]))
    with pytest.raises(WeatherError, match='unexpected number'):
        get_hourly_forecasts([(39.74, -104.99), (40.76, -111.89)])


def test_empty_forecast_raises():
    with pytest.raises(WeatherError):
        HourlyForecast([], [], [], [], []).at(START)

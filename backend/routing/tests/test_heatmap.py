from datetime import datetime, timedelta, timezone

import pytest

from routing import heatmap
from routing.heatmap import build_heatmap, corridor_points, grid_spacing
from routing.services.routing import Route
from routing.services.weather import HourlyForecast

START = datetime(2026, 12, 14, 0, 0, tzinfo=timezone.utc)
# About 207 miles due east along latitude 40.
ROUTE = Route(geometry=[[40.0, -105.0 + i * 0.04] for i in range(101)], distance_miles=210, duration_s=4 * 3600)


def forecast(wind=10.0, hours=72):
    times = [int((START + timedelta(hours=h)).timestamp()) for h in range(hours)]
    return HourlyForecast(
        times=times,
        wind_mph=[wind + h for h in range(hours)],
        gust_mph=[wind] * hours,
        rain_in_hr=[0.0] * hours,
        snow_in_hr=[0.0] * hours,
    )


@pytest.fixture
def stub_forecasts(monkeypatch):
    calls = []

    def fake(points):
        calls.append(points)
        return [forecast() for _ in points]

    monkeypatch.setattr(heatmap, 'get_hourly_forecasts', fake)
    return calls


def test_grid_spacing_scales_with_trip_and_is_clamped():
    assert grid_spacing([ROUTE]) == heatmap.MIN_SPACING_MILES  # 210 / 40 is below the minimum
    assert grid_spacing([Route([[0, 0], [0, 1]], 800, 1)]) == 20
    assert grid_spacing([Route([[0, 0], [0, 1]], 3000, 1)]) == heatmap.MAX_SPACING_MILES


def test_corridor_covers_a_band_on_both_sides_without_duplicates():
    spacing = 10
    points = corridor_points([ROUTE], spacing)
    assert len(points) == len({tuple(p) for p in points})
    lats = [lat for lat, _ in points]
    band = heatmap.SIDE_STEPS * spacing / heatmap.MILES_PER_DEGREE_LAT
    assert min(lats) == pytest.approx(40.0 - band, abs=0.1)
    assert max(lats) == pytest.approx(40.0 + band, abs=0.1)
    # 5 rows across, about 21 columns along the route.
    assert 90 <= len(points) <= 120


def test_overlapping_routes_share_grid_points():
    one = corridor_points([ROUTE], 10)
    both = corridor_points([ROUTE, ROUTE], 10)
    assert both == one


def test_heatmap_starts_at_the_departure_hour_and_spans_48_hours(stub_forecasts):
    result = build_heatmap([ROUTE], START + timedelta(hours=2, minutes=40), load_lb=10000)
    assert len(stub_forecasts) == 1  # one batched lookup for the whole corridor
    assert result['hours'][0] == (START + timedelta(hours=2)).isoformat()
    assert len(result['hours']) == heatmap.HOURS + 1
    assert len(result['risk']) == len(result['wind_mph']) == heatmap.HOURS + 1
    assert all(len(row) == len(result['points']) for row in result['risk'])
    assert result['wind_mph'][0][0] == 12  # wind at hour 2 of the fake forecast


def test_heatmap_risk_is_load_adjusted(stub_forecasts):
    # Fake wind is 10 + hour: hour 30 is 40 mph (High), which a 42,000 lb load raises to Severe.
    light = build_heatmap([ROUTE], START, load_lb=10000)
    heavy = build_heatmap([ROUTE], START, load_lb=42000)
    assert light['risk'][30][0] == 2
    assert heavy['risk'][30][0] == 3
    assert heavy['risk'][0][0] == 0


def test_heatmap_is_shorter_near_the_end_of_the_forecast(stub_forecasts):
    result = build_heatmap([ROUTE], START + timedelta(hours=60), load_lb=10000)
    assert len(result['hours']) == 12  # only hours 60..71 exist

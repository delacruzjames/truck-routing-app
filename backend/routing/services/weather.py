"""Hourly forecasts from Open-Meteo, batched and cached by grid cell.

Points are snapped to a ~0.05 degree grid (about 3-4 miles). Nearby checkpoints
on different routes share a cell, so one forecast serves all of them, and the
cache stays useful across repeated plans. Forecast models are only a few
kilometres in resolution, so snapping loses no real detail.

Open-Meteo accepts many locations per request; we send them in chunks to keep
URLs short. Rain and snowfall are hourly totals (inches over the preceding
hour), which is the in/hr rate the risk table uses.
"""

import bisect
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone

import requests
from django.core.cache import cache

OPEN_METEO_URL = 'https://api.open-meteo.com/v1/forecast'
HOURLY_FIELDS = ('wind_speed_10m', 'wind_gusts_10m', 'rain', 'snowfall')
FORECAST_DAYS = 8
GRID_DEGREES = 0.05
LOCATIONS_PER_REQUEST = 50
PARALLEL_REQUESTS = 4
CACHE_SECONDS = 60 * 30
HOUR_SECONDS = 3600


class WeatherError(Exception):
    pass


@dataclass(frozen=True)
class WeatherSample:
    time: datetime
    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float

    def to_dict(self):
        return {
            'time': self.time.isoformat(),
            'wind_mph': round(self.wind_mph, 1),
            'gust_mph': round(self.gust_mph, 1),
            'rain_in_hr': round(self.rain_in_hr, 3),
            'snow_in_hr': round(self.snow_in_hr, 3),
        }


@dataclass(frozen=True)
class HourlyForecast:
    times: list  # unix seconds, one per hour, ascending
    wind_mph: list
    gust_mph: list
    rain_in_hr: list
    snow_in_hr: list

    def at(self, when):
        """Forecast for the hour nearest to `when`."""
        target = when.timestamp()
        if not self.times or not (self.times[0] - HOUR_SECONDS <= target <= self.times[-1] + HOUR_SECONDS):
            raise WeatherError(f'No forecast available for {when.isoformat()}')
        i = bisect.bisect_left(self.times, target)
        if i == len(self.times) or (i > 0 and target - self.times[i - 1] < self.times[i] - target):
            i -= 1
        return WeatherSample(
            time=datetime.fromtimestamp(self.times[i], tz=timezone.utc),
            wind_mph=self.wind_mph[i],
            gust_mph=self.gust_mph[i],
            rain_in_hr=self.rain_in_hr[i],
            snow_in_hr=self.snow_in_hr[i],
        )


def grid_cell(lat, lon):
    return (round(round(lat / GRID_DEGREES) * GRID_DEGREES, 4), round(round(lon / GRID_DEGREES) * GRID_DEGREES, 4))


def _cache_key(cell):
    return f'forecast:{cell[0]}:{cell[1]}'


def _values(hourly, field):
    # Open-Meteo uses null for hours a model doesn't cover; treat as no weather.
    return [v if v is not None else 0.0 for v in hourly[field]]


def _parse_location(location):
    hourly = location['hourly']
    return HourlyForecast(
        times=hourly['time'],
        wind_mph=_values(hourly, 'wind_speed_10m'),
        gust_mph=_values(hourly, 'wind_gusts_10m'),
        rain_in_hr=_values(hourly, 'rain'),
        snow_in_hr=_values(hourly, 'snowfall'),
    )


def _fetch(cells):
    try:
        response = requests.get(
            OPEN_METEO_URL,
            params={
                'latitude': ','.join(str(lat) for lat, _ in cells),
                'longitude': ','.join(str(lon) for _, lon in cells),
                'hourly': ','.join(HOURLY_FIELDS),
                'wind_speed_unit': 'mph',
                'precipitation_unit': 'inch',
                'timeformat': 'unixtime',
                'timezone': 'GMT',
                'forecast_days': FORECAST_DAYS,
            },
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise WeatherError(f'Weather service unavailable: {exc}') from exc

    locations = payload if isinstance(payload, list) else [payload]
    if len(locations) != len(cells):
        raise WeatherError('Weather service returned an unexpected number of locations')
    return [_parse_location(loc) for loc in locations]


def get_hourly_forecasts(points):
    """Return an HourlyForecast for each (lat, lon) point, in the same order."""
    cells = [grid_cell(lat, lon) for lat, lon in points]
    forecasts = {}
    missing = []
    for cell in dict.fromkeys(cells):
        cached = cache.get(_cache_key(cell))
        if cached is not None:
            forecasts[cell] = cached
        else:
            missing.append(cell)

    chunks = [missing[i:i + LOCATIONS_PER_REQUEST] for i in range(0, len(missing), LOCATIONS_PER_REQUEST)]
    with ThreadPoolExecutor(max_workers=PARALLEL_REQUESTS) as pool:
        for chunk, results in zip(chunks, pool.map(_fetch, chunks)):
            for cell, forecast in zip(chunk, results):
                forecasts[cell] = forecast
                cache.set(_cache_key(cell), forecast, CACHE_SECONDS)

    return [forecasts[cell] for cell in cells]

"""Weather heatmap over the trip corridor for the next 48 forecast hours.

The corridor is a regular grid of points covering every route plus a band on
either side, so the map shows weather the truck is driving toward, not just on
the line. Grid spacing grows with trip length to keep the point count (and the
number of forecast lookups) bounded. Each point gets the load-adjusted risk
level and the sustained wind for every hour, sent as compact hour-by-point
arrays so the slider can switch hours in the browser without new requests.
"""

import bisect
import math
from datetime import datetime, timezone

from .checkpoints import point_at, route_miles
from .geo import bearing_degrees, destination_point
from .risk import assess_checkpoint
from .services.weather import get_hourly_forecasts

HOURS = 48
MIN_SPACING_MILES = 8
MAX_SPACING_MILES = 30
SAMPLES_PER_ROUTE = 40
# Grid columns on each side of the route; 2 means a band about 2 spacings wide either side.
SIDE_STEPS = 2
MILES_PER_DEGREE_LAT = 69.0


def grid_spacing(routes):
    longest = max(route.distance_miles for route in routes)
    return min(max(longest / SAMPLES_PER_ROUTE, MIN_SPACING_MILES), MAX_SPACING_MILES)


def _points_along(route, spacing):
    """Points every `spacing` miles along the route, with the local direction of travel."""
    miles = route_miles(route)
    total = miles[-1]
    samples = []
    j = 0
    mile = 0.0
    while mile <= total:
        while j < len(miles) - 2 and miles[j + 1] < mile:
            j += 1
        samples.append((point_at(route.geometry, miles, j, mile), bearing_degrees(route.geometry[j], route.geometry[j + 1])))
        mile += spacing
    return samples


def corridor_points(routes, spacing):
    """Grid cell centers within SIDE_STEPS spacings of any route, without duplicates."""
    if not routes:
        return []
    mean_lat = sum(lat for route in routes for lat, _ in route.geometry[::50]) / sum(
        len(route.geometry[::50]) for route in routes
    )
    dlat = spacing / MILES_PER_DEGREE_LAT
    dlon = dlat / max(math.cos(math.radians(mean_lat)), 0.2)

    cells = {}
    for route in routes:
        if len(route.geometry) < 2:
            continue
        for (lat, lon), heading in _points_along(route, spacing):
            for step in range(-SIDE_STEPS, SIDE_STEPS + 1):
                if step:
                    lat2, lon2 = destination_point((lat, lon), heading + (90 if step > 0 else -90), abs(step) * spacing)
                else:
                    lat2, lon2 = lat, lon
                key = (round(lat2 / dlat), round(lon2 / dlon))
                cells.setdefault(key, [round(key[0] * dlat, 4), round(key[1] * dlon, 4)])
    return list(cells.values())


def build_heatmap(routes, departure, load_lb):
    spacing = grid_spacing(routes)
    points = corridor_points(routes, spacing)
    forecasts = get_hourly_forecasts(points)

    # Hour 0 is the forecast hour containing the departure time.
    start = departure.timestamp() // 3600 * 3600
    times = forecasts[0].times if forecasts else []
    first = bisect.bisect_left(times, start)
    hours = times[first:first + HOURS + 1]

    risk, wind = [], []
    for t in hours:
        risk_row, wind_row = [], []
        for forecast in forecasts:
            i = bisect.bisect_left(forecast.times, t)
            w, r, s = forecast.wind_mph[i], forecast.rain_in_hr[i], forecast.snow_in_hr[i]
            risk_row.append(int(assess_checkpoint(w, r, s, load_lb).level))
            wind_row.append(round(w))
        risk.append(risk_row)
        wind.append(wind_row)

    return {
        'spacing_miles': round(spacing, 1),
        'hours': [datetime.fromtimestamp(t, tz=timezone.utc).isoformat() for t in hours],
        'points': points,
        'risk': risk,
        'wind_mph': wind,
    }

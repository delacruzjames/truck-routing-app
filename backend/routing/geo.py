"""Small spherical-geometry helpers. Points are (lat, lon) in degrees."""

import math

EARTH_RADIUS_MILES = 3958.8


def haversine_miles(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(h))


def bearing_degrees(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    y = math.sin(lon2 - lon1) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def destination_point(origin, bearing_deg, distance_miles):
    lat1, lon1 = map(math.radians, origin)
    brng = math.radians(bearing_deg)
    d = distance_miles / EARTH_RADIUS_MILES
    lat2 = math.asin(math.sin(lat1) * math.cos(d) + math.cos(lat1) * math.sin(d) * math.cos(brng))
    lon2 = lon1 + math.atan2(
        math.sin(brng) * math.sin(d) * math.cos(lat1),
        math.cos(d) - math.sin(lat1) * math.sin(lat2),
    )
    return (math.degrees(lat2), (math.degrees(lon2) + 540) % 360 - 180)


def cumulative_miles(points):
    """Distance from the first point to each point along the line."""
    totals = [0.0]
    for prev, cur in zip(points, points[1:]):
        totals.append(totals[-1] + haversine_miles(prev, cur))
    return totals


def midpoint(a, b):
    return destination_point(a, bearing_degrees(a, b), haversine_miles(a, b) / 2)

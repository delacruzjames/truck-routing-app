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


def _offset_sq(p, a, b, lon_scale):
    """Squared distance (in degrees of latitude) from p to segment a-b, on a locally flat projection."""
    px, py = p[1] * lon_scale, p[0]
    ax, ay = a[1] * lon_scale, a[0]
    bx, by = b[1] * lon_scale, b[0]
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    t = 0.0 if length_sq == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
    ex, ey = ax + t * dx - px, ay + t * dy - py
    return ex * ex + ey * ey


def simplify(points, tolerance_deg=0.00015, precision=5):
    """Douglas-Peucker line simplification, keeping the endpoints.

    The default tolerance is about 15 m, below what a map can show at street zoom.
    Iterative rather than recursive, so long routes can't hit the recursion limit.
    """
    if len(points) < 3:
        return [[round(lat, precision), round(lon, precision)] for lat, lon in points]
    lon_scale = math.cos(math.radians(sum(p[0] for p in points) / len(points)))
    tolerance_sq = tolerance_deg ** 2
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        farthest, max_sq = None, tolerance_sq
        for i in range(start + 1, end):
            d = _offset_sq(points[i], points[start], points[end], lon_scale)
            if d > max_sq:
                farthest, max_sq = i, d
        if farthest is not None:
            keep[farthest] = True
            stack += [(start, farthest), (farthest, end)]
    return [[round(lat, precision), round(lon, precision)] for (lat, lon), k in zip(points, keep) if k]

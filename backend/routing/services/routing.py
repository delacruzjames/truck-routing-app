"""Fetch up to three truck route options from OpenRouteService.

ORS only returns native alternative routes for short trips (roughly under
100 km), which rules out most truck journeys. For longer trips we build
alternatives ourselves: route through a via-point pushed sideways from the
middle of the trip, once to the left and once to the right. Detours that end
up nearly identical to an existing route are discarded.
"""

import hashlib
import json
from dataclasses import dataclass

import requests
from django.conf import settings
from django.core.cache import cache

from ..geo import bearing_degrees, cumulative_miles, destination_point, haversine_miles, midpoint, simplify

ORS_URL = 'https://api.heigit.org/openrouteservice/v2/directions/driving-hgv/geojson'
METERS_PER_MILE = 1609.344
TARGET_ROUTES = 3
NATIVE_ALTERNATIVES_MAX_MILES = 55
# Sideways offsets for via-points, as a fraction of the straight-line trip distance.
DETOUR_OFFSETS = (0.15, -0.15, 0.3, -0.3, 0.45, -0.45)
DETOUR_MIN_MILES = 8
DETOUR_MAX_MILES = 80
DUPLICATE_DISTANCE_RATIO = 0.015
# A via-point near a dead-end road makes the route drive out and back on the same road.
MAX_BACKTRACK_RATIO = 0.03
MAX_DETOUR_SLOWDOWN = 2.0
CACHE_SECONDS = 60 * 60


class RoutingError(Exception):
    pass


@dataclass(frozen=True)
class Route:
    geometry: list  # [[lat, lon], ...]
    distance_miles: float
    duration_s: float
    # Seconds from departure to reach each geometry point. None means assume constant speed.
    timeline: list | None = None

    def to_dict(self):
        return {
            'distance_miles': round(self.distance_miles, 1),
            'duration_s': round(self.duration_s),
            # Display copy only; checkpoints and ETAs use the full-detail line.
            'geometry': simplify(self.geometry),
        }


def _request(points, **options):
    if not settings.ORS_API_KEY:
        raise RoutingError('ORS_API_KEY is not configured')

    body = {
        'coordinates': [[lon, lat] for lat, lon in points],
        # Steps carry per-stretch durations, which give realistic ETAs (highway vs city speed).
        'instructions': True,
        # -1 lets ORS snap each point to the nearest road, however far away.
        'radiuses': [-1] * len(points),
        **options,
    }
    try:
        response = requests.post(
            ORS_URL,
            json=body,
            headers={'Authorization': settings.ORS_API_KEY},
            timeout=20,
        )
    except requests.RequestException as exc:
        raise RoutingError(f'Routing service unavailable: {exc}') from exc

    if response.status_code != 200:
        try:
            message = response.json()['error']['message']
        except (ValueError, KeyError, TypeError):
            message = response.text[:200]
        raise RoutingError(f'Routing failed ({response.status_code}): {message}')

    return [_parse_feature(f) for f in response.json().get('features', [])]


def _parse_feature(feature):
    properties = feature['properties']
    summary = properties.get('summary', {})
    geometry = [[lat, lon] for lon, lat in feature['geometry']['coordinates']]
    steps = [step for segment in properties.get('segments', []) for step in segment.get('steps', [])]
    return Route(
        geometry=geometry,
        distance_miles=summary.get('distance', 0) / METERS_PER_MILE,
        duration_s=summary.get('duration', 0),
        timeline=_timeline_from_steps(geometry, steps),
    )


def _timeline_from_steps(geometry, steps):
    """Spread each step's duration over its geometry points in proportion to distance.

    Each ORS step covers geometry indices way_points[0]..way_points[1] and has
    its own duration, so slow city streets and fast highways keep their speeds.
    """
    if not steps or len(geometry) < 2:
        return None

    miles = cumulative_miles(geometry)
    timeline = [None] * len(geometry)
    timeline[0] = 0.0
    elapsed = 0.0
    for step in steps:
        start, end = step['way_points']
        start_mile, span = miles[start], miles[end] - miles[start]
        for i in range(start + 1, end + 1):
            fraction = (miles[i] - start_mile) / span if span > 0 else (i - start) / (end - start)
            timeline[i] = elapsed + step['duration'] * fraction
        elapsed += step['duration']

    if any(t is None for t in timeline):
        return None
    return timeline


def _is_duplicate(route, existing):
    return any(
        abs(route.distance_miles - other.distance_miles) <= DUPLICATE_DISTANCE_RATIO * other.distance_miles
        for other in existing
    )


def _backtrack_ratio(route):
    """Share of geometry points the route has already passed through earlier."""
    seen = set()
    repeats = 0
    for lat, lon in route.geometry:
        key = (round(lat, 5), round(lon, 5))
        if key in seen:
            repeats += 1
        seen.add(key)
    return repeats / len(route.geometry) if route.geometry else 0.0


def _is_reasonable_detour(route, fastest):
    return (
        _backtrack_ratio(route) <= MAX_BACKTRACK_RATIO
        and route.duration_s <= MAX_DETOUR_SLOWDOWN * fastest.duration_s
    )


def _detour_via_points(origin, destination):
    trip_miles = haversine_miles(origin, destination)
    center = midpoint(origin, destination)
    heading = bearing_degrees(origin, destination)
    for fraction in DETOUR_OFFSETS:
        offset = min(max(abs(fraction) * trip_miles, DETOUR_MIN_MILES), DETOUR_MAX_MILES)
        side = 90 if fraction > 0 else -90
        yield destination_point(center, heading + side, offset)


def get_route_options(origin, destination, count=TARGET_ROUTES):
    """Return up to `count` distinct routes between two (lat, lon) points, fastest first."""
    cache_key = 'routes:' + hashlib.sha1(json.dumps([origin, destination, count]).encode()).hexdigest()
    cached = cache.get(cache_key)
    if cached:
        return cached

    routes = []

    def add_unique(candidates):
        for candidate in candidates:
            if not _is_duplicate(candidate, routes):
                routes.append(candidate)

    if haversine_miles(origin, destination) <= NATIVE_ALTERNATIVES_MAX_MILES:
        add_unique(_request(
            [origin, destination],
            alternative_routes={'target_count': count, 'weight_factor': 1.6, 'share_factor': 0.6},
        ))
    else:
        add_unique(_request([origin, destination]))

    if not routes:
        raise RoutingError('No route found between these locations')

    fastest = min(routes, key=lambda r: r.duration_s)
    for via in _detour_via_points(origin, destination):
        if len(routes) >= count:
            break
        try:
            candidates = _request([origin, via, destination])
        except RoutingError:
            continue  # e.g. the via-point landed in a lake or across a border
        add_unique(c for c in candidates if _is_reasonable_detour(c, fastest))

    routes = sorted(routes[:count], key=lambda r: r.duration_s)
    cache.set(cache_key, routes, CACHE_SECONDS)
    return routes

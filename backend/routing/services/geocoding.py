"""Turn a place name (or a "lat, lon" string) into coordinates using Nominatim."""

import hashlib
import re
from dataclasses import dataclass

import requests
from django.core.cache import cache

NOMINATIM_URL = 'https://nominatim.openstreetmap.org/search'
# Nominatim's usage policy requires an identifying User-Agent.
USER_AGENT = 'weather-aware-truck-routing/1.0'
COUNTRY_CODES = 'us,ca'
CACHE_SECONDS = 60 * 60 * 24
COORDINATES_RE = re.compile(r'^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$')


class GeocodingError(Exception):
    pass


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float

    @property
    def point(self):
        return (self.lat, self.lon)

    def to_dict(self):
        return {'name': self.name, 'lat': self.lat, 'lon': self.lon}


def _parse_coordinates(query):
    match = COORDINATES_RE.match(query)
    if not match:
        return None
    lat, lon = float(match.group(1)), float(match.group(2))
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise GeocodingError(f'Coordinates out of range: "{query}"')
    return Place(name=f'{lat:.5f}, {lon:.5f}', lat=lat, lon=lon)


def geocode(query):
    query = query.strip()
    if not query:
        raise GeocodingError('Location is empty')

    place = _parse_coordinates(query)
    if place:
        return place

    cache_key = 'geocode:' + hashlib.sha1(query.lower().encode()).hexdigest()
    cached = cache.get(cache_key)
    if cached:
        return cached

    try:
        response = requests.get(
            NOMINATIM_URL,
            params={'q': query, 'format': 'jsonv2', 'limit': 1, 'countrycodes': COUNTRY_CODES},
            headers={'User-Agent': USER_AGENT},
            timeout=10,
        )
        response.raise_for_status()
        results = response.json()
    except requests.RequestException as exc:
        raise GeocodingError(f'Geocoding service unavailable: {exc}') from exc

    if not results:
        raise GeocodingError(f'Could not find location "{query}"')

    top = results[0]
    place = Place(name=top['display_name'], lat=float(top['lat']), lon=float(top['lon']))
    cache.set(cache_key, place, CACHE_SECONDS)
    return place

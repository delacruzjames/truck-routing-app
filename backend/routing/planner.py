"""Combine routes, checkpoints, forecasts and risk into one trip plan."""

from dataclasses import dataclass

from .checkpoints import Checkpoint, build_checkpoints
from .risk import CheckpointRisk, assess_checkpoint
from .services.routing import Route
from .services.weather import WeatherSample, get_hourly_forecasts

ROUTE_IDS = 'ABC'


@dataclass(frozen=True)
class PlannedCheckpoint:
    checkpoint: Checkpoint
    weather: WeatherSample
    risk: CheckpointRisk

    def to_dict(self):
        return {**self.checkpoint.to_dict(), 'weather': self.weather.to_dict(), 'risk': self.risk.to_dict()}


@dataclass(frozen=True)
class PlannedRoute:
    id: str
    route: Route
    checkpoints: list

    def to_dict(self):
        return {
            'id': self.id,
            **self.route.to_dict(),
            'checkpoints': [c.to_dict() for c in self.checkpoints],
        }


def plan_routes(routes, departure, interval_miles, load_lb):
    """Score every checkpoint of every route using the forecast at its ETA."""
    checkpoints_per_route = [build_checkpoints(route, departure, interval_miles) for route in routes]
    all_checkpoints = [c for checkpoints in checkpoints_per_route for c in checkpoints]
    # One batched lookup for all routes; nearby checkpoints share a forecast cell.
    forecasts = iter(get_hourly_forecasts([(c.lat, c.lon) for c in all_checkpoints]))

    planned = []
    for route_id, route, checkpoints in zip(ROUTE_IDS, routes, checkpoints_per_route):
        scored = []
        for checkpoint in checkpoints:
            weather = next(forecasts).at(checkpoint.eta)
            risk = assess_checkpoint(weather.wind_mph, weather.rain_in_hr, weather.snow_in_hr, load_lb)
            scored.append(PlannedCheckpoint(checkpoint, weather, risk))
        planned.append(PlannedRoute(route_id, route, scored))
    return planned

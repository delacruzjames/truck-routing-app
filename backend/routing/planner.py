"""Combine routes, checkpoints, forecasts and risk into one trip plan."""

from dataclasses import dataclass

from .checkpoints import Checkpoint, build_checkpoints
from .recommendation import Recommendation, RouteSummary, recommend, summarize_route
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
    summary: RouteSummary

    def to_dict(self, recommendation):
        return {
            'id': self.id,
            **self.route.to_dict(),
            'summary': self.summary.to_dict(),
            'rank': recommendation.ranking.index(self.id) + 1,
            'recommended': self.id == recommendation.route_id,
            'checkpoints': [c.to_dict() for c in self.checkpoints],
        }


@dataclass(frozen=True)
class TripPlan:
    routes: list
    recommendation: Recommendation

    def to_dict(self):
        return {
            'recommendation': self.recommendation.to_dict(),
            'routes': [route.to_dict(self.recommendation) for route in self.routes],
        }


def plan_routes(routes, departure, interval_miles, load_lb):
    """Score every checkpoint of every route using the forecast at its ETA, then rank the routes."""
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
        summary = summarize_route(
            route_id,
            route.distance_miles,
            route.duration_s,
            [(c.checkpoint.segment_miles, c.risk.level) for c in scored],
        )
        planned.append(PlannedRoute(route_id, route, scored, summary))

    return TripPlan(planned, recommend([p.summary for p in planned]))

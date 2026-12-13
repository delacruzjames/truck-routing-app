"""Summarize each route's risk and pick the recommended one.

Ranking follows the assessment's priority list, compared in order:

1. Fewest Severe miles
2. Fewest High miles
3. Lowest average risk
4. Shortest travel time

No Travel is beyond Severe, so No Travel miles count as Severe miles, and any
route with a No Travel stretch ranks after every route without one. Miles are
the checkpoints' segment miles, so they add up to the route distance. Average
risk is the mile-weighted mean of checkpoint risk scores (Low = 0 ... No
Travel = 4). Miles and averages are rounded before comparing so that float
noise doesn't decide a tie.
"""

from dataclasses import dataclass

from .risk import RiskLevel

MILES_PRECISION = 1
AVERAGE_PRECISION = 2


@dataclass(frozen=True)
class RouteSummary:
    route_id: str
    distance_miles: float
    duration_s: float
    miles_by_level: dict  # RiskLevel -> miles
    average_risk: float
    worst_level: RiskLevel

    @property
    def no_travel_miles(self):
        return self.miles_by_level[RiskLevel.NO_TRAVEL]

    @property
    def severe_miles(self):
        """Severe or worse."""
        return self.miles_by_level[RiskLevel.SEVERE] + self.no_travel_miles

    @property
    def high_miles(self):
        return self.miles_by_level[RiskLevel.HIGH]

    def rank_key(self):
        return (
            self.no_travel_miles > 0,
            round(self.severe_miles, MILES_PRECISION),
            round(self.high_miles, MILES_PRECISION),
            round(self.average_risk, AVERAGE_PRECISION),
            self.duration_s,
        )

    def to_dict(self):
        return {
            'miles_by_level': {level.label: round(miles, 1) for level, miles in self.miles_by_level.items()},
            'severe_miles': round(self.severe_miles, 1),
            'high_miles': round(self.high_miles, 1),
            'no_travel_miles': round(self.no_travel_miles, 1),
            'average_risk': round(self.average_risk, AVERAGE_PRECISION),
            'worst_level': self.worst_level.label,
        }


@dataclass(frozen=True)
class Recommendation:
    route_id: str
    ranking: list  # route ids, best first
    reason: str
    warning: str | None

    def to_dict(self):
        return {'route_id': self.route_id, 'ranking': self.ranking, 'reason': self.reason, 'warning': self.warning}


def summarize_route(route_id, distance_miles, duration_s, scored_checkpoints):
    """`scored_checkpoints` is a list of (segment_miles, RiskLevel)."""
    miles_by_level = {level: 0.0 for level in RiskLevel}
    for segment_miles, level in scored_checkpoints:
        miles_by_level[level] += segment_miles

    total = sum(miles_by_level.values())
    average = sum(int(level) * miles for level, miles in miles_by_level.items()) / total if total else 0.0
    worst = max((level for _, level in scored_checkpoints), default=RiskLevel.LOW)
    return RouteSummary(route_id, distance_miles, duration_s, miles_by_level, average, worst)


def _hours(seconds):
    hours, minutes = divmod(round(seconds / 60), 60)
    return f'{hours} h {minutes:02d} min'


def _explain(best, runner_up):
    if runner_up is None:
        return f'Route {best.route_id} is the only route available.'

    b, r = best.rank_key(), runner_up.rank_key()
    name, other = f'Route {best.route_id}', f'Route {runner_up.route_id}'
    if b[0] != r[0]:
        return f'{name} avoids No Travel conditions that {other} runs into.'
    if b[1] != r[1]:
        return f'{name} has the fewest Severe miles ({best.severe_miles:.0f} vs {runner_up.severe_miles:.0f} on {other}).'
    if b[2] != r[2]:
        return (
            f'{name} ties on Severe miles and has the fewest High miles '
            f'({best.high_miles:.0f} vs {runner_up.high_miles:.0f} on {other}).'
        )
    if b[3] != r[3]:
        return (
            f'{name} ties on Severe and High miles and has the lowest average risk '
            f'({best.average_risk:.2f} vs {runner_up.average_risk:.2f} on {other}).'
        )
    return (
        f'Routes tie on weather risk, so {name} wins on travel time '
        f'({_hours(best.duration_s)} vs {_hours(runner_up.duration_s)} on {other}).'
    )


def recommend(summaries):
    if not summaries:
        raise ValueError('No routes to recommend')

    ranked = sorted(summaries, key=lambda s: s.rank_key())
    best = ranked[0]
    warning = None
    if best.no_travel_miles > 0:
        warning = 'Every route crosses No Travel conditions. Consider delaying departure.'
    elif best.severe_miles > 0:
        warning = 'Every route has Severe weather along it. Drive with extreme caution or delay departure.'

    return Recommendation(
        route_id=best.route_id,
        ranking=[s.route_id for s in ranked],
        reason=_explain(best, ranked[1] if len(ranked) > 1 else None),
        warning=warning,
    )

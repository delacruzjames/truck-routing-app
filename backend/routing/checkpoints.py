"""Place weather checkpoints every N miles along a route and estimate arrival times.

Mileage is measured along the route line and scaled so the last checkpoint
matches the routing provider's reported distance. Arrival times come from the
route's timeline (seconds to reach each geometry point), interpolated between
points; without a timeline we assume a constant average speed.

Each checkpoint also "represents" a stretch of road: from halfway back to the
previous checkpoint to halfway forward to the next. These segment miles add up
to the full route distance and are what the recommendation step counts as
Severe or High miles.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from .geo import cumulative_miles

INTERVAL_CHOICES = (10, 25, 50)
# Skip a regular checkpoint this close to the destination; the destination gets its own.
MIN_FINAL_GAP_MILES = 0.5


@dataclass(frozen=True)
class Checkpoint:
    index: int
    mile: float
    lat: float
    lon: float
    eta: datetime
    elapsed_s: float
    segment_miles: float

    def to_dict(self):
        return {
            'index': self.index,
            'mile': round(self.mile, 1),
            'lat': round(self.lat, 5),
            'lon': round(self.lon, 5),
            'eta': self.eta.replace(microsecond=0).isoformat(),
            'elapsed_s': round(self.elapsed_s),
            'segment_miles': round(self.segment_miles, 2),
        }


def _target_miles(total_miles, interval_miles):
    targets = [0.0]
    mile = interval_miles
    while mile < total_miles - MIN_FINAL_GAP_MILES:
        targets.append(float(mile))
        mile += interval_miles
    if total_miles > 0:
        targets.append(total_miles)
    return targets


def _segment_miles(targets, total_miles):
    segments = []
    for i, mile in enumerate(targets):
        start = 0.0 if i == 0 else (targets[i - 1] + mile) / 2
        end = total_miles if i == len(targets) - 1 else (mile + targets[i + 1]) / 2
        segments.append(end - start)
    return segments


def route_miles(route):
    """Mile marker of every geometry point, scaled to the provider's road distance."""
    raw_miles = cumulative_miles(route.geometry)
    scale = route.distance_miles / raw_miles[-1] if raw_miles[-1] > 0 else 1.0
    return [m * scale for m in raw_miles]


def _point_at(geometry, miles, j, mile):
    span = miles[j + 1] - miles[j]
    f = min(max((mile - miles[j]) / span, 0.0), 1.0) if span > 0 else 0.0
    return [
        geometry[j][0] + (geometry[j + 1][0] - geometry[j][0]) * f,
        geometry[j][1] + (geometry[j + 1][1] - geometry[j][1]) * f,
    ]


def split_line(geometry, miles, cut_miles):
    """Cut the line at each mile in `cut_miles` (ascending); returns len(cut_miles) + 1 pieces.

    Cut points are interpolated, so neighbouring pieces share an endpoint and the
    pieces drawn together look exactly like the original line.
    """
    pieces = []
    current = [list(geometry[0])]
    j = 0
    for cut in cut_miles:
        while j < len(miles) - 2 and miles[j + 1] <= cut:
            j += 1
            current.append(list(geometry[j]))
        point = _point_at(geometry, miles, j, cut)
        current.append(point)
        pieces.append(current)
        current = [point]
    current.extend(list(p) for p in geometry[j + 1:])
    pieces.append(current)
    return pieces


def build_checkpoints(route, departure, interval_miles):
    if interval_miles not in INTERVAL_CHOICES:
        raise ValueError(f'interval_miles must be one of {INTERVAL_CHOICES}')

    geometry = route.geometry
    if len(geometry) < 2:
        lat, lon = geometry[0]
        return [Checkpoint(0, 0.0, lat, lon, departure, 0.0, 0.0)]

    miles = route_miles(route)
    total = miles[-1]
    timeline = route.timeline or [route.duration_s * m / total if total else 0.0 for m in miles]

    targets = _target_miles(total, interval_miles)
    segments = _segment_miles(targets, total)

    checkpoints = []
    j = 0
    for index, (target, segment) in enumerate(zip(targets, segments)):
        while j < len(miles) - 2 and miles[j + 1] < target:
            j += 1
        span = miles[j + 1] - miles[j]
        f = min(max((target - miles[j]) / span, 0.0), 1.0) if span > 0 else 0.0
        lat = geometry[j][0] + (geometry[j + 1][0] - geometry[j][0]) * f
        lon = geometry[j][1] + (geometry[j + 1][1] - geometry[j][1]) * f
        elapsed = timeline[j] + (timeline[j + 1] - timeline[j]) * f
        checkpoints.append(Checkpoint(
            index=index,
            mile=target,
            lat=lat,
            lon=lon,
            eta=departure + timedelta(seconds=elapsed),
            elapsed_s=elapsed,
            segment_miles=segment,
        ))
    return checkpoints

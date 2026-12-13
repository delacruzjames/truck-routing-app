"""Weather risk classification for a single checkpoint.

Thresholds follow the assessment's risk table. Where two table cells share an
endpoint (e.g. rain 0.10-0.25 and 0.25-0.50), the endpoint belongs to the
higher level. The only exception is the top of rain and snow, where the table
says "> 1.00" / "> 3.0" for No Travel, so exactly 1.00 / 3.0 is still Severe.
"""

from dataclasses import dataclass, field
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self):
        return self.name.replace('_', ' ').title()


# Each entry is (upper bound, level); a value below the bound gets that level.
WIND_MPH_BANDS = [
    (25, RiskLevel.LOW),
    (35, RiskLevel.MODERATE),
    (45, RiskLevel.HIGH),
    (55, RiskLevel.SEVERE),
]
RAIN_IN_HR_BANDS = [
    (0.10, RiskLevel.LOW),
    (0.25, RiskLevel.MODERATE),
    (0.50, RiskLevel.HIGH),
]
RAIN_SEVERE_MAX = 1.00
SNOW_IN_HR_BANDS = [
    (0.5, RiskLevel.LOW),
    (1.0, RiskLevel.MODERATE),
    (2.0, RiskLevel.HIGH),
]
SNOW_SEVERE_MAX = 3.0

HEAVY_LOAD_NO_TRAVEL_LB = 30_000
HEAVY_LOAD_SEVERE_LB = 40_000


def _band_level(value, bands):
    for upper, level in bands:
        if value < upper:
            return level
    return None


def wind_level(wind_mph):
    level = _band_level(wind_mph, WIND_MPH_BANDS)
    return RiskLevel.NO_TRAVEL if level is None else level


def rain_level(rain_in_hr):
    level = _band_level(rain_in_hr, RAIN_IN_HR_BANDS)
    if level is not None:
        return level
    return RiskLevel.SEVERE if rain_in_hr <= RAIN_SEVERE_MAX else RiskLevel.NO_TRAVEL


def snow_level(snow_in_hr):
    level = _band_level(snow_in_hr, SNOW_IN_HR_BANDS)
    if level is not None:
        return level
    return RiskLevel.SEVERE if snow_in_hr <= SNOW_SEVERE_MAX else RiskLevel.NO_TRAVEL


def wind_level_for_load(wind_mph, load_lb):
    """Apply the load rules on top of the plain wind classification.

    Heavy trucks have a high side profile, so strong crosswinds become more
    dangerous as weight increases. Load rules can only raise the level.
    """
    level = wind_level(wind_mph)
    if level == RiskLevel.SEVERE and load_lb > HEAVY_LOAD_NO_TRAVEL_LB:
        return RiskLevel.NO_TRAVEL
    if level == RiskLevel.HIGH and load_lb > HEAVY_LOAD_SEVERE_LB:
        return RiskLevel.SEVERE
    return level


@dataclass(frozen=True)
class CheckpointRisk:
    level: RiskLevel
    wind: RiskLevel
    rain: RiskLevel
    snow: RiskLevel
    reasons: list[str] = field(default_factory=list)

    def to_dict(self):
        return {
            'level': self.level.label,
            'score': int(self.level),
            'wind': self.wind.label,
            'rain': self.rain.label,
            'snow': self.snow.label,
            'reasons': self.reasons,
        }


def assess_checkpoint(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    """Overall risk is the worst of the three weather factors."""
    base_wind = wind_level(wind_mph)
    wind = wind_level_for_load(wind_mph, load_lb)
    rain = rain_level(rain_in_hr)
    snow = snow_level(snow_in_hr)

    reasons = []
    if wind > RiskLevel.LOW:
        reasons.append(f'Wind {wind_mph:.0f} mph: {wind.label}')
        if wind > base_wind:
            reasons.append(
                f'Load {load_lb:,.0f} lb raises wind risk from {base_wind.label} to {wind.label}'
            )
    if rain > RiskLevel.LOW:
        reasons.append(f'Rain {rain_in_hr:.2f} in/hr: {rain.label}')
    if snow > RiskLevel.LOW:
        reasons.append(f'Snow {snow_in_hr:.2f} in/hr: {snow.label}')

    return CheckpointRisk(
        level=max(wind, rain, snow),
        wind=wind,
        rain=rain,
        snow=snow,
        reasons=reasons,
    )

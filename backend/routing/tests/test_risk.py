import pytest

from routing.risk import (
    RiskLevel,
    assess_checkpoint,
    rain_level,
    snow_level,
    wind_level,
    wind_level_for_load,
)

L, M, H, S, NT = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


@pytest.mark.parametrize(
    'mph, expected',
    [(0, L), (24.9, L), (25, M), (34.9, M), (35, H), (44.9, H), (45, S), (54.9, S), (55, NT), (80, NT)],
)
def test_wind_thresholds(mph, expected):
    assert wind_level(mph) == expected


@pytest.mark.parametrize(
    'in_hr, expected',
    [(0, L), (0.09, L), (0.10, M), (0.24, M), (0.25, H), (0.49, H), (0.50, S), (1.00, S), (1.01, NT)],
)
def test_rain_thresholds(in_hr, expected):
    assert rain_level(in_hr) == expected


@pytest.mark.parametrize(
    'in_hr, expected',
    [(0, L), (0.49, L), (0.5, M), (0.99, M), (1.0, H), (1.99, H), (2.0, S), (3.0, S), (3.01, NT)],
)
def test_snow_thresholds(in_hr, expected):
    assert snow_level(in_hr) == expected


@pytest.mark.parametrize(
    'mph, load_lb, expected',
    [
        # >= 55 mph is No Travel regardless of load
        (55, 0, NT),
        (60, 10_000, NT),
        # 45-54 mph: No Travel only above 30,000 lb
        (45, 30_000, S),
        (45, 30_001, NT),
        (54, 80_000, NT),
        # 35-44 mph: Severe only above 40,000 lb
        (35, 40_000, H),
        (35, 40_001, S),
        (44, 80_000, S),
        # Below 35 mph, load has no effect
        (34, 80_000, M),
        (10, 80_000, L),
    ],
)
def test_load_rules(mph, load_lb, expected):
    assert wind_level_for_load(mph, load_lb) == expected


def test_overall_level_is_worst_factor():
    risk = assess_checkpoint(wind_mph=10, rain_in_hr=0.3, snow_in_hr=0.6, load_lb=20_000)
    assert risk.wind == L
    assert risk.rain == H
    assert risk.snow == M
    assert risk.level == H


def test_calm_weather_is_low_with_no_reasons():
    risk = assess_checkpoint(wind_mph=5, rain_in_hr=0, snow_in_hr=0, load_lb=80_000)
    assert risk.level == L
    assert risk.reasons == []


def test_reasons_explain_load_escalation():
    risk = assess_checkpoint(wind_mph=40, rain_in_hr=0, snow_in_hr=0, load_lb=45_000)
    assert risk.level == S
    assert 'Wind 40 mph: Severe' in risk.reasons
    assert 'Load 45,000 lb raises wind risk from High to Severe' in risk.reasons


def test_to_dict_uses_readable_labels():
    data = assess_checkpoint(wind_mph=56, rain_in_hr=0, snow_in_hr=0, load_lb=0).to_dict()
    assert data['level'] == 'No Travel'
    assert data['score'] == 4

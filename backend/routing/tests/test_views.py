from rest_framework.test import APIClient


def test_assess_risk_returns_load_adjusted_level():
    response = APIClient().post(
        '/api/risk/assess',
        {'wind_mph': 40, 'rain_in_hr': 0.05, 'snow_in_hr': 0, 'load_lb': 45000},
        format='json',
    )
    assert response.status_code == 200
    assert response.json()['level'] == 'Severe'


def test_assess_risk_rejects_negative_values():
    response = APIClient().post(
        '/api/risk/assess',
        {'wind_mph': -1, 'rain_in_hr': 0, 'snow_in_hr': 0, 'load_lb': 0},
        format='json',
    )
    assert response.status_code == 400
    assert 'wind_mph' in response.json()

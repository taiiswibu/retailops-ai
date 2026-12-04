from datetime import date, timedelta
from decimal import Decimal

from retailops.api.decisions import anomaly_candidates


def test_anomaly_requires_enough_same_weekdays_and_ignores_future():
    day = date(2011, 11, 14)
    series = {day - timedelta(weeks=i): Decimal(value)
              for i, value in enumerate((98, 100, 102, 104, 99, 103, 101, 100), 1)}
    series[day] = Decimal(150)
    series[day + timedelta(weeks=1)] = Decimal(0)
    result = list(anomaly_candidates(series, day, day + timedelta(days=1)))
    assert len(result) == 1
    observed_day, actual, center, score, count = result[0]
    assert observed_day == day
    assert actual == 150 and center == Decimal("100.5") and score > 3.5 and count == 8
    assert list(anomaly_candidates({day: Decimal(150)}, day, day + timedelta(days=1))) == []

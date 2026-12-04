from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import pytest

from retailops.forecast_contract import ForecastPoint, read_artifact
from retailops.train_forecast import build_artifact, days, features, save, score, training_examples


@pytest.fixture(scope="module")
def experiment():
    first, origin = date(2010, 1, 1), date(2010, 9, 30)
    series = {day: Decimal(100 + day.weekday() * 10) for day in days(first, origin) if day.weekday() != 6}
    source = "b" * 64
    return series, source, first, origin, build_artifact(series, source, first, origin)


def test_features_and_training_labels_exclude_future(experiment):
    series, _, first, origin, _ = experiment
    cutoff = origin - timedelta(days=10)
    edited = {day: value if day <= cutoff else Decimal("99999999") for day, value in series.items()}
    for horizon in range(1, 8):
        np.testing.assert_allclose(features(series, cutoff, horizon), features(edited, cutoff, horizon), equal_nan=True)
    original = training_examples(series, first, cutoff)
    changed = training_examples(edited, first, cutoff)
    assert max(day for day, _, _ in original) <= cutoff
    np.testing.assert_allclose([entry[1] for entry in original], [entry[1] for entry in changed], equal_nan=True)
    assert [entry[2] for entry in original] == [entry[2] for entry in changed]


def test_chronology_baseline_coverage_and_artifact(experiment, tmp_path, monkeypatch):
    _, source, _, origin, result = experiment
    metrics = result.metrics
    assert metrics.initial_train.end < metrics.validation.start <= metrics.validation.end < metrics.test.start
    assert metrics.test.end == origin
    assert len(metrics.folds) == 16
    assert all(fold.origin < fold.start <= fold.end for fold in metrics.folds)
    assert result.selected_model == "seasonal_naive"
    assert metrics.test_score.seasonal_naive.wape == 0
    assert metrics.test_score.compared_days == 48
    assert [point.date for point in result.points] == list(days(origin + timedelta(days=1), origin + timedelta(days=7)))
    assert sum(point.seasonal_naive_gbp is None and point.ridge_gbp is None for point in result.points) == 1
    assert all(point.actual_gbp is None for point in result.points)

    monkeypatch.setenv("RETAILOPS_FORECAST_DIR", str(tmp_path))
    save(result)
    loaded = read_artifact(source)
    assert loaded == result
    with pytest.raises(FileNotFoundError):
        read_artifact("c" * 64)


def test_score_matches_manual_math_and_undefined_wape():
    points = [
        ForecastPoint(date=date(2010, 1, day), horizon=day, actual_gbp=actual,
                      seasonal_naive_gbp=naive, ridge_gbp=ridge)
        for day, actual, naive, ridge in ((1, 0, 2, 3), (2, 10, 8, 7), (3, None, 20, 20))
    ]
    result = score(points)
    assert result["compared_days"] == 2
    assert result["seasonal_naive"] == {"mae_gbp": Decimal(2), "rmse_gbp": Decimal(2), "wape": .4}
    assert result["ridge"] == {"mae_gbp": Decimal(3), "rmse_gbp": Decimal(3), "wape": .6}
    assert score(points[:1])["ridge"]["wape"] is None

"""Train and evaluate a daily historical gross-value forecast on PostgreSQL."""

import json
import tempfile
from argparse import ArgumentParser
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from math import cos, pi, sin, sqrt
from pathlib import Path
from statistics import fmean
from time import perf_counter

import numpy as np
import sklearn
from psycopg import IsolationLevel
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from retailops.forecast_contract import ForecastArtifact, ForecastPoint, artifact_path
from retailops.ingest import digest
from retailops.load import connect

DAY = timedelta(days=1)
HORIZON = 7
SPLIT_DAYS = 56
ALPHA = 10.0
SEED = 42
FEATURE_NAMES = (
    "horizon", "weekday_sin", "weekday_cos", "month_sin", "month_cos",
    "target_lag_7", "target_lag_14", "target_lag_28",
    "origin_lag_0", "origin_lag_1", "origin_lag_6", "rolling_mean_7", "rolling_mean_28",
    "observations_7", "observations_28",
)


def days(start, end):
    return (start + timedelta(days=offset) for offset in range((end - start).days + 1))


def features(series, origin, horizon):
    if not 1 <= horizon <= HORIZON:
        raise ValueError("Forecast horizon must be between 1 and 7 days")
    target = origin + timedelta(days=horizon)

    def lag(day):
        value = series.get(day)
        return float(value) if value is not None else np.nan

    def rolling(length):
        known = [float(series[day]) for day in days(origin - timedelta(days=length - 1), origin) if day in series]
        return (fmean(known) if known else np.nan, len(known))

    weekday_angle, month_angle = target.weekday() * 2 * pi / 7, (target.month - 1) * 2 * pi / 12
    mean_7, count_7 = rolling(7)
    mean_28, count_28 = rolling(28)
    return (
        horizon, sin(weekday_angle), cos(weekday_angle), sin(month_angle), cos(month_angle),
        *(lag(target - timedelta(days=offset)) for offset in (7, 14, 28)),
        *(lag(origin - timedelta(days=offset)) for offset in (0, 1, 6)),
        mean_7, mean_28, count_7, count_28,
    )


def training_examples(series, first, cutoff):
    results = []
    for target in days(first + timedelta(days=28), cutoff):
        if target in series:
            results.extend((target, features(series, target - timedelta(days=horizon), horizon), float(series[target]))
                           for horizon in range(1, HORIZON + 1))
    return results


def fit(examples):
    model = Pipeline([
        ("imputer", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)),
        ("scale", StandardScaler()),
        ("ridge", Ridge(alpha=ALPHA, solver="svd", random_state=SEED)),
    ])
    return model.fit([x for _, x, _ in examples], [y for _, _, y in examples])


def gbp(value):
    return Decimal(str(value)).quantize(Decimal("0.01"))


def predict_week(series, origin, model):
    points = []
    for horizon in range(1, HORIZON + 1):
        target = origin + timedelta(days=horizon)
        baseline = series.get(target - timedelta(days=HORIZON))
        # Both models abstain if last week's corresponding day has no record.
        prediction = None
        if baseline is not None:
            estimate = model.predict([features(series, origin, horizon)])[0]
            prediction = gbp(max(0, estimate))
        points.append(ForecastPoint(date=target, horizon=horizon, seasonal_naive_gbp=baseline, ridge_gbp=prediction))
    return points


def score(points):
    paired = [point for point in points if point.actual_gbp is not None
              and point.seasonal_naive_gbp is not None and point.ridge_gbp is not None]
    denominator = sum(abs(point.actual_gbp) for point in paired)

    def metrics(field):
        errors = [abs(point.actual_gbp - getattr(point, field)) for point in paired]
        return {
            "mae_gbp": gbp(fmean(errors)) if errors else None,
            "rmse_gbp": gbp(sqrt(fmean(error ** 2 for error in errors))) if errors else None,
            "wape": float(sum(errors) / denominator) if denominator else None,
        }

    return {"compared_days": len(paired), "seasonal_naive": metrics("seasonal_naive_gbp"), "ridge": metrics("ridge_gbp")}


def evaluate(series, examples, start, end, split):
    results, folds = [], []
    for fold_start in days(start, end):
        if (fold_start - start).days % HORIZON:
            continue
        origin = fold_start - DAY
        model = fit([example for example in examples if example[0] <= origin])
        points = predict_week(series, origin, model)
        for point in points:
            point.actual_gbp = series.get(point.date)
        results.extend(points)
        folds.append({"start": fold_start, "end": points[-1].date, "origin": origin, "split": split, "score": score(points)})
    return results, folds


def build_artifact(series, source, first, origin):
    series = {day: value for day, value in series.items() if first <= day <= origin}
    test_start = origin - timedelta(days=SPLIT_DAYS - 1)
    validation_start = test_start - timedelta(days=SPLIT_DAYS)
    initial_end = validation_start - DAY
    if sum(first <= day <= initial_end for day in series) < 90:
        raise ValueError("At least 90 observed training days plus two evaluation windows are required")
    examples = training_examples(series, first, origin)
    validation, validation_folds = evaluate(series, examples, validation_start, test_start - DAY, "validation")
    test, test_folds = evaluate(series, examples, test_start, origin, "test")
    validation_score, test_score = score(validation), score(test)

    def ridge_wins(result):
        ridge, baseline = result["ridge"]["wape"], result["seasonal_naive"]["wape"]
        return ridge is not None and baseline is not None and ridge < baseline

    use_ridge = ridge_wins(validation_score) and ridge_wins(test_score)
    model = fit(examples)
    imputer, scaler, ridge = model.named_steps.values()
    return ForecastArtifact.model_validate({
        "source_sha256": source,
        "origin": origin,
        "trained_at": datetime.now(timezone.utc),
        "selected_model": "ridge" if use_ridge else "seasonal_naive",
        "selection_reason": "ridge_lower_wape" if use_ridge else "baseline_guardrail",
        "points": predict_week(series, origin, model),
        "model": {
            "alpha": ALPHA, "solver": "svd", "seed": SEED, "scikit_learn_version": sklearn.__version__,
            "trainer_sha256": digest(Path(__file__)), "features": FEATURE_NAMES,
            "missing_indicators": imputer.indicator_.features_.tolist(), "imputer_medians": imputer.statistics_.tolist(),
            "scaler_means": scaler.mean_.tolist(), "scaler_scales": scaler.scale_.tolist(),
            "coefficients": ridge.coef_.tolist(), "intercept": ridge.intercept_,
        },
        "metrics": {
            "initial_train": {"start": first, "end": initial_end},
            "validation": {"start": validation_start, "end": test_start - DAY},
            "test": {"start": test_start, "end": origin},
            "validation_score": validation_score, "test_score": test_score,
            "validation_observed_days": sum(point.actual_gbp is not None for point in validation),
            "test_observed_days": sum(point.actual_gbp is not None for point in test),
            "test_by_horizon": {h: score([point for point in test if point.horizon == h])
                                for h in range(1, HORIZON + 1)},
            "folds": validation_folds + test_folds, "test_points": test,
            "training_days_observed": len(series), "training_days_missing": (origin - first).days + 1 - len(series),
            "coverage_by_month": dict(sorted(Counter(day.strftime("%Y-%m") for day in series).items())),
        },
    })


def read_series(connection, origin_override=None):
    source = connection.execute("SELECT source_sha256 FROM historical.active_snapshot").fetchone()
    if source is None:
        raise ValueError("Load a historical snapshot before training")
    beginning, ending = connection.execute(
        "SELECT min(invoice_date)::date, max(invoice_date)::date FROM historical.active_transaction_lines"
    ).fetchone()
    if beginning is None:
        raise ValueError("The current historical snapshot has no accepted rows")
    first = beginning + DAY
    origin = origin_override or ending.replace(day=1) - DAY
    if not first <= origin < ending:
        raise ValueError("The forecast origin must be inside the historical date span before the final observed day")
    series = dict(connection.execute("""
        SELECT invoice_date::date, coalesce(sum(line_value_gbp) FILTER (WHERE event_kind = 'sale'), 0)
        FROM historical.active_transaction_lines
        WHERE invoice_date >= %s AND invoice_date < %s
        GROUP BY 1 ORDER BY 1
    """, (first, origin + DAY)).fetchall())
    return series, source[0], first, origin


def save(artifact):
    target = artifact_path(artifact.source_sha256)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as file:
            temp = Path(file.name)
            file.write(artifact.model_dump_json(indent=2))
        temp.replace(target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return target


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--origin", type=date.fromisoformat)
    args = parser.parse_args()
    started = perf_counter()
    try:
        with connect() as connection:
            connection.read_only = True
            connection.isolation_level = IsolationLevel.REPEATABLE_READ
            inputs = read_series(connection, args.origin)
        artifact = build_artifact(*inputs)
        path = save(artifact)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps({
        "artifact": str(path), "origin": str(artifact.origin), "selected_model": artifact.selected_model,
        "validation": artifact.metrics.validation_score.model_dump(mode="json"),
        "test": artifact.metrics.test_score.model_dump(mode="json"),
        "elapsed_seconds": round(perf_counter() - started, 2),
    }, indent=2))


if __name__ == "__main__":
    main()

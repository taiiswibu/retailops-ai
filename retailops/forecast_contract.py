"""Typed, data-only contract for an offline historical forecast."""

import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, FiniteFloat

ModelName = Literal["seasonal_naive", "ridge"]


class ErrorMetrics(BaseModel):
    mae_gbp: Decimal | None
    rmse_gbp: Decimal | None
    wape: FiniteFloat | None


class ForecastScore(BaseModel):
    compared_days: int
    seasonal_naive: ErrorMetrics
    ridge: ErrorMetrics


class ForecastPoint(BaseModel):
    date: date
    horizon: int = Field(ge=1, le=7)
    actual_gbp: Decimal | None = None
    seasonal_naive_gbp: Decimal | None
    ridge_gbp: Decimal | None


class ForecastWindow(BaseModel):
    start: date
    end: date


class ForecastFold(ForecastWindow):
    origin: date
    split: Literal["validation", "test"]
    score: ForecastScore


class ForecastMetrics(BaseModel):
    initial_train: ForecastWindow
    validation: ForecastWindow
    test: ForecastWindow
    validation_score: ForecastScore
    test_score: ForecastScore
    validation_observed_days: int
    test_observed_days: int
    test_by_horizon: dict[int, ForecastScore]
    folds: list[ForecastFold]
    test_points: list[ForecastPoint]
    training_days_observed: int
    training_days_missing: int
    coverage_by_month: dict[str, int]


class ForecastModel(BaseModel):
    alpha: FiniteFloat
    solver: Literal["svd"]
    seed: int
    scikit_learn_version: str
    trainer_sha256: str
    features: list[str]
    missing_indicators: list[int]
    imputer_medians: list[FiniteFloat]
    scaler_means: list[FiniteFloat]
    scaler_scales: list[FiniteFloat]
    coefficients: list[FiniteFloat]
    intercept: FiniteFloat


class ForecastMeta(BaseModel):
    artifact_version: Literal[1] = 1
    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    origin: date
    trained_at: datetime
    selected_model: ModelName
    selection_reason: Literal["ridge_lower_wape", "baseline_guardrail"]
    target: Literal["daily_gross_sale_gbp"] = "daily_gross_sale_gbp"
    mode: Literal["historical"] = "historical"


class ForecastResult(ForecastMeta):
    points: list[ForecastPoint] = Field(min_length=7, max_length=7)


class ForecastEvaluation(ForecastMeta):
    metrics: ForecastMetrics
    model: ForecastModel


class ForecastArtifact(ForecastResult, ForecastEvaluation):
    pass


def artifact_path(source):
    folder = Path(os.getenv("RETAILOPS_FORECAST_DIR", "data/processed/forecasts"))
    return folder / f"{source}.json"


def read_artifact(source):
    artifact = ForecastArtifact.model_validate_json(artifact_path(source).read_bytes())
    if artifact.source_sha256 != source:
        raise ValueError("Forecast artifact belongs to a different historical snapshot")
    return artifact

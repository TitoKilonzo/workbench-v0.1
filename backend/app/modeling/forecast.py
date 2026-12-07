"""Forecasting with AutoETS, checked against a seasonal naive baseline."""

import datetime as dt
from typing import Any, Literal

import numpy as np
import pandas as pd
import polars as pl
from statsforecast import StatsForecast
from statsforecast.models import AutoETS, SeasonalNaive

from app.modeling.train import ModelError

Frequency = Literal["day", "week", "month"]
_STEP: dict[str, str] = {"day": "1d", "week": "1w", "month": "1mo"}
_PANDAS: dict[str, str] = {"day": "D", "week": "W-MON", "month": "MS"}
_SEASON: dict[str, int] = {"day": 7, "week": 52, "month": 12}


def _series(frame: pl.DataFrame, date: str, value: str, frequency: str,
            aggregation: str) -> tuple[pl.DataFrame, int]:
    for name in (date, value):
        if name not in frame.columns:
            raise ModelError(f"missing column: {name}")
    if not frame[date].dtype.is_temporal():
        raise ModelError("the date column must be a date or datetime; cast it first")
    if not frame[value].dtype.is_numeric():
        raise ModelError("the value column must be numeric")
    data = frame.select(
        ds=pl.col(date).cast(pl.Date).dt.truncate(_STEP[frequency]),
        y=pl.col(value).cast(pl.Float64),
    ).drop_nulls().filter(pl.col("y").is_finite())
    if data.height == 0:
        raise ModelError("there are no rows with both a date and a value")
    how = pl.col("y").sum() if aggregation == "sum" else pl.col("y").mean()
    grouped = data.group_by("ds").agg(how).sort("ds")
    dates: list[dt.date] = grouped["ds"].to_list()  # already sorted
    calendar = pl.DataFrame({"ds": pl.date_range(
        dates[0], dates[-1], _STEP[frequency], eager=True)})
    full = calendar.join(grouped, on="ds", how="left", maintain_order="left")
    gaps = full["y"].null_count()
    # A period with no rows is a zero total; for averages carry the last value.
    full = full.with_columns(
        pl.col("y").fill_null(0.0) if aggregation == "sum" else pl.col("y").forward_fill())
    return full, gaps


def forecast(frame: pl.DataFrame, date: str, value: str, frequency: Frequency, horizon: int,
             aggregation: Literal["sum", "mean"] = "sum") -> tuple[dict[str, Any], pl.DataFrame]:
    series, gaps = _series(frame, date, value, frequency, aggregation)
    season = _SEASON[frequency]
    if series.height < 2 * season:
        season = 1
    minimum = max(12, 2 * horizon)
    if series.height < minimum:
        raise ModelError(f"need at least {minimum} periods for this horizon; "
                         f"found {series.height}")

    # statsforecast takes pandas: a compatibility edge.
    table = pd.DataFrame({"unique_id": "series",
                          "ds": pd.to_datetime(series["ds"].to_list()),
                          "y": series["y"].to_numpy()})
    engine = StatsForecast(
        models=[AutoETS(season_length=season), SeasonalNaive(season_length=season)],
        freq=_PANDAS[frequency], n_jobs=1)
    windows = min(3, max(1, (series.height - max(minimum - horizon, 2 * season)) // horizon))
    tested = engine.cross_validation(df=table, h=horizon, n_windows=windows,
                                     step_size=horizon)
    mae: dict[str, float] = {}
    leaderboard: list[dict[str, Any]] = []
    for name in ("AutoETS", "SeasonalNaive"):
        error = (tested["y"] - tested[name]).to_numpy()
        mae[name] = float(np.mean(np.abs(error)))
        leaderboard.append({"algorithm": name, "mae": mae[name],
                            "rmse": float(np.sqrt(np.mean(error ** 2)))})
    future = engine.forecast(df=table, h=horizon, level=[80, 95])
    result = pl.DataFrame({
        "date": [stamp.date() for stamp in future["ds"]],
        "forecast": future["AutoETS"].to_numpy(),
        "low_80": future["AutoETS-lo-80"].to_numpy(),
        "high_80": future["AutoETS-hi-80"].to_numpy(),
        "low_95": future["AutoETS-lo-95"].to_numpy(),
        "high_95": future["AutoETS-hi-95"].to_numpy(),
    })
    history = series.tail(200)
    report = {
        "primary_metric": "mae", "leaderboard": leaderboard, "folds": windows,
        "rows": series.height, "season_length": season, "filled_gaps": gaps,
        "frequency": frequency, "horizon": horizon,
        "beats_baseline": mae["AutoETS"] < mae["SeasonalNaive"],
        "history": [{"date": str(d), "value": v} for d, v in history.iter_rows()],
        "forecast": [{**row, "date": str(row["date"])} for row in result.to_dicts()],
    }
    return report, result

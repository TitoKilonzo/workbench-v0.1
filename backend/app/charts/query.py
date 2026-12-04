"""Chart specifications compiled to aggregate queries. Raw rows are never returned."""

from typing import Any, Literal, Self

import polars as pl
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.serialize import records
from app.pipeline import schema as s
from app.pipeline.compiler import apply_step


class ChartSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["bar", "line", "pie", "scatter", "histogram"]
    x: str
    y: str | None = None
    series: str | None = None
    aggregation: s.Aggregation = "count"
    filters: tuple[s.Condition, ...] = ()
    bins: int = Field(default=30, ge=2, le=100)
    limit: int = Field(default=50, ge=1, le=500)

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.type == "scatter" and self.y is None:
            raise ValueError("scatter needs both x and y")
        if self.type in ("bar", "line", "pie") and self.aggregation != "count" and not self.y:
            raise ValueError("this aggregation needs a y column")
        if self.type == "pie" and self.series:
            raise ValueError("pie charts do not take a series")
        return self


def _bin(frame: pl.DataFrame, column: str, bins: int) -> tuple[pl.Expr, float, float]:
    if not frame[column].dtype.is_numeric():
        raise ValueError(f"column {column} must be numeric")
    low, high = frame[column].min(), frame[column].max()
    start = float(low)  # type: ignore[arg-type]
    width = (float(high) - start) / bins or 1.0  # type: ignore[arg-type]
    index = ((pl.col(column) - start) / width).floor().clip(0, bins - 1)
    return index, start, width


def run_chart(source: pl.LazyFrame, spec: ChartSpec) -> dict[str, Any]:
    if spec.filters:
        source = apply_step(source, s.Filter(id="filter", conditions=spec.filters))
    names = source.collect_schema().names()
    wanted = [c for c in (spec.x, spec.y, spec.series) if c]
    missing = [c for c in wanted if c not in names]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")
    frame = source.select(list(dict.fromkeys(wanted))).collect()
    empty = {"data": [], "truncated": False}

    if spec.type in ("histogram", "scatter"):
        axes = [spec.x] if spec.type == "histogram" else [spec.x, spec.y or spec.x]
        frame = frame.drop_nulls(axes)
        for axis in axes:
            if frame[axis].dtype.is_float():
                frame = frame.filter(pl.col(axis).is_finite())
        if frame.height == 0:
            return empty
        if spec.type == "histogram":
            index, start, width = _bin(frame, spec.x, spec.bins)
            counts = frame.group_by(index.alias("i")).len()
            found = {int(i): n for i, n in counts.iter_rows()}
            data = [{"x": round(start + i * width, 6), "y": found.get(i, 0)}
                    for i in range(spec.bins)]
            return {"data": data, "truncated": False}
        assert spec.y is not None
        xi, x0, xw = _bin(frame, spec.x, spec.bins)
        yi, y0, yw = _bin(frame, spec.y, spec.bins)
        grid = frame.group_by(xi.alias("i"), yi.alias("j")).len().sort("i", "j")
        data = [{"x": x0 + (i + 0.5) * xw, "y": y0 + (j + 0.5) * yw, "count": n}
                for i, j, n in grid.iter_rows()]
        return {"data": data, "truncated": False}

    keys = [pl.col(spec.x).alias("x")]
    if spec.series:
        keys.append(pl.col(spec.series).cast(pl.String).alias("series"))
    if spec.aggregation == "count":
        value = pl.len()
    else:
        assert spec.y is not None
        if spec.aggregation in ("sum", "mean", "median") and not frame[spec.y].dtype.is_numeric():
            raise ValueError(f"{spec.aggregation} needs a numeric y column")
        value = getattr(pl.col(spec.y), spec.aggregation)()
    grouped = frame.group_by(keys).agg(value.alias("y"))
    if spec.type == "line":
        grouped = grouped.sort("x")
    else:
        grouped = grouped.sort(["y", "x"], descending=[True, False])
    limit = spec.limit * (10 if spec.series else 1)
    return {"data": records(grouped.head(limit)), "truncated": grouped.height > limit}

"""Dataset profiling. Each issue may carry a ready-to-apply cleaning step."""

from typing import Any

import polars as pl

from app.core.serialize import clean

_NUMERIC_TEXT = r"^\s*-?\d+(\.\d+)?\s*$"
_DATE_TEXT = r"^\d{4}-\d{2}-\d{2}$"


def _issue(kind: str, column: str | None, message: str,
           fix: dict[str, Any] | None) -> dict[str, Any]:
    return {"kind": kind, "column": column, "message": message, "fix": fix}


def _histogram(series: pl.Series, bins: int = 20) -> list[dict[str, Any]]:
    values = series.cast(pl.Float64).drop_nulls()
    values = values.filter(values.is_finite())
    if values.len() == 0:
        return []
    low, high = float(values.min()), float(values.max())  # type: ignore[arg-type]
    if low == high:
        return [{"label": f"{low:g}", "count": values.len()}]
    width = (high - low) / bins
    index = ((values - low) / width).floor().cast(pl.Int64).clip(0, bins - 1)
    counts = dict(index.value_counts().iter_rows())
    return [{"label": f"{low + i * width:.4g}", "count": counts.get(i, 0)} for i in range(bins)]


def _column(frame: pl.DataFrame, name: str, issues: list[dict[str, Any]]) -> dict[str, Any]:
    series = frame[name]
    dtype = series.dtype
    nulls = series.null_count()
    unique = series.drop_nulls().n_unique()
    info: dict[str, Any] = {
        "name": name, "type": str(dtype), "nulls": nulls,
        "null_percent": round(100 * nulls / frame.height, 2) if frame.height else 0.0,
        "unique": unique, "kind": "other",
    }
    present = series.drop_nulls()

    if nulls and nulls == frame.height:
        issues.append(_issue("empty", name, "Every value is missing",
                             {"op": "drop_columns", "columns": [name]}))
        return info
    if nulls:
        strategy = "median" if dtype.is_numeric() else "mode"
        issues.append(_issue("nulls", name, f"{nulls} missing values; fill with {strategy}",
                             {"op": "fill_nulls", "columns": [name], "strategy": strategy}))
    if frame.height > 1 and unique == 1 and not nulls:
        issues.append(_issue("constant", name, "Only one distinct value",
                             {"op": "drop_columns", "columns": [name]}))

    if dtype.is_numeric():
        info["kind"] = "numeric"
        finite = present.cast(pl.Float64)
        finite = finite.filter(finite.is_finite())
        info["stats"] = {
            key: clean(value) for key, value in {
                "min": finite.min(), "max": finite.max(), "mean": finite.mean(),
                "median": finite.median(), "std": finite.std(),
            }.items()
        }
        info["distribution"] = _histogram(series)
        outliers = 0
        q1, q3 = finite.quantile(0.25, "linear"), finite.quantile(0.75, "linear")
        if q1 is not None and q3 is not None:
            spread = 1.5 * (q3 - q1)
            outliers = finite.len() - int(finite.is_between(q1 - spread, q3 + spread).sum())
        info["outliers"] = outliers
        if outliers:
            issues.append(_issue(
                "outliers", name, f"{outliers} values outside 1.5 x IQR; clip to the limits",
                {"op": "treat_outliers", "columns": [name], "action": "clip"}))
        return info

    info["kind"] = "temporal" if dtype.is_temporal() else "categorical"
    if dtype.is_temporal():
        info["stats"] = {"min": str(present.min()), "max": str(present.max())}
    top = (present.to_frame().group_by(name).len()
           .sort(["len", name], descending=[True, False]).head(10))
    info["distribution"] = [{"label": str(v), "count": c} for v, c in top.iter_rows()]

    if dtype == pl.String and present.len():
        padded = int((present != present.str.strip_chars()).sum())
        if padded:
            issues.append(_issue(
                "whitespace", name, f"{padded} values have leading or trailing spaces",
                {"op": "regex_replace", "columns": [name],
                 "pattern": r"^\s+|\s+$", "replacement": ""}))
        elif present.str.contains(_NUMERIC_TEXT).all():
            has_zero_prefix = present.str.contains(r"^-?0\d").any()
            if not has_zero_prefix:  # keep codes and phone numbers as text
                target = "float" if present.str.contains(r"\.").any() else "integer"
                issues.append(_issue("type", name, f"Numbers stored as text; cast to {target}",
                                     {"op": "cast", "columns": [name], "to": target,
                                      "on_error": "null"}))
        elif present.str.contains(_DATE_TEXT).all():
            issues.append(_issue("type", name, "Dates stored as text; cast to date",
                                 {"op": "cast", "columns": [name], "to": "date",
                                  "on_error": "null"}))
    return info


def profile(frame: pl.DataFrame) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    duplicates = frame.height - frame.unique().height if frame.height else 0
    if duplicates:
        issues.append(_issue("duplicates", None, f"{duplicates} duplicate rows",
                             {"op": "deduplicate"}))
    columns = [_column(frame, name, issues) for name in frame.columns]

    numeric = [c["name"] for c in columns if c["kind"] == "numeric"][:30]
    matrix: list[list[float | None]] = []
    for a in numeric:
        row: list[float | None] = []
        for b in numeric:
            pair = frame.select(x=pl.col(a).cast(pl.Float64), y=pl.col(b).cast(pl.Float64))
            pair = pair.drop_nulls().filter(pl.col("x").is_finite() & pl.col("y").is_finite())
            value = pair.select(pl.corr("x", "y")).item() if pair.height > 1 else None
            value = clean(value)
            row.append(None if value is None else round(value, 4))
        matrix.append(row)
    return {
        "rows": frame.height, "column_count": frame.width, "duplicate_rows": duplicates,
        "columns": columns, "issues": issues,
        "correlation": {"columns": numeric, "matrix": matrix},
    }

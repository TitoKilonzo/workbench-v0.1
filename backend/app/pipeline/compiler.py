"""Compile pipeline steps into a Polars lazy query."""

from collections.abc import Callable
from typing import assert_never

import polars as pl

from app.pipeline import schema as s
from app.pipeline.errors import PipelineError

# Returns the lazy frame for an immutable dataset version (used by joins).
DatasetResolver = Callable[[str], pl.LazyFrame]

_DTYPES: dict[s.DataType, pl.DataType] = {
    "string": pl.String(),
    "integer": pl.Int64(),
    "float": pl.Float64(),
    "boolean": pl.Boolean(),
    "date": pl.Date(),
    "datetime": pl.Datetime(),
}


def _require(frame: pl.LazyFrame, columns: tuple[str, ...]) -> pl.Schema:
    found = frame.collect_schema()
    missing = [name for name in columns if name not in found]
    if missing:
        raise ValueError(f"missing columns: {', '.join(missing)}")
    return found


def _require_new(existing: list[str], new: tuple[str, ...]) -> None:
    clashes = sorted({name for name in new if name in existing or new.count(name) > 1})
    if clashes:
        raise ValueError(f"output columns already exist or repeat: {', '.join(clashes)}")


def _aggregate(expr: pl.Expr, how: s.Aggregation) -> pl.Expr:
    match how:
        case "sum":
            return expr.sum()
        case "mean":
            return expr.mean()
        case "median":
            return expr.median()
        case "min":
            return expr.min()
        case "max":
            return expr.max()
        case "count":
            return expr.count()
        case "n_unique":
            return expr.n_unique()
        case "first":
            return expr.first()
        case _:
            assert_never(how)


_BOOLEAN_TEXT = {"true": True, "false": False}


def _typed(value: s.Scalar, dtype: pl.DataType, name: str) -> object:
    """Convert a JSON value to the column's type, refusing any lossy conversion."""
    if dtype == pl.Date or dtype == pl.Datetime:
        if not isinstance(value, str):
            raise ValueError(f"value for {name} must be an ISO date string")
        text = pl.Series([value])
        parsed = text.str.to_date() if dtype == pl.Date else text.str.to_datetime()
        return parsed.cast(dtype).item()
    if dtype == pl.Boolean and isinstance(value, str):
        if value.lower() not in _BOOLEAN_TEXT:
            raise ValueError(f"value for {name} must be true or false")
        return _BOOLEAN_TEXT[value.lower()]
    original = pl.Series([value])
    converted = original.cast(dtype, strict=True)
    # Text is parsed strictly above; other inputs must survive a round trip.
    if not isinstance(value, str) and dtype != pl.String:
        if converted.cast(original.dtype, strict=True).item() != value:
            raise ValueError(f"value {value!r} does not fit column {name} ({dtype})")
    return converted.item()


def _fill(frame: pl.LazyFrame, step: s.FillNulls) -> pl.LazyFrame:
    types = _require(frame, step.columns)
    exprs: list[pl.Expr] = []
    for name in step.columns:
        column = pl.col(name)
        match step.strategy:
            case "value":
                assert step.value is not None
                typed = _typed(step.value, types[name], name)
                exprs.append(column.fill_null(pl.lit(typed, dtype=types[name])))
            case "mean" | "median":
                if not types[name].is_numeric():
                    raise ValueError(f"{step.strategy} needs a numeric column: {name}")
                stat = column.mean() if step.strategy == "mean" else column.median()
                # Integer columns become float rather than silently truncating.
                exprs.append(column.fill_null(stat))
            case "mode":
                # Sorting makes ties deterministic across replays.
                exprs.append(column.fill_null(column.drop_nulls().mode().sort().first()))
            case "forward":
                exprs.append(column.forward_fill())
            case "backward":
                exprs.append(column.backward_fill())
            case _:
                assert_never(step.strategy)
    return frame.with_columns(exprs)


def _cast(frame: pl.LazyFrame, step: s.Cast) -> pl.LazyFrame:
    types = _require(frame, step.columns)
    strict = step.on_error == "fail"
    exprs: list[pl.Expr] = []
    for name in step.columns:
        column = pl.col(name)
        is_text = types[name] == pl.String
        if is_text and step.to == "date":
            exprs.append(column.str.to_date(step.format, strict=strict))
        elif is_text and step.to == "datetime":
            exprs.append(column.str.to_datetime(step.format, strict=strict))
        elif is_text and step.to == "boolean":
            mapping = {"true": True, "yes": True, "1": True,
                       "false": False, "no": False, "0": False}
            text = column.str.strip_chars().str.to_lowercase()
            if strict:
                exprs.append(text.replace_strict(mapping, return_dtype=pl.Boolean).alias(name))
            else:
                exprs.append(
                    text.replace_strict(mapping, default=None, return_dtype=pl.Boolean)
                )
        else:
            exprs.append(column.cast(_DTYPES[step.to], strict=strict))
    return frame.with_columns(exprs)


def _outliers(frame: pl.LazyFrame, step: s.TreatOutliers) -> pl.LazyFrame:
    types = _require(frame, step.columns)
    exprs: list[pl.Expr] = []
    keep: list[pl.Expr] = []
    for name in step.columns:
        if not types[name].is_numeric():
            raise ValueError(f"outlier treatment needs a numeric column: {name}")
        column = pl.col(name)
        q1 = column.quantile(0.25, "linear")
        q3 = column.quantile(0.75, "linear")
        low = q1 - step.iqr_factor * (q3 - q1)
        high = q3 + step.iqr_factor * (q3 - q1)
        inside = column.is_between(low, high)
        if step.action == "clip":
            # Bounds are fractional, so work in float to avoid truncating them.
            exprs.append(column.cast(pl.Float64).clip(low, high))
        elif step.action == "null":
            exprs.append(pl.when(inside).then(column).otherwise(None).alias(name))
        else:
            keep.append(inside.fill_null(True))  # nulls are not outliers
    # All bounds in one pass: dropping rows for one column cannot shift another's.
    return frame.filter(keep) if keep else frame.with_columns(exprs)


def _condition(condition: s.Condition, types: pl.Schema) -> pl.Expr:
    column, value = pl.col(condition.column), condition.value
    dtype = types[condition.column]
    # JSON has no date type, so text compared with a date column is parsed first.
    if dtype.is_temporal() and condition.operator != "contains":
        if isinstance(value, tuple):
            return column.is_in([_typed(v, dtype, condition.column) for v in value])
        if value is not None:
            value = _typed(value, dtype, condition.column)  # type: ignore[assignment]
    if condition.operator == "is_null":
        return column.is_null()
    if condition.operator == "not_null":
        return column.is_not_null()
    if isinstance(value, tuple):  # the schema allows tuples only for "in"
        return column.is_in(list(value))
    assert value is not None
    match condition.operator:
        case "eq":
            return column.eq(value)
        case "ne":
            return column.ne(value)
        case "gt":
            return column.gt(value)
        case "ge":
            return column.ge(value)
        case "lt":
            return column.lt(value)
        case "le":
            return column.le(value)
        case "contains":
            return column.str.contains(str(value), literal=True)
        case "in":
            raise ValueError("'in' needs a list of values")
        case _:
            assert_never(condition.operator)


def _join(frame: pl.LazyFrame, step: s.Join, resolve: DatasetResolver | None) -> pl.LazyFrame:
    if resolve is None:
        raise ValueError("no dataset resolver was provided for a join")
    other = resolve(step.dataset_version_id)
    _require(frame, step.left_on)
    _require(other, step.right_on)
    return frame.join(
        other,
        left_on=list(step.left_on),
        right_on=list(step.right_on),
        how=step.how,
        suffix=step.suffix,
        coalesce=True,
        maintain_order="left",
    )


def apply_step(
    frame: pl.LazyFrame, step: s.Step, resolve: DatasetResolver | None = None
) -> pl.LazyFrame:
    """Add one step to the lazy query. Raises ValueError for invalid input."""
    match step:
        case s.FillNulls():
            return _fill(frame, step)
        case s.DropNulls():
            _require(frame, step.columns)
            empty = [pl.col(name).is_null() for name in step.columns]
            combine = pl.any_horizontal if step.how == "any" else pl.all_horizontal
            return frame.filter(~combine(empty))
        case s.Cast():
            return _cast(frame, step)
        case s.Deduplicate():
            _require(frame, step.columns)
            subset = list(step.columns) or None
            return frame.unique(subset=subset, keep=step.keep, maintain_order=True)
        case s.RegexReplace():
            _require(frame, step.columns)
            return frame.with_columns(
                pl.col(name).str.replace_all(step.pattern, step.replacement)
                for name in step.columns
            )
        case s.SplitColumn():
            names = _require(frame, (step.column,)).names()
            _require_new(names, step.into)
            # The last output keeps any further delimiters, so no text is lost.
            parts = pl.col(step.column).str.splitn(step.delimiter, len(step.into))
            result = frame.with_columns(
                parts.struct.field(f"field_{i}").alias(name)
                for i, name in enumerate(step.into)
            )
            return result.drop(step.column) if step.drop_source else result
        case s.MergeColumns():
            names = _require(frame, step.columns).names()
            if step.drop_sources:
                names = [name for name in names if name not in step.columns]
            _require_new(names, (step.into,))
            texts = [pl.col(name).cast(pl.String) for name in step.columns]
            joined = pl.concat_str(texts, separator=step.separator, ignore_nulls=True)
            # A row with nothing to merge stays null rather than becoming "".
            has_value = pl.any_horizontal([pl.col(n).is_not_null() for n in step.columns])
            merged = pl.when(has_value).then(joined).alias(step.into)
            result = frame.with_columns(merged)
            if step.drop_sources:
                result = result.drop([n for n in step.columns if n != step.into])
            return result
        case s.TreatOutliers():
            return _outliers(frame, step)
        case s.Filter():
            types = _require(frame, tuple(c.column for c in step.conditions))
            exprs = [_condition(c, types) for c in step.conditions]
            combine = pl.all_horizontal if step.combine == "and" else pl.any_horizontal
            return frame.filter(combine(exprs))
        case s.Join():
            return _join(frame, step, resolve)
        case s.Pivot():
            _require(frame, (*step.index, step.on, step.values))
            _require_new(list(step.index), step.on_values)
            # Aggregate explicitly so empty cells are null for every aggregation.
            return frame.group_by(list(step.index), maintain_order=True).agg(
                pl.when((pl.col(step.on).cast(pl.String) == wanted).any())
                .then(
                    _aggregate(
                        pl.col(step.values).filter(pl.col(step.on).cast(pl.String) == wanted),
                        step.aggregation,
                    )
                )
                .alias(wanted)
                for wanted in step.on_values
            )
        case s.GroupBy():
            _require(frame, (*step.by, *(m.column for m in step.measures)))
            _require_new(list(step.by), tuple(m.alias for m in step.measures))
            return frame.group_by(list(step.by), maintain_order=True).agg(
                _aggregate(pl.col(m.column), m.aggregation).alias(m.alias)
                for m in step.measures
            )
        case s.DropColumns():
            _require(frame, step.columns)
            return frame.drop(list(step.columns))
        case _:
            assert_never(step)


def compile_pipeline(
    source: pl.LazyFrame, pipeline: s.Pipeline, resolve: DatasetResolver | None = None
) -> pl.LazyFrame:
    """Build the full query. Schema errors are reported against the failing step."""
    frame = source
    for step in pipeline.steps:
        if not step.enabled:
            continue
        try:
            frame = apply_step(frame, step, resolve)
            frame.collect_schema()
        except (ValueError, pl.exceptions.PolarsError) as error:
            raise PipelineError(str(error), step.id) from error
    return frame


def _collect(frame: pl.LazyFrame) -> pl.DataFrame:
    try:
        return frame.collect()
    except pl.exceptions.PolarsError as error:
        # Data errors (a bad value in a strict cast) only appear at execution.
        raise PipelineError(f"execution failed: {error}") from error


def run(
    source: pl.LazyFrame, pipeline: s.Pipeline, resolve: DatasetResolver | None = None
) -> pl.DataFrame:
    return _collect(compile_pipeline(source, pipeline, resolve))


def preview(
    source: pl.LazyFrame,
    pipeline: s.Pipeline,
    resolve: DatasetResolver | None = None,
    sample_rows: int = 10_000,
) -> pl.DataFrame:
    """Run on the first rows of the source. Results are indicative, not final."""
    return run(source.head(sample_rows), pipeline, resolve)

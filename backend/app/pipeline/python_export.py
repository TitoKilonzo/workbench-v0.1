"""Render a pipeline as a standalone, readable Polars script."""

from typing import assert_never

from app.pipeline import schema as s

_TYPES: dict[s.DataType, str] = {
    "string": "pl.String", "integer": "pl.Int64", "float": "pl.Float64",
    "boolean": "pl.Boolean", "date": "pl.Date", "datetime": "pl.Datetime",
}
_BOOLEANS = ('{"true": True, "yes": True, "1": True, '
             '"false": False, "no": False, "0": False}')


def _col(name: str) -> str:
    return f"pl.col({name!r})"


def _agg(expr: str, how: s.Aggregation) -> str:
    return f"{expr}.{how}()"


_TYPED_HELPER = '''def typed(df: pl.LazyFrame, column: str, value: object) -> object:
    """Convert a literal to the column type (JSON has no date type)."""
    dtype = df.collect_schema()[column]
    if dtype == pl.Date or dtype == pl.Datetime:
        text = pl.Series([value])
        parsed = text.str.to_date() if dtype == pl.Date else text.str.to_datetime()
        return parsed.cast(dtype).item()
    if dtype == pl.Boolean and isinstance(value, str):
        return value.lower() == "true"
    return pl.Series([value]).cast(dtype).item()
'''


def _fill_value(step: s.FillNulls, name: str) -> list[str]:
    return [
        f"fill = pl.lit(typed(df, {name!r}, {step.value!r}), "
        f"dtype=df.collect_schema()[{name!r}])",
        f"df = df.with_columns({_col(name)}.fill_null(fill))",
    ]


def _fill(step: s.FillNulls) -> list[str]:
    if step.strategy == "value":
        return [line for name in step.columns for line in _fill_value(step, name)]
    template = {
        "mean": "{c}.fill_null({c}.mean())",
        "median": "{c}.fill_null({c}.median())",
        "mode": "{c}.fill_null({c}.drop_nulls().mode().sort().first())",
        "forward": "{c}.forward_fill()",
        "backward": "{c}.backward_fill()",
    }[step.strategy]
    exprs = ", ".join(template.format(c=_col(n)) for n in step.columns)
    return [f"df = df.with_columns({exprs})"]


def _cast(step: s.Cast) -> list[str]:
    strict = step.on_error == "fail"
    lines: list[str] = []
    for name in step.columns:
        column = _col(name)
        general = f"{column}.cast({_TYPES[step.to]}, strict={strict})"
        if step.to in ("date", "datetime"):
            method = "to_date" if step.to == "date" else "to_datetime"
            text = f"{column}.str.{method}({step.format!r}, strict={strict})"
        elif step.to == "boolean":
            default = "" if strict else "default=None, "
            text = (f"{column}.str.strip_chars().str.to_lowercase().replace_strict("
                    f"{_BOOLEANS}, {default}return_dtype=pl.Boolean).alias({name!r})")
        else:
            lines.append(f"df = df.with_columns({general})")
            continue
        lines.append(
            f"is_text = df.collect_schema()[{name!r}] == pl.String\n"
            f"df = df.with_columns(\n    {text}\n    if is_text else {general}\n)"
        )
    return lines


def _outliers(step: s.TreatOutliers) -> list[str]:
    setup: list[str] = []
    exprs: list[str] = []
    for i, name in enumerate(step.columns):
        c = _col(name)
        q1, q3 = f'{c}.quantile(0.25, "linear")', f'{c}.quantile(0.75, "linear")'
        setup += [
            f"low_{i} = {q1} - {step.iqr_factor} * ({q3} - {q1})",
            f"high_{i} = {q3} + {step.iqr_factor} * ({q3} - {q1})",
        ]
        if step.action == "clip":
            exprs.append(f"{c}.cast(pl.Float64).clip(low_{i}, high_{i})")
        elif step.action == "null":
            exprs.append(f"pl.when({c}.is_between(low_{i}, high_{i}))"
                         f".then({c}).otherwise(None).alias({name!r})")
        else:
            exprs.append(f"{c}.is_between(low_{i}, high_{i}).fill_null(True)")
    method = "filter" if step.action == "drop" else "with_columns"
    return [*setup, f"df = df.{method}({', '.join(exprs)})"]


def _value(c: s.Condition, value: object) -> str:
    if isinstance(value, str) and c.operator != "contains":
        return f"typed(df, {c.column!r}, {value!r})"
    return repr(value)


def _condition(c: s.Condition) -> str:
    column = _col(c.column)
    if c.operator in ("is_null", "not_null"):
        return f"{column}.{'is_null' if c.operator == 'is_null' else 'is_not_null'}()"
    if isinstance(c.value, tuple):
        items = ", ".join(_value(c, v) for v in c.value)
        return f"{column}.is_in([{items}])"
    if c.operator == "contains":
        return f"{column}.str.contains({c.value!r}, literal=True)"
    return f"{column}.{c.operator}({_value(c, c.value)})"


def _step(step: s.Step) -> list[str]:
    match step:
        case s.FillNulls():
            return _fill(step)
        case s.DropNulls():
            fn = "any_horizontal" if step.how == "any" else "all_horizontal"
            nulls = ", ".join(f"{_col(n)}.is_null()" for n in step.columns)
            return [f"df = df.filter(~pl.{fn}({nulls}))"]
        case s.Cast():
            return _cast(step)
        case s.Deduplicate():
            subset = list(step.columns) or None
            return [f"df = df.unique(subset={subset!r}, keep={step.keep!r}, "
                    "maintain_order=True)"]
        case s.RegexReplace():
            exprs = ", ".join(
                f"{_col(n)}.str.replace_all({step.pattern!r}, {step.replacement!r})"
                for n in step.columns
            )
            return [f"df = df.with_columns({exprs})"]
        case s.SplitColumn():
            parts = f"{_col(step.column)}.str.splitn({step.delimiter!r}, {len(step.into)})"
            exprs = ", ".join(
                f"{parts}.struct.field('field_{i}').alias({n!r})"
                for i, n in enumerate(step.into)
            )
            lines = [f"df = df.with_columns({exprs})"]
            if step.drop_source:
                lines.append(f"df = df.drop({step.column!r})")
            return lines
        case s.MergeColumns():
            cols = ", ".join(f"{_col(n)}.cast(pl.String)" for n in step.columns)
            present = ", ".join(f"{_col(n)}.is_not_null()" for n in step.columns)
            lines = [
                f"joined = pl.concat_str([{cols}], separator={step.separator!r}, "
                "ignore_nulls=True)",
                f"df = df.with_columns(pl.when(pl.any_horizontal([{present}]))"
                f".then(joined).alias({step.into!r}))",
            ]
            dropped = [n for n in step.columns if n != step.into]
            if step.drop_sources:
                lines.append(f"df = df.drop({dropped!r})")
            return lines
        case s.TreatOutliers():
            return _outliers(step)
        case s.Filter():
            fn = "all_horizontal" if step.combine == "and" else "any_horizontal"
            conditions = ",\n    ".join(_condition(c) for c in step.conditions)
            return [f"df = df.filter(pl.{fn}([\n    {conditions}\n]))"]
        case s.Join():
            return [
                f"other = load(DATA_VERSIONS[{step.dataset_version_id!r}])",
                f"df = df.join(other, left_on={list(step.left_on)!r}, "
                f"right_on={list(step.right_on)!r},\n             how={step.how!r}, "
                f"suffix={step.suffix!r}, coalesce=True, maintain_order='left')",
            ]
        case s.Pivot():
            pivoted: list[str] = []
            for wanted in step.on_values:
                match_ = f"({_col(step.on)}.cast(pl.String) == {wanted!r})"
                value = _agg(f"{_col(step.values)}.filter{match_}", step.aggregation)
                pivoted.append(f"pl.when({match_}.any()).then({value}).alias({wanted!r})")
            body = ",\n    ".join(pivoted)
            return [f"df = df.group_by({list(step.index)!r}, maintain_order=True).agg(\n"
                    f"    {body}\n)"]
        case s.GroupBy():
            body = ",\n    ".join(
                f"{_agg(_col(m.column), m.aggregation)}.alias({m.alias!r})"
                for m in step.measures
            )
            return [f"df = df.group_by({list(step.by)!r}, maintain_order=True).agg(\n"
                    f"    {body}\n)"]
        case s.DropColumns():
            return [f"df = df.drop({list(step.columns)!r})"]
        case _:
            assert_never(step)


def to_python(pipeline: s.Pipeline) -> str:
    active = [step for step in pipeline.steps if step.enabled]
    joins = sorted({st.dataset_version_id for st in active if isinstance(st, s.Join)})
    lines = [
        '"""Generated by the workbench. Usage: python pipeline.py input.csv output.parquet"""',
        "",
        "import sys",
        "",
        "import polars as pl",
        "",
        "# Set the file path for each joined dataset version.",
        "DATA_VERSIONS: dict[str, str] = {" + ", ".join(f"{j!r}: ''" for j in joins) + "}",
        "",
        "",
        "def load(path: str) -> pl.LazyFrame:",
        '    if path.endswith(".parquet"):',
        "        return pl.scan_parquet(path)",
        "    return pl.read_csv(path, infer_schema_length=None, try_parse_dates=True).lazy()",
        "",
        "",
        *_TYPED_HELPER.split("\n"),
        "",
        "def transform(df: pl.LazyFrame) -> pl.LazyFrame:",
    ]
    for number, step in enumerate(active, 1):
        lines.append(f"    # {number}. {step.op}")
        for chunk in _step(step):
            lines += [f"    {line}" for line in chunk.split("\n")]
    lines += [
        "    return df",
        "",
        "",
        'if __name__ == "__main__":',
        "    transform(load(sys.argv[1])).collect().write_parquet(sys.argv[2])",
        "",
    ]
    return "\n".join(lines)

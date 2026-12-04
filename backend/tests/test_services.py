import io
import json
import zipfile
from pathlib import Path
from typing import Any

import openpyxl
import polars as pl
import pytest
from polars.testing import assert_frame_equal

from app.charts.query import ChartSpec, run_chart
from app.exports import files
from app.ingestion.readers import IngestionError, read_file
from app.pipeline import Pipeline, run
from app.pipeline.python_export import to_python
from app.profiling.profile import profile
from app.reports import build
from app.sql.sandbox import SqlError, run_sql

DATA = pl.DataFrame({
    "city": ["Nairobi", "Nairobi", "Mombasa", None, "Kisumu "],
    "code": ["a-1", "a-1", "b-2", "c-3", "d-4"],
    "qty": ["1", "1", "2", "3", "4"],
    "sales": [10, 10, None, 20, 1000],
    "flag": ["yes", "yes", "no", "no", "yes"],
    "day": ["2026-01-01", "2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"],
})

STEPS: list[dict[str, Any]] = [
    {"op": "fill_nulls", "columns": ["city"], "strategy": "value", "value": "?"},
    {"op": "fill_nulls", "columns": ["sales"], "strategy": "median"},
    {"op": "drop_nulls", "columns": ["city"]},
    {"op": "cast", "columns": ["qty"], "to": "integer"},
    {"op": "cast", "columns": ["flag"], "to": "boolean", "on_error": "null"},
    {"op": "cast", "columns": ["day"], "to": "date"},
    {"op": "deduplicate"},
    {"op": "regex_replace", "columns": ["city"], "pattern": r"^\s+|\s+$", "replacement": ""},
    {"op": "split_column", "column": "code", "delimiter": "-", "into": ["k", "n"]},
    {"op": "merge_columns", "columns": ["city", "k"], "into": "key"},
    {"op": "treat_outliers", "columns": ["sales"], "action": "clip"},
    {"op": "filter", "conditions": [{"column": "qty", "operator": "ge", "value": 1},
                                    {"column": "n", "operator": "in", "value": ["1", "2", "3"]}]},
    {"op": "drop_columns", "columns": ["day"]},
]
TAILS: list[list[dict[str, Any]]] = [
    [],
    [{"op": "group_by", "by": ["flag"],
      "measures": [{"column": "sales", "aggregation": "sum", "alias": "total"}]}],
    [{"op": "pivot", "index": ["flag"], "on": "n", "on_values": ["1", "2"], "values": "sales"}],
    [{"op": "cast", "columns": ["qty"], "to": "float"},
     {"op": "fill_nulls", "columns": ["qty"], "strategy": "value", "value": "5"},
     {"op": "filter", "conditions": [{"column": "key", "operator": "ne", "value": "x"}]}],
    [{"op": "join", "dataset_version_id": "v1", "left_on": ["n"], "right_on": ["n"]}],
]


@pytest.mark.parametrize("tail", TAILS)
def test_python_export_matches_compiler(tail: list[dict[str, Any]], tmp_path: Path) -> None:
    pipeline = Pipeline.model_validate(
        {"steps": [{"id": str(i), **s} for i, s in enumerate(STEPS + tail)]})
    other = pl.DataFrame({"n": ["1", "2"], "label": ["one", "two"]})
    other.write_parquet(tmp_path / "other.parquet")
    script = to_python(pipeline).replace("'v1': ''", f"'v1': {str(tmp_path / 'other.parquet')!r}")
    namespace: dict[str, Any] = {"__name__": "exported"}
    exec(compile(script, "pipeline.py", "exec"), namespace)
    expected = run(DATA.lazy(), pipeline, lambda _: other.lazy())
    assert_frame_equal(namespace["transform"](DATA.lazy()).collect(), expected)


def test_profile_fixes_are_valid_and_apply() -> None:
    result = profile(DATA)
    assert result["duplicate_rows"] == 1
    kinds = {(i["kind"], i["column"]) for i in result["issues"]}
    assert {("nulls", "city"), ("outliers", "sales"), ("whitespace", "city"),
            ("type", "qty"), ("type", "day"), ("duplicates", None)} <= kinds
    for number, issue in enumerate(result["issues"]):
        step = Pipeline.model_validate({"steps": [{"id": str(number), **issue["fix"]}]})
        run(DATA.lazy(), step)
    json.dumps(result, allow_nan=False)


def test_profile_keeps_leading_zero_codes_as_text() -> None:
    assert profile(pl.DataFrame({"phone": ["0712", "0799"]}))["issues"] == []


@pytest.mark.parametrize("spec", [
    {"type": "bar", "x": "city"},
    {"type": "line", "x": "day", "y": "sales", "aggregation": "sum", "series": "flag"},
    {"type": "pie", "x": "flag"},
    {"type": "histogram", "x": "sales"},
    {"type": "scatter", "x": "sales", "y": "sales"},
])
def test_charts_return_aggregates(spec: dict[str, Any]) -> None:
    assert run_chart(DATA.lazy(), ChartSpec.model_validate(spec))["data"]


def test_chart_filters_and_errors() -> None:
    spec = ChartSpec.model_validate({"type": "bar", "x": "flag", "filters": [
        {"column": "flag", "operator": "eq", "value": "no"}]})
    assert run_chart(DATA.lazy(), spec)["data"] == [{"x": "no", "y": 2}]
    with pytest.raises(ValueError, match="numeric"):
        run_chart(DATA.lazy(), ChartSpec(type="bar", x="flag", y="city", aggregation="sum"))


def test_excel_export_keeps_formulas_as_text() -> None:
    frame = pl.DataFrame({"a": ["=1+1"], "b": [2]})
    book = openpyxl.load_workbook(io.BytesIO(files.to_excel(frame, "t")))
    assert book.sheetnames == ["Data", "Summary"]
    assert book["Data"]["A2"].value == "=1+1"
    assert book["Data"]["A2"].data_type == "s"
    assert len(book["Summary"]._charts) in (0, 1)  # openpyxl may not load charts
    assert files.to_csv(frame).decode().splitlines()[1] == "'=1+1,2"


def test_excel_has_native_chart_and_powerbi_bundle() -> None:
    with zipfile.ZipFile(io.BytesIO(files.to_excel(DATA, "t"))) as archive:
        assert "xl/charts/chart1.xml" in archive.namelist()
    with zipfile.ZipFile(io.BytesIO(files.to_powerbi_bundle(DATA, "t"))) as archive:
        model = json.loads(archive.read("model.json"))
        assert model["tables"][0]["rows"] == 5
        assert_frame_equal(pl.read_parquet(io.BytesIO(archive.read("data.parquet"))), DATA)


def test_reports_render() -> None:
    report = build.Report("T <&>", 5, [("a", "String", 0)],
                          [build.Section("H", "n < 1 & 2", [{"x": "a", "y": 1}])])
    assert build.to_pdf(report).startswith(b"%PDF")
    assert build.to_docx(report).startswith(b"PK")
    assert build.to_pptx(report).startswith(b"PK")


def test_sql_sandbox(tmp_path: Path) -> None:
    path = tmp_path / "d.parquet"
    DATA.write_parquet(path)
    out = run_sql("select flag, count(*) c from t group by 1 order by 1", {"t": path})
    assert out["rows"] == [["no", 2], ["yes", 3]]
    secret = tmp_path / "secret.csv"
    secret.write_text("x\n1\n")
    for query in (f"select * from read_csv('{secret}')", f"select * from '{path}'",
                  "drop table t", "select 1; select 2", "set enable_external_access = true",
                  f"copy t to '{tmp_path}/x.csv'", "attach 'x.db'"):
        with pytest.raises(SqlError):
            run_sql(query, {"t": path})
    with pytest.raises(SqlError, match="exceeded"):
        run_sql("select count(*) from range(100000000) a, range(100000000) b "
                "where a.range = b.range + 1", {}, timeout_seconds=0.2)


def test_ingestion(tmp_path: Path) -> None:
    for name, write in (("a.csv", DATA.write_csv), ("a.parquet", DATA.write_parquet),
                        ("a.json", DATA.write_json), ("a.xlsx", DATA.write_excel)):
        path = tmp_path / name
        write(path)
        assert read_file(path, name).height == 5, name
    with pytest.raises(IngestionError, match="unsupported"):
        read_file(tmp_path / "a.csv", "a.exe")


def test_python_export_handles_date_literals() -> None:
    frame = DATA.with_columns(pl.col("day").str.to_date())
    pipeline = Pipeline.model_validate({"steps": [
        {"id": "a", "op": "filter",
         "conditions": [{"column": "day", "operator": "ge", "value": "2026-01-02"}]},
        {"id": "b", "op": "fill_nulls", "columns": ["city"], "strategy": "value", "value": "?"},
    ]})
    namespace: dict[str, Any] = {"__name__": "exported"}
    exec(compile(to_python(pipeline), "pipeline.py", "exec"), namespace)
    expected = run(frame.lazy(), pipeline)
    assert expected.height == 3
    assert_frame_equal(namespace["transform"](frame.lazy()).collect(), expected)


@pytest.mark.parametrize(("early", "late"), [
    ("1", "1.5"), ("1", "abc"), ("2026-01-01", "unknown"), ("true", "maybe")])
def test_csv_keeps_values_that_differ_late_in_the_file(
        early: str, late: str, tmp_path: Path) -> None:
    path = tmp_path / "late.csv"
    path.write_text("a\n" + f"{early}\n" * 10_050 + f"{late}\n")
    frame = read_file(path, "late.csv")
    assert frame.height == 10_051
    assert str(frame["a"][-1]) == late

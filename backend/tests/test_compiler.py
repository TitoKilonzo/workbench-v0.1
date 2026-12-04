from typing import Any

import polars as pl
import pytest
from pydantic import ValidationError

from app.pipeline import Pipeline, PipelineError, preview, run


def frame() -> pl.LazyFrame:
    return pl.LazyFrame(
        {
            "city": ["Nairobi", "Nairobi", "Mombasa", None],
            "name": ["a-1", "a-1", "b-2-x", "c-3"],
            "sales": [10, 10, None, 1000],
        }
    )


def apply(*steps: dict[str, Any], source: pl.LazyFrame | None = None) -> pl.DataFrame:
    pipeline = Pipeline.model_validate(
        {"steps": [{"id": f"s{i}", **step} for i, step in enumerate(steps)]}
    )
    return run(frame() if source is None else source, pipeline)


def test_fill_value_and_median() -> None:
    out = apply(
        {"op": "fill_nulls", "columns": ["city"], "strategy": "value", "value": "?"},
        {"op": "fill_nulls", "columns": ["sales"], "strategy": "median"},
    )
    assert out["city"][3] == "?"
    assert out["sales"][2] == 10


def test_fill_mode() -> None:
    out = apply({"op": "fill_nulls", "columns": ["city"], "strategy": "mode"})
    assert out["city"][3] == "Nairobi"


def test_drop_nulls_and_deduplicate() -> None:
    out = apply({"op": "drop_nulls", "columns": ["city", "sales"]}, {"op": "deduplicate"})
    assert out.height == 1


def test_cast_failure_modes() -> None:
    step = {"op": "cast", "columns": ["name"], "to": "integer"}
    with pytest.raises(PipelineError, match="execution failed"):
        apply(step)
    assert apply({**step, "on_error": "null"})["name"].null_count() == 4


def test_cast_text_to_boolean_and_date() -> None:
    source = pl.LazyFrame({"flag": [" Yes", "no"], "day": ["03/12/2026", "04/12/2026"]})
    out = apply(
        {"op": "cast", "columns": ["flag"], "to": "boolean"},
        {"op": "cast", "columns": ["day"], "to": "date", "format": "%d/%m/%Y"},
        source=source,
    )
    assert out["flag"].to_list() == [True, False]
    assert out["day"].dt.day().to_list() == [3, 4]
    with pytest.raises(PipelineError):
        apply({"op": "cast", "columns": ["flag"], "to": "boolean"},
              source=pl.LazyFrame({"flag": ["maybe"]}))


def test_regex_split_merge() -> None:
    out = apply(
        {"op": "regex_replace", "columns": ["city"], "pattern": "^N.*", "replacement": "NBO"},
        {"op": "split_column", "column": "name", "delimiter": "-", "into": ["k", "v"]},
        {"op": "merge_columns", "columns": ["city", "k"], "into": "key", "separator": "/"},
    )
    assert out["v"].to_list() == ["1", "1", "2-x", "3"]
    assert out["key"].to_list() == ["NBO/a", "NBO/a", "Mombasa/b", "c"]


@pytest.mark.parametrize("action", ["clip", "null", "drop"])
def test_outliers(action: str) -> None:
    source = pl.LazyFrame({"x": [1, 2, 3, 4, 100, None]})
    out = apply({"op": "treat_outliers", "columns": ["x"], "action": action}, source=source)
    # Q1=2, Q3=4, so the upper bound is 7.
    expected = {
        "clip": [1.0, 2.0, 3.0, 4.0, 7.0, None],
        "null": [1, 2, 3, 4, None, None],
        "drop": [1, 2, 3, 4, None],
    }
    assert out["x"].to_list() == expected[action]


def test_filter_or() -> None:
    out = apply(
        {
            "op": "filter",
            "combine": "or",
            "conditions": [
                {"column": "city", "operator": "eq", "value": "Mombasa"},
                {"column": "sales", "operator": "gt", "value": 500},
            ],
        }
    )
    assert out.height == 2


def test_join_uses_pinned_version() -> None:
    pipeline = Pipeline.model_validate(
        {"steps": [{"id": "j", "op": "join", "dataset_version_id": "v1",
                    "left_on": ["city"], "right_on": ["town"]}]}
    )
    regions = pl.LazyFrame({"town": ["Nairobi"], "region": ["Central"]})
    out = run(frame(), pipeline, resolve={"v1": regions}.__getitem__)
    assert out["region"].to_list() == ["Central", "Central", None, None]
    with pytest.raises(PipelineError, match="resolver"):
        run(frame(), pipeline)


def test_group_by_and_pivot() -> None:
    grouped = apply(
        {"op": "group_by", "by": ["city"],
         "measures": [{"column": "sales", "aggregation": "sum", "alias": "total"}]}
    )
    assert grouped["total"].to_list() == [20, 0, 1000]
    pivoted = apply(
        {"op": "pivot", "index": ["name"], "on": "city",
         "on_values": ["Nairobi", "Kisumu"], "values": "sales"}
    )
    assert pivoted.columns == ["name", "Nairobi", "Kisumu"]
    assert pivoted["Nairobi"].to_list() == [20, None, None]
    assert pivoted["Kisumu"].null_count() == 3


def test_errors_name_the_step() -> None:
    with pytest.raises(PipelineError, match="missing columns: nope") as caught:
        apply({"op": "drop_nulls", "columns": ["nope"]})
    assert caught.value.step_id == "s0"


def test_split_refuses_to_overwrite() -> None:
    with pytest.raises(PipelineError, match="already exist"):
        apply({"op": "split_column", "column": "name", "delimiter": "-", "into": ["city", "v"]})


def test_schema_rejects_bad_input() -> None:
    for step in (
        {"op": "drop_table"},
        {"op": "deduplicate", "surprise": 1},
        {"op": "fill_nulls", "columns": ["a"], "strategy": "value"},
    ):
        with pytest.raises(ValidationError):
            apply(step)


def test_edit_round_trip_and_disabled_steps() -> None:
    pipeline = Pipeline.model_validate(
        {"steps": [
            {"id": "a", "op": "deduplicate"},
            {"id": "b", "op": "drop_nulls", "columns": ["city"], "enabled": False},
        ]}
    )
    assert [s.id for s in pipeline.move("b", 0).steps] == ["b", "a"]
    assert [s.id for s in pipeline.remove("a").steps] == ["b"]
    assert [s.id for s in pipeline.steps] == ["a", "b"]  # original untouched
    assert Pipeline.model_validate_json(pipeline.model_dump_json()) == pipeline
    assert run(frame(), pipeline).height == 3


def test_preview_samples_the_source() -> None:
    assert preview(frame(), Pipeline(), sample_rows=2).height == 2


def test_fill_value_must_fit_the_column() -> None:
    step = {"op": "fill_nulls", "columns": ["sales"], "strategy": "value"}
    assert apply({**step, "value": 0})["sales"][2] == 0
    for bad in (1.5, "abc"):
        with pytest.raises(PipelineError):
            apply({**step, "value": bad})


def test_fill_date_from_iso_text() -> None:
    source = pl.LazyFrame({"d": [None]}, schema={"d": pl.Date})
    out = apply({"op": "fill_nulls", "columns": ["d"], "strategy": "value",
                 "value": "2026-12-03"}, source=source)
    assert str(out["d"][0]) == "2026-12-03"


def test_merge_of_all_nulls_stays_null() -> None:
    source = pl.LazyFrame({"a": [None], "b": [None]}, schema={"a": pl.String, "b": pl.String})
    out = apply({"op": "merge_columns", "columns": ["a", "b"], "into": "c"}, source=source)
    assert out["c"].to_list() == [None]


def test_date_filters_and_text_fill_values() -> None:
    source = pl.LazyFrame(
        {"d": ["2026-01-01", "2026-02-01"], "f": [1.0, None], "b": [True, None]}
    ).with_columns(pl.col("d").str.to_date())
    for operator, value, rows in (("eq", "2026-01-01", 1), ("ge", "2026-01-15", 1),
                                  ("in", ["2026-02-01"], 1)):
        step = {"op": "filter",
                "conditions": [{"column": "d", "operator": operator, "value": value}]}
        assert apply(step, source=source).height == rows
    out = apply(
        {"op": "fill_nulls", "columns": ["f"], "strategy": "value", "value": "5"},
        {"op": "fill_nulls", "columns": ["b"], "strategy": "value", "value": "false"},
        source=source,
    )
    assert out["f"].to_list() == [1.0, 5.0]
    assert out["b"].to_list() == [True, False]

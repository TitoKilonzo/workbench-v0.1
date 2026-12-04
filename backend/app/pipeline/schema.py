"""Pipeline steps as data. Every model is frozen and rejects unknown fields."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

DataType = Literal["string", "integer", "float", "boolean", "date", "datetime"]
Scalar = str | int | float | bool
Aggregation = Literal["sum", "mean", "median", "min", "max", "count", "n_unique", "first"]
Columns = Annotated[tuple[str, ...], Field(min_length=1)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class BaseStep(Model):
    id: str = Field(min_length=1)
    enabled: bool = True


class FillNulls(BaseStep):
    op: Literal["fill_nulls"] = "fill_nulls"
    columns: Columns
    strategy: Literal["value", "mean", "median", "mode", "forward", "backward"]
    value: Scalar | None = None

    @model_validator(mode="after")
    def check_value(self) -> Self:
        if (self.strategy == "value") != (self.value is not None):
            raise ValueError("'value' is required for, and only for, strategy 'value'")
        return self


class DropNulls(BaseStep):
    op: Literal["drop_nulls"] = "drop_nulls"
    columns: Columns
    how: Literal["any", "all"] = "any"


class Cast(BaseStep):
    op: Literal["cast"] = "cast"
    columns: Columns
    to: DataType
    on_error: Literal["fail", "null"] = "fail"
    format: str | None = None  # strptime format for text to date or datetime


class Deduplicate(BaseStep):
    op: Literal["deduplicate"] = "deduplicate"
    columns: tuple[str, ...] = ()  # empty means all columns
    keep: Literal["first", "last", "none"] = "first"


class RegexReplace(BaseStep):
    op: Literal["regex_replace"] = "regex_replace"
    columns: Columns
    pattern: str = Field(min_length=1)
    replacement: str


class SplitColumn(BaseStep):
    op: Literal["split_column"] = "split_column"
    column: str
    delimiter: str = Field(min_length=1)
    into: Annotated[tuple[str, ...], Field(min_length=2)]
    drop_source: bool = True


class MergeColumns(BaseStep):
    op: Literal["merge_columns"] = "merge_columns"
    columns: Annotated[tuple[str, ...], Field(min_length=2)]
    into: str = Field(min_length=1)
    separator: str = " "
    drop_sources: bool = True


class TreatOutliers(BaseStep):
    op: Literal["treat_outliers"] = "treat_outliers"
    columns: Columns
    action: Literal["clip", "null", "drop"]
    iqr_factor: float = Field(default=1.5, gt=0)


class Condition(Model):
    column: str
    operator: Literal[
        "eq", "ne", "gt", "ge", "lt", "le", "in", "contains", "is_null", "not_null"
    ]
    value: Scalar | tuple[Scalar, ...] | None = None

    @model_validator(mode="after")
    def check_value(self) -> Self:
        if self.operator in ("is_null", "not_null"):
            valid = self.value is None
        elif self.operator == "in":
            valid = isinstance(self.value, tuple)
        elif self.operator == "contains":
            valid = isinstance(self.value, str)
        else:
            valid = self.value is not None and not isinstance(self.value, tuple)
        if not valid:
            raise ValueError(f"invalid value for operator '{self.operator}'")
        return self


class Filter(BaseStep):
    op: Literal["filter"] = "filter"
    conditions: Annotated[tuple[Condition, ...], Field(min_length=1)]
    combine: Literal["and", "or"] = "and"


class Join(BaseStep):
    op: Literal["join"] = "join"
    dataset_version_id: str  # pins an immutable version, so replay is stable
    left_on: Columns
    right_on: Columns
    how: Literal["inner", "left", "full", "semi", "anti"] = "left"
    suffix: str = Field(default="_right", min_length=1)

    @model_validator(mode="after")
    def check_keys(self) -> Self:
        if len(self.left_on) != len(self.right_on):
            raise ValueError("'left_on' and 'right_on' must have the same length")
        return self


class Pivot(BaseStep):
    op: Literal["pivot"] = "pivot"
    index: Columns
    on: str
    # Listed explicitly so the output schema does not change from file to file.
    on_values: Columns
    values: str
    aggregation: Aggregation = "sum"


class Measure(Model):
    column: str
    aggregation: Aggregation
    alias: str = Field(min_length=1)


class GroupBy(BaseStep):
    op: Literal["group_by"] = "group_by"
    by: Columns
    measures: Annotated[tuple[Measure, ...], Field(min_length=1)]


class DropColumns(BaseStep):
    op: Literal["drop_columns"] = "drop_columns"
    columns: Columns


Step = Annotated[
    FillNulls | DropNulls | Cast | Deduplicate | RegexReplace | SplitColumn
    | MergeColumns | TreatOutliers | Filter | Join | Pivot | GroupBy | DropColumns,
    Field(discriminator="op"),
]


class Pipeline(Model):
    """An ordered list of steps. Edits return a new pipeline, so undo is history."""

    schema_version: Literal[1] = 1
    steps: tuple[Step, ...] = ()

    @model_validator(mode="after")
    def check_unique_ids(self) -> Self:
        ids = [step.id for step in self.steps]
        if len(ids) != len(set(ids)):
            raise ValueError("step ids must be unique")
        return self

    def _replace(self, steps: list[Step]) -> "Pipeline":
        return Pipeline(steps=tuple(steps))

    def _index(self, step_id: str) -> int:
        for position, step in enumerate(self.steps):
            if step.id == step_id:
                return position
        raise KeyError(f"no step with id '{step_id}'")

    def add(self, step: Step) -> "Pipeline":
        return self._replace([*self.steps, step])

    def remove(self, step_id: str) -> "Pipeline":
        steps = list(self.steps)
        del steps[self._index(step_id)]
        return self._replace(steps)

    def move(self, step_id: str, to: int) -> "Pipeline":
        if not 0 <= to < len(self.steps):
            raise IndexError(f"position {to} is out of range")
        steps = list(self.steps)
        steps.insert(to, steps.pop(self._index(step_id)))
        return self._replace(steps)

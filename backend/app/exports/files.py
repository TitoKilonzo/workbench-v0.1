"""Excel, CSV, Parquet and Power BI bundle exports."""

import io
import json
import zipfile
from typing import Any

import polars as pl
import xlsxwriter

EXCEL_MAX_ROWS = 1_048_575
EXCEL_MAX_COLUMNS = 16_384


class ExportError(Exception):
    """The dataset cannot be written in the requested format."""


def to_csv(frame: pl.DataFrame) -> bytes:
    # Neutralise text that spreadsheet programs would execute as a formula.
    risky = [
        pl.when(pl.col(n).str.contains(r"^[=+@\t\r]"))
        .then(pl.lit("'") + pl.col(n)).otherwise(pl.col(n)).alias(n)
        for n, t in frame.schema.items() if t == pl.String
    ]
    return frame.with_columns(risky).write_csv().encode("utf-8")


def to_parquet(frame: pl.DataFrame) -> bytes:
    buffer = io.BytesIO()
    frame.write_parquet(buffer, compression="zstd")
    return buffer.getvalue()


def to_excel(frame: pl.DataFrame, title: str) -> bytes:
    if frame.height > EXCEL_MAX_ROWS or frame.width > EXCEL_MAX_COLUMNS:
        raise ExportError("too large for one Excel sheet; export CSV or Parquet instead")
    buffer = io.BytesIO()
    book = xlsxwriter.Workbook(
        buffer, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False,
                 "nan_inf_to_errors": True, "remove_timezone": True})
    header = book.add_format({"bold": True, "font_color": "#FAFAFA", "bg_color": "#0047AB"})
    date = book.add_format({"num_format": "yyyy-mm-dd"})
    stamp = book.add_format({"num_format": "yyyy-mm-dd hh:mm:ss"})

    data = book.add_worksheet("Data")
    for col, (name, dtype) in enumerate(frame.schema.items()):
        data.write_string(0, col, name, header)
        style = date if dtype == pl.Date else stamp if dtype == pl.Datetime else None
        data.set_column(col, col, min(max(len(name) + 4, 14), 50), style)
    for row, values in enumerate(frame.iter_rows(), 1):
        data.write_row(row, 0, values)
    data.freeze_panes(1, 0)
    if frame.height:
        data.autofilter(0, 0, frame.height, frame.width - 1)

    summary = book.add_worksheet("Summary")
    summary.write_row(0, 0, ["Column", "Type", "Missing", "Distinct", "Min", "Max", "Mean"], header)
    summary.set_column(0, 0, 28)
    summary.set_column(1, 6, 16)
    for row, (name, dtype) in enumerate(frame.schema.items(), 1):
        series = frame[name]
        numeric = dtype.is_numeric()
        summary.write_row(row, 0, [
            name, str(dtype), series.null_count(), series.n_unique(),
            series.min() if numeric else None, series.max() if numeric else None,
            series.mean() if numeric else None,
        ])
    last = frame.width
    chart = book.add_chart({"type": "column"})
    assert chart is not None
    chart.add_series({
        "name": "Missing values",
        "categories": ["Summary", 1, 0, last, 0],
        "values": ["Summary", 1, 2, last, 2],
        "fill": {"color": "#0047AB"},
    })
    chart.set_title({"name": f"Missing values: {title}"[:200]})
    chart.set_legend({"none": True})
    summary.insert_chart(last + 3, 0, chart, {"x_scale": 1.5})
    book.close()
    return buffer.getvalue()


def _powerbi_type(dtype: pl.DataType) -> str:
    if dtype.is_integer():
        return "int64"
    if dtype.is_float() or dtype.is_decimal():
        return "double"
    if dtype == pl.Boolean:
        return "boolean"
    if dtype.is_temporal():
        return "dateTime"
    return "string"


def to_powerbi_bundle(frame: pl.DataFrame, table: str) -> bytes:
    """Parquet plus a data model specification (not a .pbix or PBIP project)."""
    model: dict[str, Any] = {
        "specVersion": 1,
        "tables": [{
            "name": table, "source": "data.parquet", "rows": frame.height,
            "columns": [
                {"name": n, "dataType": _powerbi_type(t),
                 "summarizeBy": "sum" if t.is_float() else "none"}
                for n, t in frame.schema.items()
            ],
        }],
        "relationships": [],
        "measures": [],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("data.parquet", to_parquet(frame))
        archive.writestr("model.json", json.dumps(model, indent=2))
        archive.writestr(
            "README.txt",
            "In Power BI Desktop: Get data > Parquet > select data.parquet.\n"
            "model.json lists the intended column types and summarisation.\n")
    return buffer.getvalue()

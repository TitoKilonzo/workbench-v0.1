"""Power BI project (PBIP) export: a TMDL semantic model and an empty report page."""

import io
import json
import re
import zipfile

import polars as pl

from app.exports.files import to_parquet

_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"


def _name(text: str) -> str:
    """Quote a TMDL object name."""
    flat = " ".join(text.split()) or "column"
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", flat):
        return flat
    quoted = flat.replace("'", "''")
    return f"'{quoted}'"


def _type(dtype: pl.DataType) -> str:
    if dtype.is_integer():
        return "int64"
    if dtype.is_float() or dtype.is_decimal():
        return "double"
    if dtype == pl.Boolean:
        return "boolean"
    if dtype == pl.Date or dtype == pl.Datetime:
        return "dateTime"
    return "string"


def _table(frame: pl.DataFrame, table: str) -> str:
    lines = [f"table {_name(table)}", ""]
    for column, dtype in frame.schema.items():
        lines += [f"\tcolumn {_name(column)}", f"\t\tdataType: {_type(dtype)}",
                  "\t\tsummarizeBy: none", f"\t\tsourceColumn: {column}", ""]
    lines += [
        f"\tpartition {_name(table)} = m", "\t\tmode: import", "\t\tsource =",
        "\t\t\t\tlet",
        '\t\t\t\t    Source = Parquet.Document(File.Contents(DataFolder & "\\data.parquet"))',
        "\t\t\t\tin", "\t\t\t\t    Source", "",
    ]
    return "\n".join(lines)


def to_pbip(frame: pl.DataFrame, title: str) -> bytes:
    project = re.sub(r"[^A-Za-z0-9_-]", "_", title)[:60] or "dataset"
    bad = [c for c in frame.columns if any(ch in c for ch in "\r\n\t") or c != c.strip()]
    if bad:
        frame = frame.rename({c: " ".join(c.split()) for c in bad})
    model, report = f"{project}.SemanticModel", f"{project}.Report"
    files: dict[str, str] = {
        f"{project}.pbip": json.dumps({
            "version": "1.0", "artifacts": [{"report": {"path": report}}],
            "settings": {"enableAutoRecovery": True}}, indent=2),
        f"{model}/definition.pbism": json.dumps({"version": "4.0", "settings": {}}, indent=2),
        f"{model}/definition/database.tmdl": "database\n\tcompatibilityLevel: 1567\n",
        f"{model}/definition/model.tmdl": (
            "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\n"
            f"ref table {_name(project)}\n"),
        f"{model}/definition/expressions.tmdl": (
            'expression DataFolder = "C:\\workbench" meta '
            '[IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'),
        f"{model}/definition/tables/{project}.tmdl": _table(frame, project),
        f"{report}/definition.pbir": json.dumps({
            "$schema": f"{_SCHEMA}/item/report/definitionProperties/2.0.0/schema.json",
            "version": "4.0",
            "datasetReference": {"byPath": {"path": f"../{model}"}}}, indent=2),
        f"{report}/report.json": json.dumps({
            "config": json.dumps({"version": "5.37", "themeCollection": {},
                                  "activeSectionIndex": 0}),
            "layoutOptimization": 0,
            "sections": [{"name": "ReportSection", "displayName": "Page 1",
                          "displayOption": 1, "width": 1280, "height": 720,
                          "config": "{}", "filters": "[]", "visualContainers": []}],
        }, indent=2),
        "README.txt": (
            "1. Unzip this folder.\n"
            f"2. Open {project}.pbip in Power BI Desktop.\n"
            "3. Transform data > Edit parameters > set DataFolder to the unzipped folder.\n"
            "4. Refresh.\n"),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, text in files.items():
            archive.writestr(path, text)
        archive.writestr("data.parquet", to_parquet(frame))
    return buffer.getvalue()

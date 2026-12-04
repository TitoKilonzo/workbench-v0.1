"""Read uploaded files into Polars. The original bytes are never modified."""

from pathlib import Path

import polars as pl

SUPPORTED = (".csv", ".tsv", ".xlsx", ".xls", ".json", ".ndjson", ".parquet")


class IngestionError(Exception):
    """The file could not be read."""


def _read_delimited(path: Path, separator: str) -> pl.DataFrame:
    try:
        # Types from a sample are far faster and are right for most files.
        return pl.read_csv(path, separator=separator, infer_schema_length=10_000,
                           try_parse_dates=True)
    except pl.exceptions.ComputeError:
        # A later row did not fit the sampled type: infer from every row.
        return pl.read_csv(path, separator=separator, infer_schema_length=None,
                           try_parse_dates=True)


def read_file(path: Path, filename: str) -> pl.DataFrame:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise IngestionError(f"unsupported file type '{suffix}'; use {', '.join(SUPPORTED)}")
    try:
        if suffix in (".csv", ".tsv"):
            frame = _read_delimited(path, "\t" if suffix == ".tsv" else ",")
        elif suffix in (".xlsx", ".xls"):
            frame = pl.read_excel(path)  # first worksheet
        elif suffix == ".json":
            frame = pl.read_json(path, infer_schema_length=None)
        elif suffix == ".ndjson":
            frame = pl.read_ndjson(path, infer_schema_length=None)
        else:
            frame = pl.read_parquet(path)
    except Exception as error:  # readers raise many unrelated exception types
        raise IngestionError(f"could not read {filename}: {error}") from error
    if frame.width == 0:
        raise IngestionError("the file has no columns")
    nested = [n for n, t in frame.schema.items() if t.is_nested() or t == pl.Binary]
    if nested:
        raise IngestionError(f"nested or binary columns are not supported: {', '.join(nested)}")
    return frame

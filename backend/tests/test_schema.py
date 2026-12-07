"""prisma/schema.prisma, its migrations and the SQLAlchemy models must agree."""

import re
from pathlib import Path

import pytest
from sqlalchemy import UniqueConstraint, create_engine, inspect

from app.db.models import Base
from tests.conftest import POSTGRES

SCHEMA = Path(__file__).parents[2] / "prisma" / "schema.prisma"
SCALARS = {"String", "Int", "Boolean", "DateTime", "Json"}


def prisma_tables() -> dict[str, dict[str, bool]]:
    tables: dict[str, dict[str, bool]] = {}
    for body in re.findall(r"^model \w+ \{(.*?)^\}", SCHEMA.read_text(), re.M | re.S):
        mapped = re.search(r'@@map\("(\w+)"\)', body)
        assert mapped, "every model needs @@map"
        fields = re.findall(r"^\s+(\w+)\s+(\w+)(\?|\[\])?", body, re.M)
        tables[mapped[1]] = {n: opt == "?" for n, kind, opt in fields if kind in SCALARS}
    return tables


def test_prisma_schema_matches_models() -> None:
    expected = {t.name: {c.name: bool(c.nullable) for c in t.columns}
                for t in Base.metadata.sorted_tables}
    assert prisma_tables() == expected


@pytest.mark.skipif(not POSTGRES, reason="set WB_TEST_POSTGRES_URL")
def test_migrations_match_models(database_url: str) -> None:
    engine = create_engine(database_url)
    live = inspect(engine)
    assert set(live.get_table_names()) == set(Base.metadata.tables)
    for table in Base.metadata.sorted_tables:
        columns = {c["name"]: c for c in live.get_columns(table.name)}
        assert set(columns) == {c.name for c in table.columns}, table.name
        for column in table.columns:
            found = columns[column.name]
            assert found["nullable"] == column.nullable, (table.name, column.name)
            expected = column.type.compile(engine.dialect)
            assert found["type"].compile(engine.dialect) == expected, (table.name, column.name)
        assert {i["name"] for i in live.get_indexes(table.name)
                if not i["unique"]} == {i.name for i in table.indexes}
        assert {tuple(u["column_names"]) for u in live.get_unique_constraints(table.name)} == {
            tuple(c.name for c in u.columns) for u in table.constraints
            if isinstance(u, UniqueConstraint)}
        assert {tuple(f["constrained_columns"]) for f in live.get_foreign_keys(table.name)} == {
            (f.parent.name,) for f in table.foreign_keys}
    engine.dispose()

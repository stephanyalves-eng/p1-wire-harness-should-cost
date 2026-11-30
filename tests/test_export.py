from datetime import date

import pandas as pd
import pytest

from src import export
from src.db import connect, create_schema
from src.generate.config import DEFAULT
from src.generate.purchasing import generate, load, synthetic_copper


@pytest.fixture(scope="module")
def tables():
    con = connect(":memory:")
    create_schema(con)
    base = generate(DEFAULT)
    load(con, base)
    early = pd.date_range("2023-01-01", "2024-07-01", freq="MS")
    con.executemany("INSERT INTO copper_monthly VALUES (?, ?)", [(m.date(), 8500.0) for m in early])
    con.executemany(
        "INSERT INTO copper_monthly VALUES (?, ?)",
        [(m.date(), float(v)) for m, v in synthetic_copper(DEFAULT).items()],
    )
    con.executemany(
        "INSERT INTO market_monthly VALUES (?, '85443000', ?, 1000.0, 40.0, 40.0)",
        [(date(2024, m, 1), c) for m in range(1, 13) for c in ("Paraguay", "China")],
    )
    return export.build(con), base


def test_every_table_is_built(tables):
    built, _ = tables
    assert set(built) == set(export.TABLES)
    assert all(len(frame) > 0 for frame in built.values())


def test_fact_spend_matches_the_generator_total(tables):
    built, base = tables
    assert built["fact_po_lines"]["spend_usd"].sum() == pytest.approx(base.truth["total_spend_usd"])


def test_keys_join_cleanly(tables):
    built, _ = tables
    fact = built["fact_po_lines"]
    assert set(fact["material_id"]) <= set(built["dim_material"]["material_id"])
    assert set(fact["supplier_id"]) <= set(built["dim_supplier"]["supplier_id"])
    assert built["dim_material"]["material_id"].is_unique
    assert built["dim_supplier"]["supplier_id"].is_unique


def test_clause_tables_cover_every_design(tables):
    built, _ = tables
    assert built["clause_prices"]["design"].nunique() == 4
    assert len(built["clause_metrics"]) == 4


def test_write_creates_one_csv_per_table(tables, tmp_path):
    built, _ = tables
    paths = export.write(built, tmp_path)
    assert {p.name for p in paths} == {f"{t}.csv" for t in export.TABLES}
    assert len(pd.read_csv(tmp_path / "dim_supplier.csv")) == len(built["dim_supplier"])

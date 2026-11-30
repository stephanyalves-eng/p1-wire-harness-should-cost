"""Tables for the Power BI dashboard, written as CSV to dashboard/data/.

Four pages read them: Spend (fact_po_lines with the dimensions), Market (market_monthly,
market_hhi, copper_monthly), Should-cost (gaps on fact_po_lines and dim_supplier) and Clause
(clause_prices, clause_metrics). Everything comes from the same functions the notebooks use.

Run:  python -m src.export  [--db PATH] [--out dashboard/data]
"""

import argparse
from pathlib import Path

import duckdb
import pandas as pd

from src import clause, gap, strategy, tco
from src.db import DEFAULT_DB, ROOT, connect, create_schema
from src.should_cost import BY_FAMILY

OUT_DIR = ROOT / "dashboard" / "data"
DASHBOARD_START = pd.Timestamp("2015-01-01")
TABLES = (
    "fact_po_lines",
    "dim_material",
    "dim_supplier",
    "market_monthly",
    "market_hhi",
    "copper_monthly",
    "clause_prices",
    "clause_metrics",
)


def build(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    lines = gap.priced_lines(con, "purchase_orders")
    lines["month"] = pd.to_datetime(lines["order_date"]).dt.to_period("M").dt.to_timestamp()
    lines["spend_usd"] = lines["qty"] * lines["unit_price_usd"]
    lines["should_spend_usd"] = lines["qty"] * lines["should_cost_usd"]
    fact = lines[
        [
            "po_id",
            "po_line",
            "order_date",
            "month",
            "material_id",
            "supplier_id",
            "qty",
            "unit_price_usd",
            "spend_usd",
            "should_cost_usd",
            "should_spend_usd",
            "gap",
        ]
    ]

    risk = strategy.material_risk(con)
    materials = (
        con.execute("SELECT * FROM materials")
        .df()
        .merge(
            risk[["material_id", "abc_class", "supply_risk", "quadrant", "suppliers"]],
            on="material_id",
        )
    )
    materials["quadrant"] = materials["quadrant"].map(strategy.LABELS)

    since = con.execute(
        "SELECT max(order_date) - INTERVAL 12 MONTH FROM purchase_orders"
    ).fetchone()[0]
    suppliers = (
        con.execute("SELECT * FROM suppliers")
        .df()
        .merge(
            gap.supplier_gaps(con)[["supplier_id", "gap", "z", "flagged"]],
            on="supplier_id",
            how="left",
        )
        .merge(
            strategy.supplier_risk(con)[["supplier_id", "risk_score", "tier"]],
            on="supplier_id",
            how="left",
        )
        .merge(
            tco.supplier_tco(tco.pair_tco(con, since))[["supplier_id", "tco_uplift"]],
            on="supplier_id",
            how="left",
        )
    )

    copper = con.execute("SELECT * FROM copper_monthly ORDER BY month").df()
    series = copper.set_index(pd.to_datetime(copper["month"]))["copper_usd_t"]
    first = series.index.min()
    start = max(2016, first.year + 1 if first.month <= 10 else first.year + 2)
    result = clause.backtest(series, BY_FAMILY["harness_body"], "BR", start=f"{start}-01-01")
    prices = (
        result.prices.rename_axis("month")
        .reset_index()
        .melt(id_vars="month", var_name="design", value_name="price_usd")
        .merge(
            result.margins.rename_axis("month")
            .reset_index()
            .melt(id_vars="month", var_name="design", value_name="supplier_margin"),
            on=["month", "design"],
        )
    )
    prices["design"] = prices["design"].map(clause.LABELS)
    metrics = result.metrics.assign(design=result.metrics["design"].map(clause.LABELS))

    return {
        "fact_po_lines": fact,
        "dim_material": materials,
        "dim_supplier": suppliers,
        "market_monthly": con.execute("SELECT * FROM market_monthly").df(),
        "market_hhi": con.execute("SELECT * FROM v_market_hhi").df(),
        # the dashboard's month table starts in 2015 (the clause backtest needs a lead-in for 2016)
        "copper_monthly": copper[pd.to_datetime(copper["month"]) >= DASHBOARD_START],
        "clause_prices": prices,
        "clause_metrics": metrics,
    }


def write(tables: dict[str, pd.DataFrame], out_dir: Path = OUT_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, frame in tables.items():
        path = out_dir / f"{name}.csv"
        # 10 significant digits: enough for Power BI totals to match Python to the cent
        frame.to_csv(path, index=False, float_format="%.10g", date_format="%Y-%m-%d")
        paths.append(path)
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args()
    con = connect(args.db)
    create_schema(con)
    for path in write(build(con), args.out):
        rows = sum(1 for _ in path.open(encoding="utf-8")) - 1
        print(f"{path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}: {rows} rows")


if __name__ == "__main__":
    main()

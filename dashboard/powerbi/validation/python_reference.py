"""Python reference values for the DAX parity check (see VALIDATION_LOG.md).

    python dashboard/powerbi/validation/python_reference.py

Computed from the database with the same functions the notebooks use, not from the CSVs, so a
match also checks the export.
"""

from datetime import date

import pandas as pd

from src import gap
from src.db import connect, create_schema
from src.export import build


def main() -> None:
    con = connect()
    create_schema(con)
    t = build(con)
    fact, mat, sup = t["fact_po_lines"], t["dim_material"], t["dim_supplier"]
    lines = fact.merge(mat[["material_id", "abc_class", "single_source"]], on="material_id")
    spend, should = lines["spend_usd"].sum(), lines["should_spend_usd"].sum()
    pairs = gap.savings_potential(con, date(2025, 11, 1))
    flagged = set(sup.loc[sup["flagged"] == True, "supplier_id"])  # noqa: E712
    mkt = t["market_monthly"]
    hhi = t["market_hhi"]
    copper = t["copper_monthly"].set_index("month")["copper_usd_t"]
    copper.index = pd.to_datetime(copper.index)
    ref = {
        "Spend": spend,
        "Should Spend": should,
        "Gap %": spend / should - 1,
        "Savings Potential": pairs["savings_usd"].sum(),
        "Savings on Flagged %": pairs.loc[pairs["supplier_id"].isin(flagged), "savings_usd"].sum()
        / pairs["savings_usd"].sum(),
        "Flagged Suppliers": len(flagged),
        "Class A Spend %": lines.loc[lines["abc_class"] == "A", "spend_usd"].sum() / spend,
        "Single-Source Spend %": lines.loc[lines["single_source"], "spend_usd"].sum() / spend,
        "Implied USD per kg": mkt["usd_fob"].sum() / mkt["kg_net"].sum(),
        "Latest HHI": hhi.loc[hhi["year"] == hhi["year"].max(), "hhi"].mean(),
        "Copper Latest": copper.iloc[-1],
        "Copper 12M Change %": copper.iloc[-1] / copper[copper.index[-1] - pd.DateOffset(months=12)]
        - 1,
    }
    for k, v in ref.items():
        print(f"{k:24s} {v:.10g}")
    print("\nSupplier gaps (top 5):")
    print(sup.sort_values("gap", ascending=False)[["supplier_id", "gap"]].head().to_string())
    print("\nClause metrics:")
    print(t["clause_metrics"][["design", "budget_deviation", "margin_sd"]].to_string())


if __name__ == "__main__":
    main()

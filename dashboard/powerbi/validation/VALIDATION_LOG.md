# Validation log

## 2026-11-30: model refresh and DAX parity (Power BI Desktop, via the Power BI modeling MCP)

Steps:

1. `python -m src.export` wrote the CSVs to `dashboard/data`.
2. `python dashboard/powerbi/build_tmdl.py --data-root <repo>\dashboard\data --out <local folder>` built the project. The local copy has a real DataRoot and is not committed.
3. The `.pbip` was opened in Power BI Desktop. The modeling MCP connected to the local instance and ran a full refresh (XMLA), which finished without errors.

Row counts after refresh match the CSVs:

| Table | Rows |
|---|---|
| POLine | 5,614 |
| Material | 300 |
| Supplier | 60 |
| Market | 11,869 |
| MarketHHI | 24 |
| Copper | 142 |
| ClausePrice | 520 |
| ClauseDesign | 4 |
| Date | 144 |
| NCM | 3 |

DAX was checked against Python. The Python side is `python dashboard/powerbi/validation/python_reference.py`, which computes from the database with the functions in `src/`. Every value matches to the printed precision.

| Measure | DAX | Python |
|---|---|---|
| Spend | 84,509,041.92 | 84,509,041.92 |
| Should Spend | 81,025,137.89 | 81,025,137.89 |
| Gap % | 4.2998% | 4.2998% |
| Savings Potential | 566,736.47 | 566,736.47 |
| Savings on Flagged % | 87.97% | 87.97% |
| Flagged Suppliers | 4 | 4 |
| Class A Spend % | 80.144% | 80.144% |
| Single-Source Spend % | 19.309% | 19.309% |
| Implied USD per kg | 27.9071 | 27.9071 |
| Latest HHI (average of 3 NCMs) | 2,571.74 | 2,571.74 |
| Copper Latest | 14,508 | 14,508 |
| Copper 12M Change % | +35.08% | +35.08% |

Breakdowns were checked too:

- **Gap by supplier:** S023 +15.88%, S003 +14.77%, S027 +12.04%, S006 +11.26% and S058 +9.88% equal `gap.supplier_gaps`.
- **Clause metrics:** budget deviation and margin SD for the four designs equal `clause.backtest`.
- **Latest HHI and top origin by NCM:** they equal `v_market_hhi` for 2026: harnesses 2,802 (Paraguay, 47.1%), other connectors 1,308 (China, 25.5%), shielded connectors 3,605 (China, 57.7%).

Notes:

- **2026 HHI is a partial year:** the "latest year" in the HHI measures is 2026, which only covers January to October.
- **Savings potential uses a fixed window:** it covers the last 12 calendar months of orders, Nov 2025 to Oct 2026, and ignores the Year slicer.

## Pending: visual check

The pages have not been inspected on screen yet. Use `reference/DESIGN_QA_CHECKLIST.md`.

What to check:

- the header band and navigation on every page;
- no clipped titles or overlapping visuals;
- line charts with a series show one line per NCM or clause design;
- the Home KPI cards show values.

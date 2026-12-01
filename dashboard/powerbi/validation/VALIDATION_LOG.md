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

## 2026-11-30: visual check and layout fixes (Power BI Desktop 2.160.1151.0)

All six pages were inspected on screen. The checklist results are in [../DESIGN_QA_CHECKLIST.md](../DESIGN_QA_CHECKLIST.md), and the screenshots are in [../screenshots](../screenshots).

What was fixed, each one seen in Desktop first:

- **Status line:** it was truncated in its 400 px card. It now reads "Last order Oct 2026".
- **Month axes:** the month line charts used the Year-Month text column, which gave a scroll bar and cut labels. They now use the Month date column, so the axis is continuous.
- **Axis and legend titles:** removed, since each chart title already names the measure.
- **NCM names:** shortened to Harnesses, Other connectors and Shielded connectors, so the legends fit.
- **Bar charts:**
  - Desktop keeps bars at least 20 px tall (`preferredCategoryWidth`), which left 8 bars behind a scroll bar. The value axis is gone, data labels carry the values, and the padding is tighter.
  - Charts with 8 bars moved to the 216 px row.
  - The two plant-country charts show the top 8 (Spend page) and the top 7 (Should-cost page).
- **Market page:** the concentration table is wider.
- **Spend page:** the materials table dropped a column so the spend values fit.
- **Copper Clause page:** the clause price chart no longer starts at zero.
- **Methodology page:** the text boxes are taller.
- **Footer:** it was clipped at 10 pt in a 24 px strip; it is now 9 pt in 28 px.
- **Flagged Suppliers measure:**
  - It ignored the Family slicer, because it counted the Supplier dimension. It now counts flagged suppliers with orders in the selection.
  - Checked: 4 overall, and 3 for Harness body (S006, S023, S027), equal to Python.

Slicer check: with Family set to Harness body, the page shows spend USD 17.8 M, gap +3.5% and savings potential USD 99,250. Python gives 17,795,003, 3.47% and 99,250.11.

## 2026-11-30: published to the Power BI Service

The report and its semantic model were published from Power BI Desktop to the owner's **My workspace** as `P1ShouldCost`. Desktop confirmed "Success". The owner then made it public with Publish to web. The link is in the README; anyone can open it without signing in.

The published model holds the data from this refresh. Scheduled refresh is not set up, because the CSVs live on a local disk and that would need a gateway.

## 2026-12-01: Home page redesign with the harness photo

The Home page now opens with the author's photo of a copper coil, terminals, connectors and a wrapped harness. It sits as a band under the header, and the question and one-line summary are written over it. Below the photo come four KPI cards, five light page cards and the data sources. The capability icons and the "Navigate the analysis" heading were removed because they repeated the page cards.

- **Image preparation:** `build_hero.py` crops the source to the band's proportion, saves it at twice the size and darkens its top-left corner toward Deep Forest, where the photo has a light spot. That keeps the Ivory title readable.
- **Checked in Power BI Desktop:**
  - the title, the summary and the photo's objects do not overlap;
  - the KPIs show the validated values ($85M, +4.3%, $567K, 4);
  - nothing is clipped.
  - Two earlier versions were corrected on screen:
    - the summary ran into the connectors, so it is now one line;
    - the title box was too short for 30 pt, so the label above it was dropped.
- **Republished** to the Service, replacing the same report and model. The Publish to web link is unchanged, and it shows the new Home.

# Power BI dashboard (PBIP)

A Power BI project with six pages: Home, Spend, Market & Copper, Should-cost & Suppliers, Copper Clause and Methodology. It follows the SDL standard layout (`LAYOUT_STANDARD.md`) and the Stephany Alves Design System (`tokens.json`). Everything in `pbip/` is generated, and nothing is edited by hand.

![Home](screenshots/01_home.jpg)
![Spend Overview](screenshots/02_spend.jpg)
![Market & Copper](screenshots/03_market.jpg)
![Should-cost & Suppliers](screenshots/04_should_cost.jpg)
![Copper Clause Backtest](screenshots/05_clause.jpg)

## Open it

1. Export the data with `python -m src.export`. This writes `dashboard/data/*.csv`.
2. Build a local copy that points to your data folder:

   ```
   python dashboard/powerbi/build_tmdl.py --data-root C:\path\to\p1-wire-harness-should-cost\dashboard\data --out C:\temp\p1-pbip
   ```

3. Open `C:\temp\p1-pbip\P1ShouldCost.pbip` in Power BI Desktop and click Refresh.

You can also open the committed `pbip/P1ShouldCost.pbip`. Then set the `DataRoot` parameter (Transform data > Edit parameters) to your `dashboard/data` folder and refresh.

A copy is published to the author's Power BI Service workspace (private, no scheduled refresh).

## Change it

| To change | Edit, then run |
|---|---|
| Tables, columns, relationships | `model/model_spec.yaml`, then `build_powerquery.py` and `build_tmdl.py` |
| Measures | `dax/measures.dax`, then `build_tmdl.py` |
| Pages and visuals | `report/pages.yaml` (Home is in `build_chrome.py`), then `build_tmdl.py` |
| Theme | `build_theme.py`, then `build_tmdl.py` |

`tests/test_powerbi.py` checks four things:

- the spec against the CSVs;
- that the DAX and page fields exist;
- the layout bounds and overlaps;
- that the committed `pbip/` matches a fresh build.

The DAX was checked against Python in Power BI Desktop, and the pages were inspected on screen. The results are in `validation/VALIDATION_LOG.md` and `DESIGN_QA_CHECKLIST.md`.

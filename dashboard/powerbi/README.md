# Power BI dashboard

**[Open the dashboard in Power BI](https://app.powerbi.com/view?r=eyJrIjoiZmIwMGRjNWYtMWNiNC00ZjAwLTg4MmYtMzYyNTJhZDg3ODczIiwidCI6ImQ2OTBkMjc5LTMyY2YtNDFhMi04NGI5LTVjYWNmNWQxZTNkOSJ9&pageName=home)**

The dashboard has six pages: Home, Spend, Market & Copper, Should-cost & Suppliers, Copper Clause and Methodology. It follows the SDL standard layout (`LAYOUT_STANDARD.md`) and the Stephany Alves Design System (`tokens.json`). The published report holds the data as of the last refresh. It runs on synthetic purchase orders and public market data.

![Home](screenshots/01_home.jpg)
![Spend Overview](screenshots/02_spend.jpg)
![Market & Copper](screenshots/03_market.jpg)
![Should-cost & Suppliers](screenshots/04_should_cost.jpg)
![Copper Clause Backtest](screenshots/05_clause.jpg)

The Home page photo was supplied by the author. `build_hero.py` prepares it from `assets/source/harness-hero.webp`.

## How it is built

The Power BI file is not distributed: the link above is the way to see it. This folder holds the sources it is generated from, and nothing in the report is edited by hand.

| Part | Source | Generator |
|---|---|---|
| Tables, columns, relationships | `model/model_spec.yaml` | `build_powerquery.py`, `build_tmdl.py` |
| Measures | `dax/measures.dax` | `build_tmdl.py` |
| Pages and visuals | `report/pages.yaml` (Home in `build_chrome.py`) | `build_pages.py`, called by `build_tmdl.py` |
| Theme | `tokens.json` | `build_theme.py` |

`tests/test_powerbi.py` checks four things:

- the spec against the CSVs;
- that the DAX and page fields exist;
- the layout bounds and overlaps;
- that the build is complete and repeatable.

The DAX was checked against Python in Power BI Desktop, and the pages were inspected on screen. The results are in `validation/VALIDATION_LOG.md` and `DESIGN_QA_CHECKLIST.md`.

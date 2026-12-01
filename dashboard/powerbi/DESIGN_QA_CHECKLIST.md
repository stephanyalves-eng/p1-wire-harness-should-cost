# P1 Should-cost: design and QA checklist

This is the SDL standard checklist (`reference/DESIGN_QA_CHECKLIST.md`), run on the P1 report.

- **Checked:** 2026-11-30, in Power BI Desktop 2.160.1151.0, by Claude (on-screen inspection of all six pages and DAX queries through the modeling MCP). The project owner also checked the pages.
- **Ticked items** were checked on the real report. Unticked items were not checked, or are not met.
- **Screenshots** are in [screenshots/](screenshots).

## Data and measures
- [x] Every KPI equals the Python reference. Twelve measures plus the breakdowns by supplier, design and NCM were compared; see [validation/VALIDATION_LOG.md](validation/VALIDATION_LOG.md).
- [x] A full refresh from a clean `DataRoot` loads all 10 tables, with row counts equal to the CSVs.
- [x] Slicers filter as expected. Family = Harness body gives spend USD 17.8 M, gap +3.5%, savings USD 99,250 and 3 flagged suppliers. Each figure matches Python.
  - The Flagged Suppliers card first ignored the Family slicer, because it counted the supplier table. It now counts flagged suppliers with orders in the selection.
- [x] Savings potential keeps its 12-month window when a Year is selected. This is by design, and the Methodology page says so.
- [ ] Every slicer on every page was operated. Only the Family slicer on the Should-cost page was tested on screen.

## Brand and layout (Stephany Alves Design System)
- [x] The palette comes only from `tokens.json`, and no page uses Signal Green (theme generator and on screen).
- [x] Pages are Ivory, cards are paper with a hairline border, there are no shadows, and the header band is Deep Forest.
- [x] Line charts start at zero, except the clause margin and price lines. The margin goes negative, and the price variation is the point of that chart.
- [x] Bar charts carry direct data labels instead of a value axis, and every bar fits without a scroll bar.
- [x] There are no axis or legend titles, because the chart title names the measure.
- [x] Series colors follow the theme order (forest, sage, ochre, then error red for the fourth clause design).
- [x] Fonts are IBM Plex Sans in the visuals and Newsreader in the titles. There are no emoji.
- [x] Nothing is clipped or overlapping at 1280 x 720. The tests check bounds and overlaps; on screen, the status line, footer, bar labels and table columns all fit.
- [x] The KPI row is aligned on the four pages that have one.
- [ ] Contrast was not recomputed for P1. The theme is the SDL theme with the same tokens.

## Home page (redesign, 2026-12-01)
- [x] The harness photo sits as a band under the header. The title and summary over its darkened top-left corner do not touch the coil, connectors or harness (checked on screen).
- [x] The photo uses only the brand's Deep Forest for the darkening, and no new colour is added.
- [x] The KPI cards and page cards share the 20 px margins. Nothing is clipped, and the scroll indicator on the title is gone.

## Navigation
- [x] The Home page is first. Its card buttons open the intended pages (checked: the Should-cost card).
- [x] The Home button in the header returns to Home (checked from the Methodology page).
- [x] The navigation tabs mark the current page.
- [ ] Tab order and keyboard use were not checked.

## Content and honesty
- [x] The status line ("Synthetic POs") and the footer flag the synthetic data on every page.
- [x] The Methodology page states the data sources, the should-cost premises, the definitions and the limitations, including the likely S006 false positive.
- [x] No result is presented as the outcome of a real company.

## Accessibility and performance
- [ ] Alt text is in every generated visual (checked by tests) but was not read back in Desktop.
- [ ] Performance Analyzer was not run. Every page rendered in under about 5 seconds on screen.

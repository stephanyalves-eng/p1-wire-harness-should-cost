# SDL Risk: design and QA checklist

Run this on the built report in Power BI Desktop. Tick a box only after looking at the real report, and note the Desktop version used. **Only the items marked "verified" below were checked (2026-11-22, Desktop 2.159, demo data, pages inspected on screen). Unticked items were not checked.**

Desktop version: 2.159.1231.0  Date checked: 2026-11-22  Checked by: Claude (screen inspection and DAX queries), with the project owner's license acceptance

## Data and measures
- [x] Every KPI measure equals `reports/quality/kpi_monthly_demo.csv` at every month-end (verified: 10 KPIs x 24 months, largest difference 6e-7; see validation/VALIDATION_LOG.md)
- [x] Supplier-level exposure adds up to the portfolio value (verified: 65,398,757.0568 both ways)
- [x] Changing the Month slicer changes the as-of date; clearing it returns 2025-12-31 (verified: with no selection the page reads 2025-12-31; selecting a month sets the as-of date and the figures match Python; a month choice carries to other pages; the explicit "clear selection" button was not pressed)
- [x] Open critical findings does not change when a date range is selected around it (history is preserved) (verified: March and May together give the May value, 37, not March's 27)
- [x] Blank dates are handled: a finding with no closed date counts as open (verified through the parity query; the blank Date member no longer returns false values)
- [x] Band, criticality, country and category slicers filter as documented; the Band slicer only affects band-based visuals (verified for Band, Criticality and Country against Python; Category was exercised only through a bar cross-filter on category; the methodology page now states the Band behavior)
- [x] No ground-truth field is visible anywhere (verified: the model has no gt_ table; no tooltips exist; drill-through page shows only model fields)
- [x] Refresh from a clean `DataRoot` works (verified: full refresh loaded all 10 tables with row counts equal to the Python dataset)

## Brand and layout (from the Stephany Alves Design System)
- [x] Palette comes only from the imported tokens; Signal Green is at most about 5% of any page (verified: theme test, and no page uses Signal Green)
- [x] Page background Ivory; cards white with a 1 px hairline border and 4 px radius; no shadows, no colored left borders (verified on screen)
- [ ] Charts have row gridlines only, labelled axes, a zero baseline and direct labels where possible; one highlighted series with others greyed (not met in full: gridlines, axis labels and zero baseline verified; there are no direct data labels and no highlight-versus-grey series)
- [x] Favorable/unfavorable use the data-viz meaning colors and always carry a sign or word, never color alone (verified: the pages use no meaning colors; the 12-month change carries a +/- sign in the card title)
- [x] Categorical series use the first colors in order and never skip (verified on the band-mix chart)
- [x] Fonts: IBM Plex Sans (or the Segoe UI variant when shared); no emoji, no exclamation marks (verified: IBM Plex Sans rendered; the Segoe variant was not imported)
- [ ] Visuals sit on the 12 px gap grid with 20 px margins; no overlaps; nothing clipped at 1280 x 720 (mostly met: no overlaps or clipping seen, but slicer dropdowns sit tight against the bottom edge of their cards)
- [x] KPI row aligned on all dashboard pages; headline numbers legible without zoom (verified on screen)
- [x] Text contrast at least 4.5:1; Signal 700 text only on white or paper cards (verified by computation in the theme test; Signal 700 text is not used on the pages)

## Redesign (2026-11-22, see validation log run 7)
- [x] Official monogram on every page, unmodified except the forest fill swapped for ivory on the dark header (test compares the files)
- [x] Home page is the first page; five cards open the intended pages (Supplier Detail's card opens the Risk Matrix by design)
- [x] Each analytical page has a working Home button (verified from five of six pages) and the page title appears once (test and on screen)
- [x] Tables alternate Ivory 2 and light sage rows (verified on screen on every table)
- [x] Model, measures and original visuals unchanged (test against a pre-redesign baseline)
- [x] Cover image `Checklist de Compliance com Escudo Verde.png` on the Home page (verified in Desktop using a copy blended into the page Ivory by `build_cover.py`; no visible edge)
- [ ] KPI-card and navigation-tab icons (not built)
- [x] Header band as the title text box, Home cards as one text box + icon + transparent button, and the one-box label looked at in Desktop (run 9)
- [x] Slicers and Performance Analyzer re-checked on the new layout (validation log run 8: slicer results equal Python; two first page loads are over 1 s)
- [x] Tab order and keyboard also checked in the Power BI service in Chrome (run 11: tab order as in Desktop, slicer, link and drill-through operable by keyboard; no screen reader)
- [x] Tab order and keyboard re-checked on the new layout (tab order read in Desktop on three pages; a slicer operated by keyboard alone; edit-mode Tab traversal from buttons was inconsistent; service not tested; see validation log run 10)

## Content and honesty
- [x] "Synthetic data" visible on every page (status card and footer) (verified on all six pages)
- [x] Risk bands described as model outputs, never as regulatory findings or accusations (verified: footer and methodology page)
- [x] Methodology page present and accurate (score model v1.1, bands 20/40/60) (verified on screen)
- [x] Known limitations visible (partial 2024 history, closure time counts only closed actions, rising open critical findings) (verified on the methodology page)
- [x] No result is presented as an outcome at a real company (verified: all pages state synthetic data)

## Accessibility and usability
- [ ] Alt text on every non-text visual (taken from `report/pages.yaml`) (present in the generated files and checked by tests; not read back in Desktop)
- [x] Tab order follows reading order; slicers reachable by keyboard (verified for tab order in Desktop's Selection pane on the Executive page after fixing a reversed order, and slicers were selected by Tab; operating a dropdown by keyboard alone was not verified; see validation log run 5)
- [x] Drill-through from the supplier tables and scatter reaches Supplier Detail with the right supplier (verified from the Segmentation and Due Diligence tables; the scatter was not tested)
- [x] Tooltips add context rather than repeat the value (verified by hovering 6 of 9 tooltip charts; one repeating tooltip was removed; see validation log run 4)
- [ ] Each page answers the question stated in `report/pages.yaml`

## Performance
- [x] Each page renders in a reasonable time on demo data (note the figure) (verified for 4 of 6 pages: every visual under 1 s, slowest 807 ms; Supplier Detail and Methodology not timed; see validation log run 6)
- [ ] Performance Analyzer shows no measure with unexplained slow queries

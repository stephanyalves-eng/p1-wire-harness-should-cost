# Wire Harness Should-Cost portfolio video: narration script

Video: `wire-harness-should-cost-portfolio.mp4` (1920x1080, 30 fps, H.264 High + AAC, 74.7 s,
`+faststart`). Narration: ElevenLabs voice "Stephany's clone" (`eleven_multilingual_v2`, speed
1.12), one continuous take per scene; subtitles placed with the take's character timestamps.
Subtitles: `wire-harness-should-cost-portfolio.en.srt` and `.en.vtt` (also burned in).
Thumbnail: `wire-harness-should-cost-portfolio-thumbnail.png`. Source of truth for the spoken
text: `source/narration.json` (one scene = one take, one cue = one subtitle). Render
instructions: `source/README.md`.

Angle: cost intelligence for procurement. Should-cost breakdown, copper price risk, supplier
comparison and negotiation support.

**Data.** The purchase orders, suppliers and materials are synthetic (generator seed 42, with
three suppliers given a hidden markup as a known answer). Copper prices (World Bank Pink Sheet)
and import prices (Comex Stat, MDIC) are real public data. Every screen carries a "Synthetic
purchase data" chip, and the narration and end card say which data is synthetic and which is
public. Savings are shown as potential, not as realized results.

## Script

| # | Scene | Narration | On screen |
|---|---|---|---|
| 01 | Problem | Wire harness prices move with copper, currency and supplier concentration. | Hero photo from the dashboard Home page |
| 02 | Problem | Without a cost reference, an inflated quote goes unnoticed. | "What should a wire harness cost?" |
| 03 | Data | This project builds one for a fictional automaker. | Market & Copper page of the Power BI report |
| 04 | Data | Its purchase orders are synthetic, with three overpriced suppliers planted. | 60 suppliers, 300 materials, 5,614 order lines, $43.7M spend in the last 12 months |
| 05 | Data | Copper and import prices are public data. | Sources tagged Synthetic / Public; import price and copper charts highlighted |
| 06 | Method | A bottom-up cost tree, calibrated on import prices, is compared with every order. | Cards: cost tree (tornado figure), calibration (should-cost vs import price figure) |
| 07 | Method | Four copper clauses are backtested from 2016 to 2026. | Card: clause backtest figure |
| 08 | Report | The Power BI report breaks the gap down by supplier. | Should-cost & Suppliers page; gap KPI, then the four flagged rows highlighted |
| 09 | Findings | Paid prices run four point three percent above should-cost. | +4.3%; supplier gap chart drawn from `dim_supplier.csv` |
| 10 | Findings | Four suppliers stand out, including all three planted ones. | 4 of 60 flagged (11% to 16% above); planted markups in bronze, S006 marked false positive |
| 11 | Findings | Closing the largest gaps would be worth about five hundred seventy thousand dollars a year. | $0.57M a year, labelled potential; 88% with the flagged suppliers |
| 12 | Copper | A ten percent copper rise adds about one point three million dollars a year. | $1.33M, 3.1% of 12-month spend, 84% in harnesses; copper price chart 2016 to 2026 |
| 13 | Copper | A quarterly clause splits that risk, with no negative supplier margin since 2016. | Clause table; quarterly row highlighted: 1.7% budget drift, worst margin +2.1% vs −0.5% fixed annual |
| 14 | Negotiation | The playbook then sets a target for each flagged supplier. | S003 zone of possible agreement (floor −19.3%, walk-away −7.6%, target −12.8%); plan per flagged supplier |
| 15 | Close | Wire Harness Should-Cost. Signal and Structure. | End card with the SA monogram |
| 16 | Close | Purchasing data is synthetic. Market data is public. | Repository link and the data statement |

160 words.

## Evidence for each figure

`check_narration` in `source/build_video.py` recomputes these values from the committed files and
stops the build if a spoken or on-screen figure no longer matches.

| Figure | Value in the data | Source |
|---|---|---|
| Three overpriced suppliers planted | S003, S023, S027 | `data/processed/generator_truth.json` |
| 60 suppliers, 300 materials, 5,614 order lines | 60, 300 and 5,614 rows; orders Nov 2024 to Oct 2026 | `dashboard/data/dim_supplier.csv`, `dim_material.csv`, `fact_po_lines.csv` |
| $43.7M spend, last 12 months | USD 43,664,170 (orders from 2025-11-01) | `fact_po_lines.csv` |
| Paid 4.3% above should-cost | spend / should-cost spend − 1 = 4.30%, all orders | `fact_po_lines.csv` |
| Four suppliers stand out, 11% to 16% above | flagged: S023 +15.9%, S003 +14.8%, S027 +12.0%, S006 +11.3% | `dim_supplier.csv` (`flagged`, `gap`) |
| All three planted ones found, one false positive | planted set is contained in the flagged set; S006 is not planted | `generator_truth.json`, `dim_supplier.csv`; README "Supplier gaps" |
| About $570K a year | USD 566,736: last 12 months, material-supplier pairs above 10%; 88% with flagged suppliers | `fact_po_lines.csv` (same rule as `src/gap.py` `savings_potential`) |
| 10% copper rise adds about $1.3M a year | USD 1,332,006, 3.1% of 12-month spend, 84% in harnesses | recomputed with the cost tree in `src/should_cost.py` on `fact_po_lines.csv` (same as `src/gap.py` `copper_exposure`); the cost tree reproduces every stored should-cost before the shock is applied |
| Four copper clauses, 2016 to 2026 | 4 designs; monthly prices Jan 2016 to Oct 2026 | `dashboard/data/clause_metrics.csv`, `clause_prices.csv` |
| Quarterly clause: 1.7% budget drift, no negative supplier margin | budget deviation 1.72%; worst monthly margin +2.08% (fixed annual −0.53%) | `clause_metrics.csv` |
| A target for each flagged supplier | one playbook section per flagged supplier; S003 zone −19.3% to −7.6%, target −12.8%; S027 zone −17.0% to −16.0%; S023 and S006 no zone | `reports/negotiation_playbook.md` |
| Copper price chart | LME copper, USD/t, monthly, latest 14,508 (Oct 2026) | `dashboard/data/copper_monthly.csv` (World Bank Pink Sheet) |

Notes:

- The playbook lists a should-cost target of −10.4% for S027, above its walk-away (−16.0%). The
  video follows the README and shows the walk-away as S027's target.
- The dashboard captures show numbers in the report's locale (comma decimals, for example
  "+4,3%"); the charts drawn for the video use a decimal point.

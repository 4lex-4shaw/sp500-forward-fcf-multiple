# Results (latest close 2026-12-10)

The chart is daily: each member's market cap is its own close times the latest share count filed by that day, and its forward window is the four fiscal quarters after its latest 10-Q or 10-K filed by that day. The quarterly table below uses calendar quarters (t+1 to t+4) at quarter-end closes. Daily rows: outputs/sp500_pfcf_daily.csv.

## All members

- Median P / next-4Q FCF, 2010 Q1 to 2026 Q3: 19.2x.
- Low: 12.0x at 2010Q2. High: 29.6x at 2024Q2.
- 2026Q3 quarter-end: 26.3x, with 100.0% of the forward FCF from model projections.
- Covered share of members with a market cap: 81.1% to 95.5%, median 85.8%.
- Estimated covered share of whole-index value: 79.3% to 95.5%, median 85.5%.

- Daily series (4,201 trading days, 2010-03-31 to 2026-12-10): latest 24.3x with 100.0% of forward FCF from model projections; median 19.8x; low 11.8x on 2011-10-03; high 31.9x on 2024-10-14. Share of covered daily market cap from the index-scaled fallback: 0.31% over all days (0.58% before 2022, 0.07% from 2022), at most 4.4% on one day (2011-08-04).

| Window at latest close | eFCF ($bn) | Covered market cap ($tn) | P/eFCF | Covered share of capped members | Members covered |
|---|---|---|---|---|---|
| CY2027 (2027Q1-2027Q4) | 2,791 | 60.5 | 21.7x | 94.8% | 472 |
| Last four modeled quarters (2027Q4-2028Q3) | 3,006 | 57.6 | 19.2x | 90.2% | 439 |

Trailing-4Q P/FCF at the latest close (2025 Q4 to 2026 Q3 FCF): 29.0x.

## Ex-financials

- Median P / next-4Q FCF, 2010 Q1 to 2026 Q3: 20.3x.
- Low: 12.1x at 2010Q2. High: 30.8x at 2021Q4.
- 2026Q3 quarter-end: 25.9x, with 100.0% of the forward FCF from model projections.
- Covered share of members with a market cap: 87.5% to 98.8%, median 90.9%.
- Estimated covered share of whole-index value: 86.7% to 98.8%, median 90.3%.

- Daily series (4,201 trading days, 2010-03-31 to 2026-12-10): latest 23.5x with 100.0% of forward FCF from model projections; median 20.8x; low 12.4x on 2010-07-02; high 31.6x on 2024-10-14. Share of covered daily market cap from the index-scaled fallback: 0.08% over all days (0.11% before 2022, 0.06% from 2022), at most 2.5% on one day (2011-03-22).

| Window at latest close | eFCF ($bn) | Covered market cap ($tn) | P/eFCF | Covered share of capped members | Members covered |
|---|---|---|---|---|---|
| CY2027 (2027Q1-2027Q4) | 2,465 | 54.9 | 22.3x | 98.8% | 415 |
| Last four modeled quarters (2027Q4-2028Q3) | 2,645 | 52.0 | 19.7x | 93.6% | 382 |

Trailing-4Q P/FCF at the latest close (2025 Q4 to 2026 Q3 FCF): 30.6x.

## Validation

- Market cap against each filer's own dei:EntityPublicFloat at the nearest quarter-end: 8,965 checks, median ratio 1.012, 96.8% between 0.8 and 2.0 (float excludes affiliates' shares, so the ratio sits at or above 1). Rows: data/derived/validation_public_float.csv.
- Latest-close weights against the weights slickcharts.com published on 2026-12-09: 100 of the top 100 members have a cap here; the median ratio of this repo's weight to the published weight is 1.005, and 100.0% of them sit within 10% of that median. Members with no cap here hold 0.15% of published weight; the largest are HONA (0.08%), VYLR (0.07%).

## Quarterly series

| Quarter | All P/next-4Q | Ex-fin P/next-4Q | All trailing | Projected share of forward FCF | Covered share (all) |
|---|---|---|---|---|---|
| 2010Q1 | 13.6x | 14.1x | 13.8x | 0.0% | 81.1% |
| 2010Q2 | 12.0x | 12.1x | 11.7x | 0.0% | 83.6% |
| 2010Q3 | 12.2x | 13.1x | 13.7x | 0.0% | 84.2% |
| 2010Q4 | 13.2x | 14.5x | 14.1x | 0.0% | 84.3% |
| 2011Q1 | 13.8x | 15.4x | 15.9x | 0.0% | 83.2% |
| 2011Q2 | 14.3x | 15.6x | 15.5x | 0.0% | 84.3% |
| 2011Q3 | 12.9x | 14.0x | 12.0x | 0.0% | 84.6% |
| 2011Q4 | 14.3x | 15.0x | 13.0x | 0.0% | 84.9% |
| 2012Q1 | 16.0x | 17.2x | 14.5x | 0.0% | 84.4% |
| 2012Q2 | 14.7x | 16.4x | 14.5x | 0.0% | 84.9% |
| 2012Q3 | 14.8x | 16.8x | 16.1x | 0.0% | 85.9% |
| 2012Q4 | 14.3x | 15.9x | 15.9x | 0.0% | 85.6% |
| 2013Q1 | 15.6x | 16.8x | 17.1x | 0.0% | 85.4% |
| 2013Q2 | 16.5x | 17.0x | 16.7x | 0.0% | 85.0% |
| 2013Q3 | 17.5x | 17.5x | 16.8x | 0.0% | 85.4% |
| 2013Q4 | 18.5x | 19.6x | 18.2x | 0.0% | 86.6% |
| 2014Q1 | 19.0x | 20.1x | 18.3x | 0.0% | 85.8% |
| 2014Q2 | 19.1x | 20.4x | 19.8x | 0.0% | 85.7% |
| 2014Q3 | 18.5x | 20.3x | 20.2x | 0.0% | 85.9% |
| 2014Q4 | 19.2x | 20.5x | 20.1x | 0.0% | 86.0% |
| 2015Q1 | 19.2x | 20.5x | 20.8x | 0.0% | 86.4% |
| 2015Q2 | 18.7x | 20.5x | 19.9x | 0.0% | 85.9% |
| 2015Q3 | 17.5x | 18.5x | 17.8x | 0.0% | 85.7% |
| 2015Q4 | 18.0x | 19.5x | 18.7x | 0.0% | 85.9% |
| 2016Q1 | 17.3x | 19.0x | 18.9x | 0.0% | 86.5% |
| 2016Q2 | 18.2x | 18.7x | 18.9x | 0.0% | 85.0% |
| 2016Q3 | 17.8x | 18.8x | 19.5x | 0.0% | 84.3% |
| 2016Q4 | 18.4x | 18.4x | 19.2x | 0.0% | 83.4% |
| 2017Q1 | 19.2x | 19.4x | 19.6x | 0.0% | 83.9% |
| 2017Q2 | 18.4x | 19.5x | 20.7x | 0.0% | 85.5% |
| 2017Q3 | 18.4x | 19.3x | 20.5x | 0.0% | 86.2% |
| 2017Q4 | 18.7x | 20.3x | 21.8x | 0.0% | 85.6% |
| 2018Q1 | 20.0x | 20.0x | 21.2x | 0.0% | 85.8% |
| 2018Q2 | 20.4x | 20.2x | 20.7x | 0.0% | 86.0% |
| 2018Q3 | 22.0x | 21.7x | 21.6x | 0.0% | 85.9% |
| 2018Q4 | 17.6x | 18.1x | 17.5x | 0.0% | 85.3% |
| 2019Q1 | 20.1x | 21.1x | 21.5x | 0.0% | 85.0% |
| 2019Q2 | 20.1x | 20.7x | 22.2x | 0.0% | 85.1% |
| 2019Q3 | 19.9x | 20.5x | 22.3x | 0.0% | 85.5% |
| 2019Q4 | 22.0x | 21.8x | 22.7x | 0.0% | 86.0% |
| 2020Q1 | 15.6x | 16.3x | 18.6x | 0.0% | 87.0% |
| 2020Q2 | 18.0x | 19.2x | 21.8x | 0.0% | 87.8% |
| 2020Q3 | 19.3x | 20.2x | 23.4x | 0.0% | 88.5% |
| 2020Q4 | 21.4x | 22.6x | 27.0x | 0.0% | 89.4% |
| 2021Q1 | 23.4x | 24.1x | 24.8x | 0.0% | 86.1% |
| 2021Q2 | 25.5x | 26.8x | 25.4x | 0.0% | 85.9% |
| 2021Q3 | 24.9x | 26.7x | 24.6x | 0.0% | 85.6% |
| 2021Q4 | 28.3x | 30.8x | 26.8x | 0.0% | 85.5% |
| 2022Q1 | 25.9x | 28.2x | 26.0x | 0.0% | 85.1% |
| 2022Q2 | 21.9x | 22.4x | 21.8x | 0.0% | 84.7% |
| 2022Q3 | 20.6x | 20.6x | 20.3x | 0.0% | 85.8% |
| 2022Q4 | 21.6x | 21.2x | 22.2x | 0.0% | 85.6% |
| 2023Q1 | 23.7x | 23.1x | 23.3x | 0.0% | 87.8% |
| 2023Q2 | 25.7x | 25.7x | 25.6x | 0.0% | 88.3% |
| 2023Q3 | 23.8x | 23.9x | 24.7x | 0.0% | 95.3% |
| 2023Q4 | 25.1x | 25.9x | 27.2x | 0.0% | 95.4% |
| 2024Q1 | 28.1x | 28.1x | 30.1x | 0.0% | 95.4% |
| 2024Q2 | 29.6x | 29.5x | 31.3x | 0.0% | 95.4% |
| 2024Q3 | 28.9x | 29.7x | 31.6x | 0.0% | 95.5% |
| 2024Q4 | 28.2x | 28.6x | 30.8x | 0.0% | 95.2% |
| 2025Q1 | 25.5x | 26.4x | 29.7x | 0.0% | 94.7% |
| 2025Q2 | 25.8x | 26.8x | 33.4x | 0.1% | 94.8% |
| 2025Q3 | 27.6x | 29.1x | 33.1x | 1.2% | 95.0% |
| 2025Q4 | 29.1x | 28.7x | 32.5x | 23.2% | 93.7% |
| 2026Q1 | 25.2x | 25.0x | 29.5x | 48.3% | 93.8% |
| 2026Q2 | 27.3x | 27.1x | 31.2x | 76.3% | 94.2% |
| 2026Q3 | 26.3x | 25.9x | 31.5x | 100.0% | 94.9% |

# S&P 500 price to next-four-quarters free cash flow

This repo computes the S&P 500's quarterly price to next-four-quarters free cash flow (P/FCF) from 2010 Q1 to 2026 Q3. It extends the series with forward FCF (eFCF) for calendar 2027 and for the last four quarters the 3-statement models project (2027 Q4 to 2028 Q3), priced at the latest close.

Latest numbers, the full quarterly table and the validation results are in [RESULTS.md](RESULTS.md). The chart is [outputs/sp500_pfcf_chart.png](outputs/sp500_pfcf_chart.png). A web page with the same content is at https://4lex-4shaw.github.io/sp500-forward-fcf-multiple/.

![chart](outputs/sp500_pfcf_chart.png)

## Definition

- FCF is cash from operations minus capital expenditures (purchases of property, plant and equipment).
- For quarter-end t, the basket is the index members at t. Share classes of one issuer count as one company.
- The numerator is the sum of the basket's market caps at t. The denominator is the sum of the same companies' FCF over calendar quarters t+1 to t+4.
- A company enters both sums only if it has a market cap at t and FCF for all four forward quarters. The output reports that covered share for every quarter.
- Trailing P/FCF uses quarters t-3 to t with the same rule.
- Each fiscal quarter is assigned to the calendar quarter that holds most of it: the quarter of its period end minus 45 days.

## Realized and projected FCF

- Realized FCF comes from SEC 10-Q and 10-K filings. Quarters back to 2009 come from per-company long-history files built from XBRL and pre-XBRL filings. The actual columns of the current 3-statement models override them where both exist, because the models carry later restatements.
- Projected FCF comes from the estimate columns of the current models ("Free cash flow (CFO less capex)" on the Cash Flow sheet). Each model projects eight quarters after its last filed quarter. For most companies that runs through calendar 2028 Q3.
- Calendar 2028 Q4 is outside most models, so the repo does not report a calendar 2028 eFCF. It reports the last four modeled quarters (2027 Q4 to 2028 Q3) instead.
- Each quarterly row reports the share of its forward FCF that comes from projections. Quarter-ends from 2025 Q4 on include projected quarters, and the chart draws them dashed.
- Only current members have models. A company that left the index after 2025 has no projections, so it drops out of forward windows that need them.
- The latest close (2026-12-09) falls in 2026 Q4, so its next four quarters are calendar 2027. The latest-close multiple on calendar 2027 eFCF is therefore the current P/next-4Q FCF.

## Membership

- Quarter-end membership comes from the dated component lists in [fja05680/sp500](https://github.com/fja05680/sp500) through 2026-08-18. Dated additions and removals from Wikipedia's [S&P 500 changes table](https://en.wikipedia.org/wiki/List_of_S%26P_500_companies) are applied after that. Snapshots of both are in data/sources/.
- Index tickers are mapped to SEC registrants (CIK) in this order: a removal event that closes the ticker's membership spell (data/sources/removed_since_2000.json), then dated ticker renames, then the aliases in data/sources/ticker_aliases.csv, then current members. A dated rename applies before its date even when a current member now uses the old ticker. For example, IR was Ingersoll-Rand plc (now TT) until 2020.
- Seven index tickers seen since 2009 have no registrant match: ATGE, CCEP, HONA, RRD, S, VYLR and WYND. Ten registrants have no long-history file. Both groups count as uncovered.

## Market caps and weights

- S&P's official weights are licensed, so the repo weights members by total market cap: the unadjusted close times as-reported shares outstanding. It applies no float adjustment.
- Against the float-adjusted weights slickcharts.com published on 2026-12-09, every one of the top 100 members with a cap here sits within 10% of the median ratio between the two (RESULTS.md).
- From 2021-12-31 on, prices come from Massive (formerly Polygon.io) US stocks day-aggregate flat files. These hold the unadjusted close of every ticker that traded that day, delisted ones included.
- Before 2021-12-31, prices come from Yahoo Finance through yfinance. Yahoo's close is split adjusted, so the code multiplies it by every later split to recover the price that traded.
- Share counts come from SEC XBRL company facts, merged across a company's current and predecessor registrants:
  - dei:EntityCommonStockSharesOutstanding from the cover page.
  - us-gaap:WeightedAverageNumberOfSharesOutstandingBasic as first filed.
  - Weighted basic shares from the long-history files, with their recorded split restatements backed out.
  - Every count is restated to the quarter-end using the splits between the count's filing date and the quarter-end.
  - When the sources disagree, src/s05_caps.py picks one by the rules in its docstring. A three-way median outvotes one bad count. Two-way rules catch a cover page that lists one share class, a cover date after a merger, and values tagged in thousands.
- Berkshire Hathaway reports shares in Class A equivalents, so those counts are priced with BRK.A (data/sources/price_class_overrides.csv).
- Checks in src/s05_caps.py:
  - A share count more than 1.5x away from both neighbouring quarters, while the neighbours agree within 20%, is dropped.
  - Each cap is compared with the filer's own dei:EntityPublicFloat. For a removed company priced from Yahoo, a ratio outside 0.33 to 5 means Yahoo's symbol now points at a different security, and all of that company's Yahoo prices are dropped. The check dropped two companies' Yahoo prices. For El Paso (EP), Yahoo's symbol now returns another security's prices. For Whirlpool (WHR, since removed from the index), the float fact itself looks mis-tagged, so that drop is conservative.

## All members and ex-financials

- Bank and insurer operating cash flow includes loan, deposit and trading flows, and many banks do not tag capex. Their FCF does not measure cash available to shareholders the way it does for industrial companies.
- The repo publishes both versions. Ex-financials drops GICS Financials for current members, and SIC 6000-6499 and 6700-6799 (except 6798, REITs) for removed members.
- A bank with operating cash flow but no reported capex has no FCF. It is not given zero capex.

## Coverage

Every row of outputs/sp500_pfcf_quarterly.csv reports:

- members, members with a market cap and members covered.
- The covered share of members with a market cap, `coverage_cap_share`.
- `est_coverage_of_index_cap`, an estimate of the covered share of the whole index. It adds each uncovered member's latest public float as a stand-in for its missing market cap, and is used for this statistic only.

## Caveats

- Yahoo serves almost no delisted tickers, so most companies that left the index before 2022 have no price before 2022. In 2010 to 2021, about 330 to 450 of roughly 500 members have a market cap, and the estimated covered share of whole-index value runs from about 72% to 83%. The covered basket leans toward companies that still trade, which is a survivorship tilt. From 2022 on, Massive prices cover every member.
- Issuers whose XBRL facts have no total share count across classes have no market cap here. Visa, Berkshire Hathaway after 2015, Hershey, Constellation Brands and Tyson are the largest. Together with smaller cases they held 3.4% of published index weight on 2026-12-09.
- Market caps are not float adjusted, so companies with large insider holdings weigh more here than in the official index.
- The long-history files label some 52-53 week filers one fiscal year off. The code drops 123 long-history values whose cited filing was made before the period ended. Where the model actuals and the long history overlap, the models win; 161 overlapping quarters differ by more than 5%.
- Utilities and other capex-heavy members can have negative FCF, which lowers the denominator. Both the ex-financials and all-members versions include them.
- Projections are the models' current estimates as of 2026-12-10, not street consensus FCF.
- The basket is fixed at t. A company acquired during its forward window has missing FCF for the later quarters and counts as uncovered.

## Reproduce

```
./run_all.sh
```

Steps (src/):

1. s01_membership.py: quarter-end membership mapped to registrants.
2. s02_fundamentals.py: quarterly CFO, capex and FCF, realized and projected.
3. s03_sec_shares.py: SEC company facts (share counts, public float), cached per CIK.
4. s04_prices.py: quarter-end closes (Massive from 2021-12-31, Yahoo before).
5. s05_caps.py: share-count selection, market caps and validation checks.
6. s06_compute.py: the multiples and coverage.
7. s07_validate_chart.py: comparison with published weights, and the chart.
8. s08_report.py: RESULTS.md and the Pages site.

Steps 2 and 5 read the local 3-statement model pipeline (SP500_ANALYST, default /workspace/sp500-analyst). Step 4 needs Massive flat-file credentials (MASSIVE_ENV). The derived inputs are committed in data/derived/, so you can rerun steps 6 to 8 from the repo alone. Raw closes (data/derived/prices.csv) are not committed. caps.csv holds the close used for each market cap.

## Outputs

- outputs/sp500_pfcf_quarterly.csv: one row per quarter-end, all-members and ex-financials columns.
- outputs/sp500_efcf_forward.csv: eFCF and implied multiples at the latest close.
- outputs/summary.json: medians, ranges, coverage and the latest-close numbers.
- outputs/validation_current_weights.csv and .json: comparison with published weights.
- data/derived/: membership, companies, quarterly FCF, SEC share facts, market caps and public float checks.

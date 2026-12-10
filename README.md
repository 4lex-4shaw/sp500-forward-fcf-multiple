# S&P 500 price to next-four-quarters free cash flow

This repo computes the S&P 500's price to next-four-quarters free cash flow (P/FCF) from 2010 to the latest close. It has a daily series (the chart), a quarterly series, and forward multiples at the latest close on calendar 2027 eFCF and on the last four quarters the 3-statement models project (2027 Q4 to 2028 Q3).

Latest numbers, the quarterly table and the validation results are in [RESULTS.md](RESULTS.md). The chart is [outputs/sp500_pfcf_chart.png](outputs/sp500_pfcf_chart.png). The same content is on https://4lex-4shaw.github.io/sp500-forward-fcf-multiple/.

![chart](outputs/sp500_pfcf_chart.png)

## Definitions

- FCF is cash from operations minus capital expenditures (purchases of property, plant and equipment).
- Share classes of one issuer count as one company.
- A company enters a multiple only if it has a market cap and FCF for all four quarters of its forward window. Every row reports that covered share.

### Daily series (chart, outputs/sp500_pfcf_daily.csv, src/s06b_daily.py)

- Denominator: for each trading day d and each member, Q is the company's latest fiscal quarter whose 10-Q or 10-K was filed on or before d. The filing date comes from EDGAR's filing index (data.sec.gov/submissions), matched on the filing's report date within 5 days of the quarter's period end. The forward window is the four fiscal quarters after Q (Q+1 to Q+4). The index denominator on d is the sum of those windows over the members covered that day, so it steps company by company through each earnings season.
- Realized FCF is used for quarters that have been reported as of today, and model projections for the rest. Each day reports the share of its forward FCF that comes from projections, and the chart draws days with any projected FCF dashed. The lower panel plots that share.
- Numerator: each covered member's own close on d times the share count the market-cap rule selects on d (the most recent count filed on or before d; multi-class companies sum their classes, with listed second classes at their own close). The rule is re-run for a member whenever a filing, a split, or the 200-day staleness limit could change its count. Daily closes come from the same source and symbol as the member's quarter-end close: Massive day files from 2021-12-31 (every trading day's file, src/s04d_massive_daily.py), and before that Yahoo, FINSABER or Tiingo.
- Fallback: a member-day with no own close uses the member's quarter-end market cap scaled by the S&P 500 index level (^GSPC close on d over the close at the quarter-end, data/derived/gspc_daily.csv). Each daily row reports the share of covered market cap that comes from the fallback, and outputs/summary.json reports it over all days.
- Membership on d is the membership at the most recent calendar quarter-end on or before d, the same basket as the quarterly series. A member that leaves the index during a quarter stays in that quarter's daily basket.

### Quarterly series (outputs/sp500_pfcf_quarterly.csv, src/s06_compute.py)

- For quarter-end t, the basket is the index members at t. The numerator is the basket's market caps at t. The denominator is the same companies' FCF over calendar quarters t+1 to t+4.
- Each fiscal quarter is assigned to the calendar quarter that holds most of it: the quarter of its period end minus 45 days.
- Trailing P/FCF uses quarters t-3 to t.
- On quarter-end days the daily and quarterly values differ, because the daily window follows each company's filings and the quarterly window uses calendar quarters.

## FCF sources

- Current members: per-company long-history files built from SEC 10-Q and 10-K filings back to 2009, overridden by the actual columns of the current 3-statement models where both exist.
- Removed members: the historical 3-statement workbooks built for every company removed since 2000 ("Long History" sheet, sp500-analyst/phase3/out_models and phase4/out_models), read with the same priority as the current models' actuals. 556 workbooks are read (546 from phase 3, 10 from phase 4). They are uploaded as Google Sheets, one per ticker, to the Drive folder that holds the removed-company models.
- Projected FCF comes from the estimate columns of the current models ("Free cash flow (CFO less capex)" on the Cash Flow sheet). Each model projects eight quarters after its last filed quarter. Removed companies have no projections.
- The code drops 123 long-history values whose cited filing was made before the period ended (52-53 week filers labeled one fiscal year off).

## Membership and removals since 2009

- Quarter-end membership comes from the dated component lists in [fja05680/sp500](https://github.com/fja05680/sp500) through 2026-08-18, then dated changes from Wikipedia's [S&P 500 changes table](https://en.wikipedia.org/wiki/List_of_S%26P_500_companies). Snapshots of both are in data/sources/.
- src/s00_removals.py lists every removal since 2009-01-01 in data/derived/removals_since_2009.csv and cross-checks the two sources: 391 removal events in the fja05680 lists and 8 more after they end. 384 of the 391 also appear in the Wikipedia table within 10 days (150 days for ticker changes, which the two sources date weeks apart). The 7 that do not are ticker changes (SYMC, BLL, NLOK, FISV, CDAY, FI, EQR) whose Wikipedia rows carry other dates; the 6 Wikipedia-only rows are the same kind of change plus BMS and the one-day MasterBrand (MBC) entry.
- Categories: 350 companies removed, 47 ticker changes where the registrant stayed in the index, and 2 removals whose registrant is a current member under another ticker (Schering-Plough, now Merck's registrant, and MetroPCS, now T-Mobile US).
- Tickers map to SEC registrants (CIK) through data/sources/removed_since_2000.json, data/sources/removal_cik_overrides.csv, dated renames, data/sources/ticker_aliases.csv and the current member list. The overrides file resolves the removals the first file left open (ACAS, DDR, CITGQ, ATGE, RRD, S, CCEP, WYND and others), each checked against EDGAR's company-name file and the filer's 10-K/10-Q dates. It also separates ticker changes where a new registrant replaced the old one: PARA to PSKY (Paramount Global), MYL to VTRS (Mylan N.V.), WRK to SW (WestRock) and BHGE (Baker Hughes Inc before 2017).
- outputs/removals_coverage.csv reports, for each removal, its member quarter-ends from 2009 Q4, how many have a market cap, and how many have FCF.

## Market caps and weights

- Market cap = calendar quarter-end close times the most recent share count published on or before that date. "Published" is the SEC filing date of the 10-Q/10-K that states the count, so no count filed after the date is used. The rule applies to every member and quarter. caps.csv records the filing date of every count used.
- Count candidates, each the most recent filed on or before the date and within 200 days of it: dei:EntityCommonStockSharesOutstanding (cover page), us-gaap:WeightedAverageNumberOfSharesOutstandingBasic as first filed, and long-history weighted basic shares with the filing date looked up from the cited accession number. Each is restated for splits between its filing date and the quarter-end. src/s05_caps.py picks one by the rules in its docstring.
- Weights are total market cap, not float adjusted. S&P's official weights are licensed.

### Prices

- From 2021-12-31: Massive (formerly Polygon.io) US stocks day-aggregate flat files, unadjusted closes for every ticker that traded, delisted ones included. The Massive key reaches no flat files before 2021-12-31.
- Before 2021-12-31: Yahoo Finance through yfinance, with later splits multiplied back in. Where Yahoo has no close, the FINSABER reproduction dataset ([finsaber-team/FINSABER-reproduce](https://huggingface.co/datasets/finsaber-team/FINSABER-reproduce), Apache-2.0, daily prices 2000 to 2024 for 1,017 past and present S&P 500 symbols including delisted ones). It supplied 4,218 quarter-end closes. Its close matches Yahoo or Massive within 1% on 24,675 of 25,090 overlapping company-quarters (98.3%). Its close carries some later spin-off adjustments (for example T and J), and some of its symbols hold only a later company that reused the ticker (for example DOW, EMC, STI, CA), so it is used only inside a company's own membership spell and every resulting cap goes through the public float check.
- Tiingo end-of-day prices (src/s04c_tiingo.py) cover members that still have no close before 2022 and removed companies whose Yahoo prices failed the public float check. Each ticker is resolved with Tiingo's search endpoint including delisted listings, matched on exact ticker and SEC name, and fetched by Tiingo permaTicker, because many delisted tickers now belong to another company. A candidate is kept only if it has closes in at least half of the company's member quarter-end windows. The token is read from a file outside the repo. Requests are spaced 75 seconds apart for the free tier's hourly limit and every response is cached, so reruns make no repeat requests. cache/tiingo/resolved.json records each resolution.
- Split history after 2021 comes from Yahoo (src/s04b_splits.py).

### Multi-class companies

- When the most recent filing on or before the date lists more than one class on its cover, the market cap is the sum over classes. The per-class counts come from each filing's first XBRL report page (R1, "Document and Entity Information" or "Cover"), read by src/s03c_cover_classes.py and src/s03e_cover_parse.py, because SEC company facts carry only the non-dimensional cover count.
- A class with its own listed symbol is priced at its own close. Any other class is priced at its as-converted equivalent: the conversion ratio times the close of the index symbol. A class with no conversion row is left out and logged.
- data/sources/share_class_conversions.csv holds every ratio with its basis. The main ones:
  - Berkshire Hathaway: 1 Class A = 1,500 Class B from 2010-01-21 (30 before the 50-for-1 Class B split). Priced at BRK.B.
  - Visa: class B, B-1, B-2, B-3 and C at the class A conversion rates Visa states in each 10-K/10-Q (custom XBRL element v:CommonStockConversionRate, read from the filing's XBRL instance by src/s03d_visa_rates.py, most recent filed on or before the date). Examples: class B 0.555 (2010-06-30), 0.4121 (2014-12-31), 1.6483 after the 2015 4-for-1 split, 1.5875 (2023-12-31); class B-1 1.5400 and class C 4.0 (2026-09-30). Visa's convertible preferred series are not included. The first stated rate is in the 10-Q filed 2010-08-02, so 2009 Q4 and 2010 Q1 use the class A cover count alone.
  - Hershey: Class B converts 1:1 into Common Stock.
  - Constellation Brands (Class B, Class 1), Tyson (Class B), Meta, Comcast, Nike, Mastercard, Estee Lauder, Ralph Lauren, UPS, Universal Health, Ford and others: 1:1 into the index class.
  - Listed second classes priced at their own close: GOOG, FOX, NWS, BF.A, LEN.B, UA, DISCB, DISCK, MKC.V, TAP.A.
  - Erie Indemnity: 1 Class B = 2,400 Class A.
  - Classes with votes but no economic rights count as zero: TKO Class B, Carvana Class B, Ares Class B and C, Interactive Brokers Class B, Palantir Class F.
- Quarters with no multi-class cover filed yet fall back to the single-count rules. For Berkshire those quarters price the weighted count, which is stated in Class A equivalents, with the BRK.A close (data/sources/price_class_overrides.csv).

### Checks

- A share count more than 1.5x away from both neighbouring quarters, while the neighbours agree within 20%, is dropped.
- Each cap is compared with the filer's own dei:EntityPublicFloat: 8,802 checks, median ratio 1.012. For a removed company priced from Yahoo, a ratio outside 0.33 to 5 drops that company's Yahoo prices (El Paso and Whirlpool).
- Against the float-adjusted weights slickcharts.com published on 2026-12-09, all of the top 100 members have a cap here and all sit within 10% of the median ratio (1.005). Members with no cap hold 0.15% of published weight (HONA and VYLR, 2026 Q4 additions without SEC history in the pipeline).

## All members and ex-financials

- Bank and insurer operating cash flow includes loan, deposit and trading flows, and many banks do not tag capex, so the repo also publishes an ex-financials version. It drops GICS Financials for current members, and SIC 6000-6499 and 6700-6799 (except 6798, REITs) for removed members.
- A bank with operating cash flow but no reported capex has no FCF. It is not given zero capex.

## Coverage and gaps

- Quarterly rows report members, members with a market cap, members covered, the covered share of capped members, and an estimated covered share of the whole index (public float stands in for missing caps).
- Before 2022, 434 to 498 of about 500 members have a market cap each quarter. outputs/removals_coverage.csv lists every removed company's covered quarters. Tiingo found no listing with prices for DirecTV (DTV), El Paso (EP) or Chesapeake before its rename to Expand Energy (EXE); the commit message states which tickers the Tiingo fetch had reached when the outputs were built.
- Signature Bank and First Republic Bank filed with the FDIC, not the SEC, so no 3-statement model or SEC share count exists for them.
- The basket is fixed at t. A company acquired during its forward window has missing FCF for the later quarters and counts as uncovered.
- Projections are the models' estimates as of 2026-12-10, not street consensus.

## Reproduce

```
./run_all.sh
```

Steps (src/): s00 removals list; s01 membership; s02 quarterly FCF; s03 SEC company facts; s03a EDGAR filing index; s03c R1 cover pages; s03d Visa conversion rates; s03e per-class cover counts; s04c Tiingo backfill (needs TIINGO_TOKEN_FILE); s04 quarter-end closes; s04b split history; s04d every Massive day file; s05 market caps; s06 quarterly multiples; s06b daily multiples; s07 validation and chart; s07b removal coverage; s08 RESULTS.md and the Pages site.

Steps s02 and s05 read the local 3-statement model pipeline (SP500_ANALYST, default /workspace/sp500-analyst). Step s04 needs Massive flat-file credentials (MASSIVE_ENV). Derived inputs are committed in data/derived/, except raw closes (data/derived/prices.csv); caps.csv holds the close used for each market cap.

## Outputs

- outputs/sp500_pfcf_daily.csv: one row per trading day, all-members and ex-financials columns, projected share of forward FCF.
- outputs/sp500_pfcf_quarterly.csv: one row per quarter-end.
- outputs/sp500_efcf_forward.csv: eFCF and implied multiples at the latest close.
- outputs/summary.json: medians, ranges, coverage, daily statistics and the latest-close numbers.
- outputs/validation_current_weights.csv and .json, outputs/removals_coverage.csv.
- data/derived/: membership, removals, companies, quarterly FCF, SEC share facts, per-class cover counts, Visa rates, market caps and public float checks.

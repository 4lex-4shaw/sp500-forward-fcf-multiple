"""Writes RESULTS.md and docs/index.html (GitHub Pages) from the outputs."""
import csv, json, shutil
from config import OUTPUTS, REPO


def f1(x):
    return f"{float(x):.1f}x" if x not in (None, "") else "n/a"


def pct(x):
    return f"{100 * float(x):.1f}%"


def pf_line():
    from config import DERIVED
    import statistics as st
    v = [r for r in csv.DictReader(open(DERIVED / "validation_public_float.csv")) if r["float_tag_scale_error"] == "0"]
    rs = sorted(float(r["ratio"]) for r in v)
    inband = sum(1 for x in rs if 0.8 <= x <= 2.0) / len(rs)
    return (f"- Market cap against each filer's own dei:EntityPublicFloat at the nearest quarter-end: {len(rs):,} checks, "
            f"median ratio {st.median(rs):.3f}, {100 * inband:.1f}% between 0.8 and 2.0 (float excludes affiliates' shares, so the ratio sits at or above 1). "
            f"Rows: data/derived/validation_public_float.csv.")


def main():
    s = json.load(open(OUTPUTS / "summary.json"))
    v = json.load(open(OUTPUTS / "validation_current_weights.json"))
    rows = list(csv.DictReader(open(OUTPUTS / "sp500_pfcf_quarterly.csv")))
    L = [f"# Results (latest close {s['as_of_close']})", "",
         "The chart is daily: each member's market cap is its own close times the latest share count filed by that day, and its forward window is the four fiscal quarters after its latest 10-Q or 10-K filed by that day. The quarterly table below uses calendar quarters (t+1 to t+4) at quarter-end closes. Daily rows: outputs/sp500_pfcf_daily.csv.", ""]
    for key, name in (("all", "All members"), ("exfin", "Ex-financials")):
        x = s[key]
        L += [f"## {name}", "",
              f"- Median P / next-4Q FCF, 2010 Q1 to 2026 Q3: {f1(x['median_2010Q1_2026Q3'])}.",
              f"- Low: {f1(x['min'][1])} at {x['min'][0]}. High: {f1(x['max'][1])} at {x['max'][0]}.",
              f"- {x['latest_quarter_end'][0]} quarter-end: {f1(x['latest_quarter_end'][1])}, with {pct(x['latest_quarter_end'][2])} of the forward FCF from model projections.",
              f"- Covered share of members with a market cap: {pct(x['coverage_cap_share_min_median_max'][0])} to {pct(x['coverage_cap_share_min_median_max'][2])}, median {pct(x['coverage_cap_share_min_median_max'][1])}.",
              f"- Estimated covered share of whole-index value: {pct(x['est_coverage_of_index_cap_min_median_max'][0])} to {pct(x['est_coverage_of_index_cap_min_median_max'][2])}, median {pct(x['est_coverage_of_index_cap_min_median_max'][1])}.", ""]
        dl = x.get("daily")
        if dl:
            L += [f"- Daily series ({dl['n_days']:,} trading days, {dl['first']} to {dl['last'][0]}): latest {f1(dl['last'][1])} with {pct(dl['last'][2] or 0)} of forward FCF from model projections; median {f1(dl['median'])}; low {f1(dl['min'][1])} on {dl['min'][0]}; high {f1(dl['max'][1])} on {dl['max'][0]}. Share of covered daily market cap from the index-scaled fallback: {100 * dl['fallback_share_of_cap_all_days']:.2f}% over all days ({100 * dl['fallback_share_of_cap_before_2022']:.2f}% before 2022, {100 * dl['fallback_share_of_cap_from_2022']:.2f}% from 2022), at most {100 * float(dl['fallback_share_of_cap_max_day'][1]):.1f}% on one day ({dl['fallback_share_of_cap_max_day'][0]}).", ""]
        L += ["| Window at latest close | eFCF ($bn) | Covered market cap ($tn) | P/eFCF | Covered share of capped members | Members covered |", "|---|---|---|---|---|---|"]
        for w, y in x["at_latest_close"].items():
            L.append(f"| {w} | {y['efcf_bn']:,.0f} | {y['covered_cap_tn']:.1f} | {f1(y['p_fcf'])} | {pct(y['coverage_cap_share'])} | {y['members_covered']} |")
        tr = list(x["at_latest_close"].values())[0]["trailing_p_fcf"]
        L += ["", f"Trailing-4Q P/FCF at the latest close (2025 Q4 to 2026 Q3 FCF): {f1(tr)}.", ""]
    L += ["## Validation", "",
          pf_line(),
          f"- Latest-close weights against the weights slickcharts.com published on 2026-12-09: {v['top100_with_cap']} of the top 100 members have a cap here; the median ratio of this repo's weight to the published weight is {v['median_ratio_top100']:.3f}, and {pct(v['share_within_10pct_of_median_top100'])} of them sit within 10% of that median. Members with no cap here hold {v['published_weight_of_members_without_cap_pct']:.2f}% of published weight; the largest are " + ", ".join(f"{t} ({w}%)" for t, w in v["largest_members_without_cap"][:5]) + ".", ""]
    L += ["## Quarterly series", "", "| Quarter | All P/next-4Q | Ex-fin P/next-4Q | All trailing | Projected share of forward FCF | Covered share (all) |", "|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['quarter']} | {f1(r['all_p_fcf_next4q'])} | {f1(r['exfin_p_fcf_next4q'])} | {f1(r['all_p_fcf_trailing4q'])} | {pct(r['all_projected_share_of_fcf'] or 0)} | {pct(r['all_coverage_cap_share'])} |")
    (REPO / "RESULTS.md").write_text("\n".join(L) + "\n")
    docs = REPO / "docs"; docs.mkdir(exist_ok=True)
    shutil.copy(OUTPUTS / "sp500_pfcf_chart.png", docs / "sp500_pfcf_chart.png")
    body = []
    for line in L:
        if line.startswith("# "):
            body.append(f"<h1>{line[2:]}</h1>")
        elif line.startswith("## "):
            body.append(f"<h2>{line[3:]}</h2>")
        elif line.startswith("- "):
            body.append(f"<li>{line[2:]}</li>")
        elif line.startswith("|---"):
            continue
        elif line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            body.append("<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>")
        elif line:
            body.append(f"<p>{line}</p>")
    html, intable = [], False
    for b in body:
        if b.startswith("<tr>") and not intable:
            html.append("<table>"); intable = True
        if not b.startswith("<tr>") and intable:
            html.append("</table>"); intable = False
        html.append(b)
    if intable:
        html.append("</table>")
    page = f"""<!doctype html><html><head><meta charset="utf-8"><title>S&amp;P 500 P / next-4Q FCF</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{{font-family:system-ui,sans-serif;max-width:1100px;margin:2em auto;padding:0 1em;color:#222}}img{{max-width:100%}}
table{{border-collapse:collapse;margin:1em 0;font-size:14px}}td{{border:1px solid #ddd;padding:4px 8px;text-align:right}}tr:first-child td{{font-weight:600;background:#f4f4f4}}</style></head>
<body><p><a href="https://github.com/4lex-4shaw/sp500-forward-fcf-multiple">Code, data and method on GitHub</a></p>
<img src="sp500_pfcf_chart.png" alt="S&amp;P 500 price to next-four-quarters FCF">
{''.join(html)}</body></html>"""
    (docs / "index.html").write_text(page)
    print("RESULTS.md and docs/index.html written")


if __name__ == "__main__":
    main()

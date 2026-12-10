"""Coverage of every removal since 2009: for each removal event in data/derived/removals_since_2009.csv, the
member quarter-ends from 2009 Q4 on that map to the removed registrant, how many have a market cap, how many have
realized FCF for that calendar quarter, and the price source used.
Output: outputs/removals_coverage.csv
"""
import csv
from collections import defaultdict
from config import DERIVED, OUTPUTS


def main():
    rem = list(csv.DictReader(open(DERIVED / "removals_since_2009.csv")))
    mem = list(csv.DictReader(open(DERIVED / "membership.csv")))
    caps = {(r["date"], r["company"]): r for r in csv.DictReader(open(DERIVED / "caps.csv"))}
    fcf = {(r["company"], r["cal_quarter"]) for r in csv.DictReader(open(DERIVED / "fcf_quarterly.csv")) if r["fcf"] not in ("", "None")}
    out = []
    for e in rem:
        if not e["category"].startswith(("company removed", "ticker change with a new")):
            continue
        rows = [m for m in mem if m["index_ticker"] == e["ticker"] and m["quarter"] >= "2009Q4" and m["quarter_end"] < e["removal_date"]
                and (not e["cik"] or m["cik"] == str(e["cik"]))]
        comp = rows[0]["company"] if rows else ""
        ncap = sum(1 for m in rows if caps.get((m["quarter_end"], m["company"]), {}).get("market_cap"))
        nf = sum(1 for m in rows if (m["company"], m["quarter"]) in fcf)
        src = sorted({caps[(m["quarter_end"], m["company"])]["price_source"] for m in rows if (m["quarter_end"], m["company"]) in caps})
        out.append({"removal_date": e["removal_date"], "ticker": e["ticker"], "cik": e["cik"], "company_file": comp, "member_quarters_from_2009Q4": len(rows),
                    "quarters_with_market_cap": ncap, "quarters_with_fcf": nf, "price_sources": ";".join(src)})
    with open(OUTPUTS / "removals_coverage.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    need = [r for r in out if r["member_quarters_from_2009Q4"]]
    full = [r for r in need if r["quarters_with_market_cap"] == r["member_quarters_from_2009Q4"] and r["quarters_with_fcf"] == r["member_quarters_from_2009Q4"]]
    q = sum(r["member_quarters_from_2009Q4"] for r in need)
    print("removal events", len(out), "with member quarter-ends from 2009Q4", len(need), "fully covered", len(full),
          "member-quarters", q, "with cap", sum(r["quarters_with_market_cap"] for r in need), "with fcf", sum(r["quarters_with_fcf"] for r in need))
    print("no cap at all:", [(r["ticker"], r["removal_date"], r["member_quarters_from_2009Q4"]) for r in need if r["quarters_with_market_cap"] == 0])


if __name__ == "__main__":
    main()

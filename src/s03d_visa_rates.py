"""Visa class B and class C conversion rates (shares of class A per share) as stated in each Visa 10-K/10-Q.
Visa tags them with its own XBRL element v:CommonStockConversionRate, which the SEC company-facts API does not
carry, so the script reads each filing's XBRL instance document. Cached in cache/visa_instances/.
Output: data/derived/visa_conversion_rates.csv (accession, filing date, class, as-of date, rate).
"""
import csv, json, re
from config import DERIVED, CACHE
import s03c_cover_classes as C

CIK = 1403161
OUT = CACHE / "visa_instances"


def instance(accn):
    p = OUT / f"{accn}.xml"
    if p.exists():
        return p.read_text()
    a = accn.replace("-", "")
    idx = C.fetch(f"https://www.sec.gov/Archives/edgar/data/{CIK}/{a}/index.json")
    if not idx:
        return ""
    names = [i["name"] for i in json.loads(idx)["directory"]["item"]]
    inst = [n for n in names if n.endswith("_htm.xml")] or [n for n in names if re.fullmatch(r"v-\d{8}\.xml", n)]
    txt = ""
    if inst:
        b = C.fetch(f"https://www.sec.gov/Archives/edgar/data/{CIK}/{a}/{inst[0]}")
        txt = b.decode("utf-8", "replace") if b else ""
    OUT.mkdir(parents=True, exist_ok=True)
    p.write_text(txt)
    return txt


def classkey(member):
    m = re.search(r"CommonClass([A-Z])(\d?)Member", member) or re.search(r"Class([A-Z])(\d?)CommonStockMember", member)
    return (m.group(1) + m.group(2)) if m else None


def main():
    rows = []
    for accn, form, filed, rep, x in C.filings(CIK):
        t = instance(accn)
        if not t:
            continue
        ctx = {}
        for cid, body in re.findall(r'<(?:xbrli:)?context id="([^"]+)">(.*?)</(?:xbrli:)?context>', t, re.S):
            dims = re.findall(r'<xbrldi:explicitMember dimension="([^"]+)">([^<]+)<', body)
            inst = re.search(r"<(?:xbrli:)?instant>([^<]+)<", body) or re.search(r"<(?:xbrli:)?endDate>([^<]+)<", body)
            ctx[cid] = (dims, inst.group(1) if inst else "")
        for cid, val in re.findall(r'<v:CommonStockConversionRate[^>]*contextRef="([^"]+)"[^>]*>([^<]+)<', t):
            dims, d = ctx.get(cid, ([], ""))
            cls = [m for dim, m in dims if dim.endswith("StatementClassOfStockAxis")]
            if len(dims) != 1 or not cls:
                continue
            k = classkey(cls[0])
            try:
                val = float(val.strip())
            except ValueError:
                continue
            if k and val > 0:
                rows.append({"accession": accn, "form": form, "filed": filed, "class": k, "as_of": d, "rate": val, "member": cls[0]})
    with open(DERIVED / "visa_conversion_rates.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["accession", "form", "filed", "class", "as_of", "rate", "member"]); w.writeheader(); w.writerows(rows)
    print("rates", len(rows), "filings with a rate", len({r["accession"] for r in rows}), "first", min((r["filed"] for r in rows), default=None))


if __name__ == "__main__":
    main()

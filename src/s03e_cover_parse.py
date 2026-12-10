"""Per-class cover-page share counts from the cached R1 pages (s03c), one row per filing and class.

For each class the parser reads the "Entity Common Stock, Shares Outstanding" value and the class it belongs to:
the XBRL member named in the cell (for example us-gaap_CommonClassAMember) when the page shows it, otherwise the
heading row above the value (for example "Class B common stock" or "Common Class A [Member]"). A "Trading Symbol"
row under the same heading gives that class's exchange symbol (2019 and later covers).
Class keys: A, B, C, B1 (for "Class B-1"), COMMON (a class with no letter), or the heading text for anything else.
Output: data/derived/cover_class_shares.csv (cik, accession, form, filed, report_date, class_key, class_label, shares, symbol)
"""
import csv, json, re
from config import DERIVED, CACHE

R1 = CACHE / "r1"
SUB = CACHE / "submissions"
NUM = re.compile(r"^\s*([\d,]+)")
SO = re.compile(r"Entity Common Stock,? Shares Outstanding", re.I)
DEI_ROW = re.compile(r"^(Document|Entity|Amendment|Current Fiscal|Trading Symbol|Security|Title of|Name of|No Trading|Local Phone|City Area|ICFR|Auditor)", re.I)


def classkey(text):
    t = text or ""
    m = re.search(r"CommonClass([A-Z])(\d?)Member", t) or re.search(r"_?Class([A-Z])(\d?)(?:Common|Ordinary)\w*Member", t)
    if m:
        return m.group(1) + m.group(2)
    if re.search(r"((^|_)CommonStockMember$|^Common Stock( \[Member\])?$|^Common Shares?( \[Member\])?$)", t.strip(), re.I):
        return "COMMON"
    m = re.search(r"\bClass ([A-Z])(?:-(\d))?\b", t, re.I) or re.search(r"\bCommon Class ([A-Z])(\d?)\b", t, re.I) or re.search(r"\b([A-Z])(\d?) common stock\b", t)
    if m:
        return m.group(1).upper() + (m.group(2) or "")
    if re.search(r"Series ([A-Z]) common", t, re.I):
        return "S" + re.search(r"Series ([A-Z])", t, re.I).group(1).upper()
    return re.sub(r"\s*\[Member\]", "", t).strip()[:60] or "COMMON"


def parse(rows):
    if not rows:
        return []
    head = " ".join(rows[0])
    scale = 1e6 if re.search(r"shares in Millions", head, re.I) else 1e3 if re.search(r"shares in Thousands", head, re.I) else 1
    cols = rows[0][1:] if rows[0][0] != "COLUMNS" else rows[0][1:]
    out, section, last = [], None, None
    for r in rows[1:]:
        lab, vals = r[0], r[1:]
        if SO.search(lab):
            hits = [(j, NUM.match(v).group(1), v) for j, v in enumerate(vals) if NUM.match(v or "")]
            for j, n, txt in hits:
                tag = re.search(r"(\w+Member)\b", txt)
                colh = cols[j] if j < len(cols) else ""
                src = tag.group(1) if tag else (colh if len(hits) > 1 and re.search(r"class|common", colh, re.I) else (section or "COMMON"))
                out.append({"class_key": classkey(src), "class_label": src, "shares": float(n.replace(",", "")) * scale, "symbol": ""})
            last = out[-1] if hits else last
        elif lab.strip() == "Trading Symbol":
            sym = next((v for v in vals if v.strip()), "")
            # 2019+ covers put the symbol either before or after the count inside one heading
            tgt = [o for o in out if o["class_label"] == (section or "COMMON")]
            if tgt and not tgt[-1]["symbol"]:
                tgt[-1]["symbol"] = sym
            else:
                pend[(section or "COMMON")] = sym
        elif not any(v.strip() for v in vals) and not DEI_ROW.match(lab):
            section = re.sub(r"\s*\[Member\]", "", lab).strip()
    for o in out:
        if not o["symbol"]:
            o["symbol"] = pend.get(o["class_label"], "")
    return out


pend = {}


def main():
    rows = []
    for d in sorted(R1.iterdir()):
        cik = int(d.name)
        sub = {f[0]: f for f in json.load(open(SUB / f"{cik}.json"))["filings"]} if (SUB / f"{cik}.json").exists() else {}
        for p in sorted(d.glob("*.json")):
            accn = p.stem
            pend.clear()
            res = parse(json.load(open(p))["rows"])
            f = sub.get(accn, [accn, "", "", "", 0])
            # one count per class key (a page can repeat a class under a second heading)
            seen = {}
            for o in res:
                seen.setdefault(o["class_key"], o)
            for o in seen.values():
                rows.append({"cik": cik, "accession": accn, "form": f[1], "filed": f[2], "report_date": f[3], **o})
    with open(DERIVED / "cover_class_shares.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["cik", "accession", "form", "filed", "report_date", "class_key", "class_label", "shares", "symbol"])
        w.writeheader(); w.writerows(rows)
    print("rows", len(rows), "filings", len({r["accession"] for r in rows}), "registrants", len({r["cik"] for r in rows}))


if __name__ == "__main__":
    main()

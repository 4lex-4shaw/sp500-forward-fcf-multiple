"""Cover-page share counts per class from each filing's first XBRL report page (R1: "Document and Entity
Information" or "Cover"), for registrants with more than one class of common stock.

Stage 1 reads R1 of up to six 10-K/10-Q filings per member registrant (the latest and one about every three
years back to 2009) to find registrants whose cover lists more than one class.
Stage 2 reads R1 of every 10-K/10-Q those registrants filed from 2009 on.
Each page is cached as parsed table rows in cache/r1/{cik}/{accession}.json (column headers and row cells), so
the interpretation in s03d can be rerun without refetching. Filings before XBRL have no R pages and are skipped.
"""
import csv, json, re, time, html, urllib.request, urllib.error, sys
from html.parser import HTMLParser
from config import DERIVED, CACHE, SEC_UA

R1 = CACHE / "r1"
SUB = CACHE / "submissions"


class T(HTMLParser):
    def __init__(self):
        super().__init__(); self.rows = []; self.row = None; self.cell = None; self.th = False
    def handle_starttag(self, tag, a):
        if tag == "tr": self.row = []
        elif tag in ("td", "th") and self.row is not None: self.cell = []; self.th = tag == "th"
        elif tag == "br" and self.cell is not None: self.cell.append(" ")
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip()); self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.row: self.rows.append(self.row)
            self.row = None
    def handle_data(self, d):
        if self.cell is not None: self.cell.append(d)


def xml_rows(b):
    """Pre-2011 R pages are XML (Row/Cell elements); return label + values per row and column labels."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(b)
    cols = [" ".join(t.strip() for t in (c.findtext("Label") or "").split()) for c in root.iter("Column")]
    labs = []
    for c in root.iter("Column"):
        ls = [l.get("Label") or (l.text or "") for l in c.iter("Label")]
        labs.append(" | ".join(x for x in ls if x))
    rows = [["COLUMNS"] + labs]
    for r in root.iter("Row"):
        lab = r.findtext("Label") or ""
        cells = [(c.findtext("NumericAmount") or c.findtext("RoundedNumericAmount") or c.findtext("NonNumbericText") or c.findtext("NonNumericText") or "") for c in r.iter("Cell")]
        rows.append([lab] + cells)
    return rows


def fetch(url):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": SEC_UA}), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (404, 403) and attempt >= 1:
                return None
            if e.code == 404:
                return None
            time.sleep(2 + 4 * attempt)
        except Exception:
            time.sleep(2 + 4 * attempt)
    return None


def get_r1(cik, accn):
    out = R1 / str(cik) / f"{accn}.json"
    if out.exists():
        return json.load(open(out))
    base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}/"
    res = {"rows": [], "kind": None}
    b = fetch(base + "R1.htm"); time.sleep(0.11)
    if b:
        p = T(); p.feed(b.decode("utf-8", "replace")); res = {"rows": p.rows[:120], "kind": "htm"}
    else:
        b = fetch(base + "R1.xml"); time.sleep(0.11)
        if b:
            try: res = {"rows": xml_rows(b)[:120], "kind": "xml"}
            except Exception as e: res = {"rows": [], "kind": "xml_error " + str(e)[:80]}
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out, "w"))
    return res


def n_classes(rows):
    lab = [r for r in rows if r and re.search(r"Entity Common Stock,? Shares Outstanding", r[0], re.I)]
    nums = 0
    for r in lab:
        nums += sum(1 for c in r[1:] if re.fullmatch(r"[\d,]+", c.replace(" ", "")) and c.strip())
    return nums


def filings(cik):
    p = SUB / f"{cik}.json"
    if not p.exists():
        return []
    return [f for f in json.load(open(p))["filings"] if f[1] in ("10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "10-QT") and f[2] >= "2009-04-01"]


def stage1_one(cik):
    fs = [f for f in filings(cik) if f[1] in ("10-K", "10-Q")]
    pick, last = [], None
    for f in reversed(fs):
        if last is None or (int(last[:4]) - int(f[2][:4])) >= 3:
            pick.append(f); last = f[2]
        if len(pick) >= 6:
            break
    for f in pick:
        if n_classes(get_r1(cik, f[0])["rows"]) > 1:
            return True
    return False


def main():
    mem = list(csv.DictReader(open(DERIVED / "membership.csv")))
    comps = {r["company"]: r for r in csv.DictReader(open(DERIVED / "companies.csv"))}
    regs = {}
    for r in mem:
        if r["company"] and r["quarter"] >= "2009Q4":
            for c in (comps.get(r["company"], {}).get("ciks") or r["cik"]).split(";"):
                if c:
                    regs[int(c)] = r["company"]
    from concurrent.futures import ThreadPoolExecutor
    multi = set()
    with ThreadPoolExecutor(6) as ex:   # 6 threads, each pausing 0.11 s after a request, stays under SEC's 10 requests/s
        for i, (cik, m) in enumerate(zip(sorted(regs), ex.map(stage1_one, sorted(regs)))):
            if m:
                multi.add(cik)
            if i % 50 == 0:
                print("stage1", i, len(regs), "multi", len(multi), flush=True)
    json.dump(sorted(multi), open(CACHE / "r1_multiclass_ciks.json", "w"))
    print("stage1 done, registrants with more than one class on a cover:", len(multi), flush=True)
    # Stage 2 only for companies with rows in data/sources/share_class_conversions.csv; other multi-class covers
    # (mostly combined filings that list each subsidiary registrant's shares) are not used by s05.
    from config import SOURCES
    convc = {r["company"] for r in csv.DictReader(open(SOURCES / "share_class_conversions.csv"))}
    multi = {c for c in multi if regs.get(c) in convc}
    print("stage2 registrants", len(multi), flush=True)
    with ThreadPoolExecutor(6) as ex:
        for j, cik in enumerate(sorted(multi)):
            list(ex.map(lambda f: get_r1(cik, f[0]), filings(cik)))
            print("stage2", j, len(multi), cik, regs.get(cik), flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()

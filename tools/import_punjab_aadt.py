"""Turn the Punjab C&W "Traffic Summary" PDFs into a CSV the website can use.

1. Download the PDF(s) yourself (free, public):  https://cnw.punjab.gov.pk  ->  search "Traffic Summary"
   e.g. "Traffic Summary 2025.pdf", "traffic-summary-book-2024.pdf" ... save them in data/pakistan/raw/
2. python tools/import_punjab_aadt.py data/pakistan/raw/*.pdf
   -> data/pakistan/punjab_aadt.csv   (one row per counting station per year)

What the tables contain: Annual Average Daily Traffic (both directions) per station, split by vehicle class.
They do NOT contain hourly counts. The importer CHECKS itself: for every row the 12 class columns must add up
to the printed "motorized total"; rows that fail are kept but flagged check_ok=False, and the pass rate is printed.
If the pass rate is low the column layout of that year's book differs - open an issue / send me a sample page."""
import csv, re, subprocess, sys
from pathlib import Path

CLASSES = ["motorcycle_rickshaw", "car_pickup", "minibus_wagon", "bus", "truck_2ax", "truck_3ax", "truck_4ax",
           "truck_5ax", "truck_6ax", "tractor", "tractor_trolley", "trailer"]
COLS = ["x0"] + CLASSES + ["motorized_total", "pcu"]            # 15 numbers on every station row
ROW = re.compile(r"^\s*(?:\d+\s+)?(\d{3}-\d{3})\s+(.+?)\s+((?:\d+\s+){14}\d+)\s*$")


def pdf_text(path):
    out = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True)
    if out.returncode == 0 and out.stdout.strip():
        return out.stdout
    import pdfplumber                                              # fallback: pip install pdfplumber
    with pdfplumber.open(path) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


def parse_text(text, year=""):
    rows = []
    for line in text.splitlines():
        m = ROW.match(line)
        if not m:
            continue
        nums = [int(x) for x in m.group(3).split()]
        d = dict(zip(COLS, nums))
        name = re.sub(r"\s+", " ", m.group(2)).strip()
        road, _, section = name.partition(" ")
        rows.append({"year": year, "station": m.group(1), "description": name, **d,
                     "check_ok": sum(nums[1:13]) == nums[13]})
    return rows


def main(paths):
    allrows = []
    for p in paths:
        year = (re.findall(r"20\d\d", Path(p).name) or [""])[-1]
        rows = parse_text(pdf_text(p), year)
        ok = sum(r["check_ok"] for r in rows)
        print(f"{Path(p).name}: {len(rows)} station rows, {ok} pass the sum check ({100 * ok / max(1, len(rows)):.0f}%)")
        allrows += rows
    if not allrows:
        sys.exit("no station rows found - is this the Punjab 'Traffic Summary' book?")
    out = Path(__file__).resolve().parents[1] / "data" / "pakistan" / "punjab_aadt.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(allrows[0])); w.writeheader(); w.writerows(allrows)
    print("wrote", out, len(allrows), "rows")


if __name__ == "__main__":
    main(sys.argv[1:] or sys.exit(__doc__))

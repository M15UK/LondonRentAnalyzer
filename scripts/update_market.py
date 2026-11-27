"""Daily market tracker: record median nightly prices per borough for each new snapshot.

Instead of scraping property websites, which their terms forbid, this job reads the
public Inside Airbnb download page (CC BY 4.0), finds the latest London snapshot and,
if it has not been recorded yet, stores each borough's median price. Run it once a
day, for example with cron:

    0 6 * * *  cd /path/to/london-rent-analyzer && .venv/bin/python scripts/update_market.py

To record a file you already have:  python scripts/update_market.py --file <listings.csv.gz> --date 2026-09-17
"""
import argparse
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from app.config import database_path  # noqa: E402
from app.database import Database  # noqa: E402
from rent_analyzer.features import parse_price  # noqa: E402

DOWNLOAD_PAGE = "https://insideairbnb.com/get-the-data/"
LONDON_LINK = re.compile(
    r"https://data\.insideairbnb\.com/united-kingdom/england/london/"
    r"(\d{4}-\d{2}-\d{2})/data/listings\.csv\.gz")
USER_AGENT = "london-rent-analyzer (university coursework; one request per day)"
TIMEOUT_SECONDS = 60


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS)


def latest_snapshot():
    """Return (date, url) of the newest London listings file on the download page."""
    with fetch(DOWNLOAD_PAGE) as response:
        page = response.read().decode("utf-8", errors="replace")
    found = {m.group(1): m.group(0) for m in LONDON_LINK.finditer(page)}
    if not found:
        raise RuntimeError("No London listings link found; the page layout may have changed")
    newest = max(found)
    return newest, found[newest]


def borough_medians(listings_file):
    listings = pd.read_csv(listings_file, usecols=["neighbourhood_cleansed", "price"],
                           low_memory=False)
    listings["price"] = listings["price"].map(parse_price)
    priced = listings.dropna(subset=["price"])
    # Medians ignore the few extreme prices that the model training removed
    summary = priced.groupby("neighbourhood_cleansed")["price"].agg(["median", "size"])
    return [{"borough": borough, "median_price": round(float(row["median"]), 2),
             "listings": int(row["size"])} for borough, row in summary.iterrows()]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--file", type=Path, help="use a local listings.csv.gz instead of downloading")
    parser.add_argument("--date", help="snapshot date for --file, as YYYY-MM-DD")
    args = parser.parse_args()
    if bool(args.file) != bool(args.date):
        parser.error("--file and --date must be used together")
    if args.date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
        parser.error("--date must look like 2026-09-17")

    db = Database(database_path())
    snapshot_date, url = (args.date, None) if args.file else latest_snapshot()
    if db.has_snapshot(snapshot_date):
        print(f"Snapshot {snapshot_date} is already recorded; nothing to do.")
        return

    if args.file:
        rows = borough_medians(args.file)
    else:
        with tempfile.NamedTemporaryFile(suffix=".csv.gz") as tmp:
            with fetch(url) as response:
                tmp.write(response.read())
            tmp.flush()
            rows = borough_medians(tmp.name)

    db.save_snapshot(snapshot_date, rows)
    print(f"Recorded {len(rows)} boroughs for snapshot {snapshot_date}.")


if __name__ == "__main__":
    main()

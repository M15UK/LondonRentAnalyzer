"""Tests for the daily market tracker (scripts/update_market.py), without any network access."""
import importlib.util
import io
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("update_market", ROOT / "scripts" / "update_market.py")
update_market = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(update_market)

from app.database import Database  # noqa: E402

LONDON = "https://data.insideairbnb.com/united-kingdom/england/london/{}/data/listings.csv.gz"
LISTINGS = (
    "neighbourhood_cleansed,price,name\n"
    "Camden,$100.00,a\n"
    "Camden,$300.00,b\n"
    "Camden,,c\n"
    'Sutton,"$1,200.00",d\n'
)


@pytest.fixture
def listings_file(tmp_path):
    path = tmp_path / "listings.csv"
    path.write_text(LISTINGS)
    return path


def run_script(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["update_market.py", *args])
    update_market.main()


def test_borough_medians_skip_missing_prices(listings_file):
    assert update_market.borough_medians(listings_file) == [
        {"borough": "Camden", "median_price": 200.0, "listings": 2},
        {"borough": "Sutton", "median_price": 1200.0, "listings": 1},
    ]


def test_latest_snapshot_picks_the_newest_london_file(monkeypatch):
    page = (f'<a href="{LONDON.format("2026-06-10")}">June</a>'
            f'<a href="{LONDON.format("2026-09-17")}">September</a>'
            '<a href="https://data.insideairbnb.com/france/paris/2026-10-01/data/listings.csv.gz">Paris</a>')
    monkeypatch.setattr(update_market, "fetch", lambda url: io.BytesIO(page.encode()))
    assert update_market.latest_snapshot() == ("2026-09-17", LONDON.format("2026-09-17"))


def test_latest_snapshot_fails_clearly_when_the_page_changes(monkeypatch):
    monkeypatch.setattr(update_market, "fetch", lambda url: io.BytesIO(b"<html></html>"))
    with pytest.raises(RuntimeError, match="No London listings link"):
        update_market.latest_snapshot()


def test_recording_the_same_snapshot_twice_saves_it_once(monkeypatch, tmp_path, listings_file, capsys):
    db_path = tmp_path / "app.db"
    monkeypatch.setenv("RENT_ANALYZER_DB", str(db_path))
    run_script(monkeypatch, "--file", str(listings_file), "--date", "2026-09-17")
    run_script(monkeypatch, "--file", str(listings_file), "--date", "2026-09-17")
    output = capsys.readouterr().out
    assert "Recorded 2 boroughs" in output
    assert "already recorded" in output
    assert Database(db_path).borough_history("Camden") == [
        {"snapshot_date": "2026-09-17", "median_price": 200.0, "listings": 2}]


@pytest.mark.parametrize("args", [
    ["--file", "listings.csv"],                           # the date is missing
    ["--file", "listings.csv", "--date", "17/09/2026"],   # the date is in the wrong format
])
def test_bad_arguments_are_refused(monkeypatch, args):
    with pytest.raises(SystemExit):
        run_script(monkeypatch, *args)

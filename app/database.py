"""SQLite storage for users, past analyses and the borough market history."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    input_json TEXT NOT NULL,
    current_price REAL NOT NULL,
    predicted_price REAL NOT NULL,
    verdict TEXT NOT NULL,
    fair_low REAL NOT NULL,
    fair_high REAL NOT NULL,
    difference_pct REAL NOT NULL,
    message TEXT NOT NULL,
    warnings_json TEXT NOT NULL,
    model_version TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS market_snapshots (
    snapshot_date TEXT NOT NULL,
    borough TEXT NOT NULL,
    median_price REAL NOT NULL,
    listings INTEGER NOT NULL,
    PRIMARY KEY (snapshot_date, borough)
);
"""


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # Users
    def create_user(self, username, password_hash, salt):
        with self.connect() as conn:
            cursor = conn.execute(
                "INSERT INTO users (username, password_hash, salt, created_at) VALUES (?, ?, ?, ?)",
                (username, password_hash, salt, now_iso()))
            return cursor.lastrowid

    def find_user(self, username):
        with self.connect() as conn:
            # Capital letters are ignored, so "Alice" and "alice" are the same account
            return conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE",
                                (username,)).fetchone()

    # Analyses
    def save_analysis(self, user_id, listing, verdict, model_version):
        with self.connect() as conn:
            cursor = conn.execute(
                """INSERT INTO analyses (user_id, created_at, input_json, current_price,
                   predicted_price, verdict, fair_low, fair_high, difference_pct, message,
                   warnings_json, model_version)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (user_id, now_iso(), json.dumps(listing), listing["current_price"],
                 verdict.predicted_price, verdict.verdict, verdict.fair_low, verdict.fair_high,
                 verdict.difference_pct, verdict.message, json.dumps(verdict.warnings),
                 model_version))
            return cursor.lastrowid

    def get_analysis(self, analysis_id, user_id):
        """Return the analysis only if it belongs to this user."""
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM analyses WHERE id = ? AND user_id = ?",
                               (analysis_id, user_id)).fetchone()
        return _analysis_dict(row) if row else None

    def list_analyses(self, user_id, limit=20):
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM analyses WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (user_id, limit)).fetchall()
        return [_analysis_dict(row) for row in rows]

    # Market history
    def has_snapshot(self, snapshot_date):
        with self.connect() as conn:
            return conn.execute("SELECT 1 FROM market_snapshots WHERE snapshot_date = ? LIMIT 1",
                                (snapshot_date,)).fetchone() is not None

    def save_snapshot(self, snapshot_date, rows):
        with self.connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO market_snapshots VALUES (?, ?, ?, ?)",
                [(snapshot_date, r["borough"], r["median_price"], r["listings"]) for r in rows])

    def borough_history(self, borough):
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT snapshot_date, median_price, listings FROM market_snapshots "
                "WHERE borough = ? ORDER BY snapshot_date", (borough,)).fetchall()
        return [dict(row) for row in rows]


def _analysis_dict(row):
    data = dict(row)
    data["input"] = json.loads(data.pop("input_json"))
    data["warnings"] = json.loads(data.pop("warnings_json"))
    data.pop("user_id", None)
    return data

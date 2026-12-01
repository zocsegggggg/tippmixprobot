import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
from pathlib import Path

from .domain import Match

SCHEMA = """
CREATE TABLE IF NOT EXISTS matches (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, league TEXT NOT NULL, season TEXT NOT NULL,
    day TEXT NOT NULL, home TEXT NOT NULL, away TEXT NOT NULL,
    home_goals INTEGER, away_goals INTEGER, kickoff TEXT
);
CREATE INDEX IF NOT EXISTS matches_day ON matches(day);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY, question TEXT NOT NULL, answer TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecasts (
    match_id TEXT NOT NULL REFERENCES matches(id), version TEXT NOT NULL,
    created_at TEXT NOT NULL, home TEXT NOT NULL, away TEXT NOT NULL,
    league TEXT NOT NULL, day TEXT NOT NULL, probabilities TEXT NOT NULL,
    PRIMARY KEY(match_id, version, created_at)
);
CREATE TABLE IF NOT EXISTS source_snapshots (
    key TEXT PRIMARY KEY, payload BLOB NOT NULL, etag TEXT, modified TEXT,
    checked_at TEXT NOT NULL
);
"""

SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS saved_slips (
    id INTEGER PRIMARY KEY,
    combination_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    demo INTEGER NOT NULL CHECK(demo IN (0, 1)),
    snapshot TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS saved_slips_created ON saved_slips(created_at DESC);
CREATE TABLE IF NOT EXISTS archive_checks (
    id INTEGER PRIMARY KEY,
    slip_id INTEGER NOT NULL REFERENCES saved_slips(id),
    created_at TEXT NOT NULL,
    snapshot TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS event_reviews (
    match_id TEXT PRIMARY KEY REFERENCES matches(id),
    snapshot TEXT NOT NULL
);
"""


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 1:
            self.backup(self.backup_path("before-v2"))
        with self.connection() as db:
            self.migrate(db)

    @staticmethod
    def migrate(db):
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version in (0, 1):
            script = (SCHEMA if version == 0 else "") + SCHEMA_V2
            db.executescript(
                "BEGIN IMMEDIATE;\n" + script + "\nPRAGMA user_version=2;\nCOMMIT;"
            )
        elif version != 2:
            raise ValueError(f"Ismeretlen adatbázisverzió ({version}).")

    def backup_path(self, purpose: str) -> Path:
        folder = self.path.parent.parent / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        return folder / f"fiai-{purpose}-{stamp}.sqlite3"

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            yield db

    def save_matches(self, matches: list[Match], snapshot=None, *, event_review=None):
        ids = {match.id for match in matches}
        if len(ids) != len(matches):
            raise ValueError("Az adatállomány ismétlődő mérkőzésazonosítót tartalmaz.")
        with self.connection() as db:
            db.executemany(
                """INSERT INTO matches VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET day=excluded.day, home=excluded.home,
                away=excluded.away, kickoff=excluded.kickoff,
                home_goals=excluded.home_goals, away_goals=excluded.away_goals""",
                [
                    (
                        m.id,
                        m.source,
                        m.league,
                        m.season,
                        m.day.isoformat(),
                        m.home,
                        m.away,
                        m.home_goals,
                        m.away_goals,
                        m.kickoff.isoformat() if m.kickoff else None,
                    )
                    for m in matches
                ],
            )
            if snapshot is not None:
                db.execute(
                    "INSERT OR REPLACE INTO source_snapshots VALUES (?, ?, ?, ?, ?)",
                    snapshot,
                )

            if event_review is not None:
                db.execute(
                    "INSERT OR REPLACE INTO event_reviews VALUES (?, ?)",
                    (
                        matches[0].id,
                        json.dumps(event_review, ensure_ascii=False, allow_nan=False),
                    ),
                )

    def event_review(self, match_id: str):
        with self.connection() as db:
            row = db.execute(
                "SELECT snapshot FROM event_reviews WHERE match_id=?", (match_id,)
            ).fetchone()
        return json.loads(row["snapshot"]) if row else None

    def matches(self, *, demo=False) -> list[Match]:
        with self.connection() as db:
            rows = db.execute(
                "SELECT * FROM matches WHERE (source = 'demo') = ? ORDER BY day, id",
                (int(demo),),
            ).fetchall()
        return [
            Match(
                row["id"],
                row["source"],
                row["league"],
                row["season"],
                date.fromisoformat(row["day"]),
                row["home"],
                row["away"],
                row["home_goals"],
                row["away_goals"],
                datetime.fromisoformat(row["kickoff"]) if row["kickoff"] else None,
            )
            for row in rows
        ]

    def snapshot(self, key: str):
        with self.connection() as db:
            return db.execute(
                "SELECT * FROM source_snapshots WHERE key=?", (key,)
            ).fetchone()

    def setting(self, key: str, default=None):
        with self.connection() as db:
            row = db.execute(
                "SELECT value FROM settings WHERE key=?", (key,)
            ).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key: str, value):
        with self.connection() as db:
            db.execute(
                "INSERT OR REPLACE INTO settings VALUES (?, ?)",
                (key, json.dumps(value)),
            )

    def remember(self, question: str, answer: str):
        with self.connection() as db:
            db.execute(
                "INSERT INTO messages(question, answer, created_at) VALUES (?, ?, ?)",
                (question, answer, datetime.now(timezone.utc).isoformat()),
            )

    def messages(self, limit=20):
        with self.connection() as db:
            return list(
                reversed(
                    db.execute(
                        "SELECT question, answer FROM messages ORDER BY id DESC LIMIT ?",
                        (limit,),
                    ).fetchall()
                )
            )

    def forget(self):
        with self.connection() as db:
            db.execute("DELETE FROM messages")

    def save_forecast(self, match: Match, version: str, probabilities: dict):
        now = datetime.now(timezone.utc)
        with self.connection() as db:
            db.execute(
                "INSERT INTO forecasts VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    match.id,
                    version,
                    now.isoformat(),
                    match.home,
                    match.away,
                    match.league,
                    match.day.isoformat(),
                    json.dumps(probabilities),
                ),
            )

    def forecast_results(self, *, demo=False):
        with self.connection() as db:
            return db.execute(
                """SELECT f.*, m.home_goals, m.away_goals FROM forecasts f
                   JOIN matches m ON m.id = f.match_id WHERE (m.source = 'demo') = ?
                   AND f.home = m.home AND f.away = m.away AND f.day = m.day
                   AND (m.kickoff IS NULL OR julianday(f.created_at) < julianday(m.kickoff))
                   ORDER BY f.created_at DESC""",
                (int(demo),),
            ).fetchall()

    def record_slip(self, snapshot: dict) -> int:
        with self.connection() as db:
            return db.execute(
                "INSERT INTO saved_slips(combination_id, created_at, demo, snapshot) VALUES (?, ?, ?, ?)",
                (
                    snapshot["id"],
                    snapshot["created_at"],
                    int(snapshot["demo"]),
                    json.dumps(snapshot, ensure_ascii=False, allow_nan=False),
                ),
            ).lastrowid

    def saved_slips(self):
        with self.connection() as db:
            return [
                (row["id"], json.loads(row["snapshot"]))
                for row in db.execute(
                    "SELECT id, snapshot FROM saved_slips ORDER BY created_at DESC, id DESC"
                )
            ]

    def record_slip_check(self, slip_id: int, snapshot: dict):
        with self.connection() as db:
            db.execute(
                "INSERT INTO archive_checks(slip_id, created_at, snapshot) VALUES (?, ?, ?)",
                (
                    slip_id,
                    snapshot["checked_at"],
                    json.dumps(snapshot, ensure_ascii=False),
                ),
            )

    def latest_slip_check(self, slip_id: int):
        with self.connection() as db:
            row = db.execute(
                "SELECT snapshot FROM archive_checks WHERE slip_id=? ORDER BY id DESC LIMIT 1",
                (slip_id,),
            ).fetchone()
        return json.loads(row["snapshot"]) if row else None

    def backup(self, destination: Path):
        with destination.open("xb"):
            pass
        try:
            with self.connection() as db, closing(sqlite3.connect(destination)) as copy:
                db.backup(copy)
                if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("A mentés integritás-ellenőrzése sikertelen.")
        except Exception:
            destination.unlink(missing_ok=True)
            raise

    def restore(self, source: Path):
        if source.resolve() == self.path.resolve():
            raise ValueError("Válassz különálló biztonsági mentést.")
        with closing(
            sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
        ) as backup:
            backup.execute("PRAGMA trusted_schema=OFF")
            version = backup.execute("PRAGMA user_version").fetchone()[0]
            if version not in (1, 2):
                raise ValueError("A mentés adatbázisverziója nem támogatott.")
            schema_query = (
                "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
            )
            with closing(sqlite3.connect(":memory:")) as expected:
                expected.executescript(SCHEMA + (SCHEMA_V2 if version == 2 else ""))
                if (
                    backup.execute(schema_query).fetchall()
                    != expected.execute(schema_query).fetchall()
                ):
                    raise ValueError(
                        "A mentés sémája eltér az alkalmazás adatbázisától."
                    )
            if backup.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or (
                backup.execute("PRAGMA foreign_key_check").fetchone() is not None
            ):
                raise ValueError("A mentés integritás-ellenőrzése sikertelen.")
            with closing(sqlite3.connect(":memory:")) as ready:
                backup.backup(ready)
                self.migrate(ready)
                self.backup(self.backup_path("restore"))
                with self.connection() as target:
                    ready.backup(target)

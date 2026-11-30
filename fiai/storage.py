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


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript(
                    "BEGIN IMMEDIATE;\n" + SCHEMA + "\nPRAGMA user_version=1;\nCOMMIT;"
                )
            elif version != 1:
                raise ValueError(f"Ismeretlen adatbázisverzió ({version}).")

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            yield db

    def save_matches(self, matches: list[Match], snapshot=None):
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
            if backup.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise ValueError("A mentés adatbázisverziója nem támogatott.")
            schema_query = (
                "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
            )
            with closing(sqlite3.connect(":memory:")) as expected:
                expected.executescript(SCHEMA)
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
            safety = self.path.parent.parent / "backups"
            safety.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
            self.backup(safety / f"fiai-restore-{stamp}.sqlite3")
            with self.connection() as target:
                backup.backup(target)

import json
import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from fiai.demo import demo_matches
from fiai.sources import csv_matches, openfootball_matches, sync_openfootball
from fiai.storage import Store

HEADER = "date,league,season,home,away,home_goals,away_goals,id,kickoff\n"
TODAY = date(2026, 11, 30)


def payload():
    return {
        "matches": [
            {
                "date": "2026-08-07",
                "team1": "Home FC",
                "team2": "Away FC",
                "score": [0, 0],
            },
            {
                "date": "2026-08-08",
                "team1": "Away FC",
                "team2": "Home FC",
                "score": {"ft": [3, 1], "ht": [0, 0]},
            },
            {
                "date": "2026-12-01",
                "team1": "New FC",
                "team2": "Away FC",
                "time": "17:00",
            },
        ]
    }


def test_csv_import_update_and_backup(tmp_path: Path):
    store = Store(tmp_path / "store.db")
    csv = tmp_path / "fixtures.csv"
    csv.write_text(
        HEADER + "2098-12-01,NB I,2098-99,Győr,Pécs,,,event-8,2098-12-01T20:00+01:00\n",
        encoding="utf-8",
    )
    rows = csv_matches(csv)
    store.save_matches(rows)
    store.save_matches(demo_matches())
    assert store.matches() == rows
    assert len(store.matches(demo=True)) == len(demo_matches())
    first_match = rows[0]
    store.save_forecast(first_match, "model-v1", {"1": 0.5, "X": 0.2, "2": 0.3})
    csv.write_text(
        HEADER
        + "2098-12-01,NB I,2098-99,Győr,Pécs,2,1,event-8,2098-12-01T20:00+01:00\n",
        encoding="utf-8",
    )
    updated = csv_matches(csv)
    store.save_matches(updated)
    assert updated[0].id == first_match.id
    assert store.forecast_results()[0]["home_goals"] == 2
    store.remember("Kérdés", "Válasz")
    assert tuple(store.messages()[0]) == ("Kérdés", "Válasz")
    store.forget()
    assert store.messages() == []
    backup = tmp_path / "backup.db"
    store.backup(backup)
    assert Store(backup).matches() == updated
    with pytest.raises(FileExistsError):
        store.backup(backup)


def test_csv_rejects_partial_score_and_missing_zone(tmp_path):
    file = tmp_path / "in.csv"
    file.write_text(HEADER + "2026-12-01,L,S,Home,Away,2,,e,\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mindkét"):
        csv_matches(file)
    file.write_text(
        HEADER + "2026-12-01,L,S,Home,Away,,,e,2026-12-01T12:00\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="időzóna"):
        csv_matches(file)


def test_storage_rejects_duplicates_atomically(tmp_path):
    store = Store(tmp_path / "store.db")
    match = demo_matches()[0]
    with pytest.raises(ValueError, match="ismétlődő"):
        store.save_matches([match, replace(match, home_goals=5)])
    assert not store.matches(demo=True)
    with sqlite3.connect(store.path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1


def test_openfootball_variants():
    rows = openfootball_matches(json.dumps(payload()).encode(), "en.1", "2026-27")
    assert [(m.home_goals, m.away_goals) for m in rows] == [
        (0, 0),
        (3, 1),
        (None, None),
    ]
    assert rows[-1].kickoff.isoformat() == "2026-12-01T17:00:00+00:00"


def test_sync_conditional_and_cache(tmp_path):
    store = Store(tmp_path / "store.db")
    requests = []

    def handle(request):
        requests.append(request)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if "if-none-match" in request.headers:
            assert request.headers["if-none-match"] == '"verified"'
            return httpx.Response(304)
        return httpx.Response(200, json=payload(), headers={"ETag": '"verified"'})

    transport = httpx.MockTransport(handle)
    sync_openfootball(store, "en.1", today=TODAY, transport=transport)
    assert len(store.matches()) == 6
    assert len(requests) == 3
    sync_openfootball(store, "en.1", today=TODAY, transport=transport)
    assert len(requests) == 4
    with store.connection() as db:
        checked = datetime.now(timezone.utc) - timedelta(hours=2)
        db.execute("UPDATE source_snapshots SET checked_at=?", (checked.isoformat(),))
    sync_openfootball(store, "en.1", today=TODAY, transport=transport)
    assert len(requests) == 7 and len(store.matches()) == 6


@pytest.mark.parametrize("status", [403, 429])
def test_source_stops_after_denial_or_rate_limit(tmp_path, status):
    store = Store(tmp_path / "store.db")
    requests = []

    def handle(request):
        requests.append(request.url.path)
        return httpx.Response(status, headers={"Retry-After": "300"})

    transport = httpx.MockTransport(handle)
    for _ in range(2):
        with pytest.raises(ValueError):
            sync_openfootball(store, "en.1", today=TODAY, transport=transport)
    assert requests == ["/robots.txt"]
    assert not store.matches()


def test_source_respects_robots(tmp_path):
    store = Store(tmp_path / "store.db")

    def handle(request):
        assert request.url.path == "/robots.txt"
        return httpx.Response(200, text="User-agent: *\nDisallow: /openfootball")

    with pytest.raises(ValueError, match="tiltja"):
        sync_openfootball(
            store, "en.1", today=TODAY, transport=httpx.MockTransport(handle)
        )


def test_restore_validates_schema_and_retains_previous_data(tmp_path):
    store = Store(tmp_path / "database" / "fiai.sqlite3")
    store.set_setting("test", "old")
    good = tmp_path / "good.sqlite3"
    store.backup(good)
    store.set_setting("test", "new")
    invalid = tmp_path / "bad.sqlite3"
    store.backup(invalid)
    with sqlite3.connect(invalid) as db:
        db.execute("CREATE TABLE unexpected (value TEXT)")
    with pytest.raises(ValueError, match="sémája"):
        store.restore(invalid)
    assert store.setting("test") == "new"
    store.restore(good)
    assert store.setting("test") == "old"
    (safety,) = (tmp_path / "backups").glob("fiai-restore-*")
    assert Store(safety).setting("test") == "new"

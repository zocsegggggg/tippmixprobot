from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from sqlite3 import connect
from threading import Event

import pytest

from fiai.archive import recheck, settlement
from fiai.demo import demo_matches
from fiai.domain import Leg
from fiai.evidence import Evidence, Registry
from fiai.generator import (
    Bounds,
    GeneratorSettings,
    OddsKind,
    Quote,
    generate,
    load_quotes,
)
from fiai.storage import SCHEMA, Store
from fiai.time_ranges import BUDAPEST, KickoffWindow, local_day
from fiai.verification import conflicting_ids


@pytest.fixture
def data():
    matches = demo_matches()
    return matches, matches[-3].kickoff - timedelta(hours=18)


def run(data, **options):
    matches, now = data
    return generate(matches, GeneratorSettings(max_risk=4, **options), as_of=now)


def test_horizon_boundaries_and_dst(data):
    matches, _ = data
    now = datetime(2026, 10, 24, 23, tzinfo=BUDAPEST)
    exact = now.astimezone(timezone.utc) + timedelta(hours=24)
    test = replace(matches[-1], kickoff=exact.astimezone(BUDAPEST))
    window = KickoffWindow(24)
    assert window.contains(test, now)
    assert not window.contains(replace(test, kickoff=exact + timedelta(seconds=1)), now)
    assert not window.contains(replace(test, kickoff=now), now)
    assert not window.contains(replace(test, kickoff=None), now)
    assert date_at_midnight(now).hour == 0
    assert local_day(replace(test, kickoff=date_at_midnight(now))) > now.date()
    spring = datetime(2026, 3, 28, 23, tzinfo=BUDAPEST)
    exact_spring = spring.astimezone(timezone.utc) + timedelta(hours=24)
    assert window.contains(replace(test, kickoff=exact_spring), spring)
    assert not window.contains(
        replace(test, kickoff=exact_spring + timedelta(seconds=1)), spring
    )


def date_at_midnight(now):
    return now + timedelta(hours=1)


def test_probability_odds_risk_and_limits(data):
    baseline = run(data, max_results=40)
    first = baseline.choices[0]
    assert len(first.events) == 2
    assert len({event.match.id for event in first.events}) == 2
    assert first.probability == pytest.approx(
        first.events[0].probability * first.events[1].probability
    )
    assert first.odds == pytest.approx(1 / first.probability)
    assert first.probability <= min(event.probability for event in first.events)
    filtered = run(data, total_odds=Bounds(first.odds - 0.0001, first.odds + 0.0001))
    found = next(result for result in filtered.choices if result.id == first.id)
    assert found.probability == first.probability
    strict = generate(data[0], GeneratorSettings(max_risk=0), as_of=data[1])
    assert all(leg.risk == 0 for leg in strict.choices)
    lookup = {row.id: row.probability for row in baseline.choices}
    assert all(
        lookup[row.id] == row.probability for row in strict.choices if row.id in lookup
    )
    assert not run(data, total_odds=Bounds(1, 1)).choices
    assert not run(data, leg_odds=Bounds(1, 1)).choices
    assert not run(data, total_odds=Bounds(100000)).choices
    assert not run(data, leg_odds=Bounds(100000)).choices
    assert not run(data, min_quality=100).choices
    assert not run(data, exclude_leagues=frozenset({"Bemutató liga"})).choices
    assert not run(data, include_leagues=frozenset({"Idegen liga"})).choices
    assert not run(data, require_local=True).choices
    with pytest.raises(ValueError):
        Bounds(4, 3)


def test_period_markets_counts_and_cancellation(data):
    scenario = run(
        data, window=KickoffWindow(24), min_legs=1, max_legs=2, markets=("1", "X")
    )
    assert scenario.choices
    assert all(len(item.events) == 1 for item in scenario.choices)
    assert all(
        e.market in {"1", "X"} and e.match.kickoff <= data[1] + timedelta(hours=24)
        for item in scenario.choices
        for e in item.events
    )
    report = run(data, min_legs=1, max_legs=3, markets=("1",))
    assert {len(item.events) for item in report.choices} == {1, 2, 3}
    event = Event()

    def cancel_progress(text):
        if "Kombinációk" in text:
            event.set()

    cancelled = generate(
        data[0],
        GeneratorSettings(),
        as_of=data[1],
        cancel=event,
        progress=cancel_progress,
    )
    assert cancelled.cancelled and not cancelled.choices


def test_second_time_check_and_conflicts(data):
    matches, now = data
    clock = iter((now, now + timedelta(hours=25))).__next__
    settings = GeneratorSettings(
        window=KickoffWindow(24), min_legs=1, max_legs=1, max_risk=4
    )
    assert not generate(matches, settings, clock=clock).choices
    target = matches[-3]
    alternate = replace(
        target,
        id="other-source",
        source="csv",
        kickoff=target.kickoff + timedelta(minutes=5),
    )
    assert {target.id, alternate.id} <= conflicting_ids(matches + [alternate])
    assert not run(
        (matches + [alternate], now), window=KickoffWindow(24), min_legs=1, max_legs=1
    ).choices


def test_imported_odds_no_fallback_and_rejects_stale(data, tmp_path):
    matches, now = data
    target = matches[-3]
    key = Leg(target.id, "1")
    settings = GeneratorSettings(
        min_legs=1, max_legs=1, max_risk=4, odds_kind=OddsKind.IMPORTED
    )
    assert not generate(matches, settings, as_of=now).choices
    assert not generate(
        matches,
        settings,
        as_of=now,
        quotes={
            key: Quote(2, now - timedelta(hours=25), target.kickoff),
        },
    ).choices
    assert not generate(
        matches,
        settings,
        as_of=now,
        quotes={
            key: Quote(2, now, target.kickoff - timedelta(minutes=5)),
        },
    ).choices
    content = tmp_path / "odds.csv"
    content.write_text(
        "match_id,market,odds,captured_at,kickoff\n"
        f'{target.id},1,"2,10",{now.isoformat()},{target.kickoff.isoformat()}\n',
        encoding="utf-8",
    )
    outputs = generate(
        matches, settings, as_of=now, quotes=load_quotes(content)
    ).choices
    assert len(outputs) == 1 and outputs[0].odds == 2.10
    assert outputs[0].local_status == "UNKNOWN"
    assert (
        outputs[0].snapshot(OddsKind.IMPORTED, False, now)["provider_status"]
        == "PROVIDER_VERIFICATION_DISABLED"
    )


def test_v1_migration_and_archive_original_is_preserved(data, tmp_path):
    path = tmp_path / "database" / "old.sqlite3"
    path.parent.mkdir()
    with closing(connect(path)) as db:
        db.executescript(
            SCHEMA
            + """
            PRAGMA user_version=1;
            INSERT INTO settings VALUES ('theme', '"light"');
            INSERT INTO messages VALUES (1, 'Régi kérdés', 'Régi válasz', '2026-01-01');
        """
        )
    store = Store(path)
    assert store.setting("theme") == "light"
    assert store.messages()[0]["answer"] == "Régi válasz"
    (backup,) = (tmp_path / "backups").glob("fiai-before-v2-*.sqlite3")
    with closing(connect(backup)) as original:
        assert original.execute("PRAGMA user_version").fetchone()[0] == 1
    matches, now = data
    candidate = run(data, min_legs=1, max_legs=1, markets=("1",)).choices[0]
    snapshot = candidate.snapshot(OddsKind.FAIR, False, now)
    match = candidate.events[0].match
    lookup = {match.id: replace(match, home_goals=0, away_goals=2)}
    key = store.record_slip(snapshot)
    assert settlement(snapshot, lookup) == "Sikertelen"
    lookup[match.id] = replace(match, kickoff=match.kickoff + timedelta(minutes=1))
    check = recheck(snapshot, lookup, None, now)
    store.record_slip_check(key, check)
    assert store.latest_slip_check(key)["local_status"] == "EXPIRED"
    assert store.saved_slips() == [(key, snapshot)]
    store.restore(backup)
    assert store.setting("theme") == "light" and store.saved_slips() == []


def test_evidence_disallows_invented_numbers_or_claims():
    registry = Registry(
        [
            Evidence("M1", "model", "Hazai: 29,0%.", "Poisson"),
            Evidence("D1", "missing", "Hiányzó kezdőcsapat.", "OpenFootball"),
        ]
    )
    report = registry.validate('{"facts":[],"model":["M1"],"context":[],"missing":[]}')
    assert "29,0%" in registry.render(report)
    assert "Hiányzó kezdőcsapat" in registry.render(report)
    with pytest.raises(ValueError):
        registry.validate('{"facts":[],"model":["M9"],"context":[],"missing":[]}')
    with pytest.raises(ValueError):
        registry.validate('{"facts":["M1"],"model":[],"context":[],"missing":[]}')
    with pytest.raises(ValueError):
        registry.validate(
            '{"facts":[],"model":["M1"],"context":[],"missing":[],"prediction":90}'
        )


def test_statsbomb_regulation_event_import(tmp_path):
    import json

    from fiai.statsbomb import import_review

    metadata_path, events_path = tmp_path / "matches.json", tmp_path / "123.json"
    team = {"id": 4}
    metadata_path.write_text(
        json.dumps(
            [
                {
                    "match_id": 123,
                    "match_date": "2022-12-18",
                    "home_team": {"home_team_id": 4, "home_team_name": "A"},
                    "away_team": {"away_team_id": 5, "away_team_name": "B"},
                    "competition": {"competition_name": "Teszt kupa"},
                    "season": {"season_name": "2022"},
                    "home_score": 2,
                    "away_score": 0,
                }
            ]
        )
    )
    events_path.write_text(
        json.dumps(
            [
                {"team": team, "period": 1, "type": {"name": "Half End"}},
                {"team": team, "period": 2, "type": {"name": "Half End"}},
                {"team": team, "period": 3, "type": {"name": "Half End"}},
                {
                    "team": team,
                    "period": 1,
                    "type": {"name": "Shot"},
                    "player": {"id": 10, "name": "A10"},
                    "shot": {"outcome": {"name": "Goal"}, "statsbomb_xg": 0.24},
                },
            ]
        )
    )
    match, review = import_review(metadata_path, events_path)
    assert match.finished and (match.home_goals, match.away_goals) == (1, 0)
    assert review["teams"][0]["xg"] == 0.24
    assert review["teams"][1]["xg"] is None
    store = Store(tmp_path / "data.sqlite3")
    store.save_matches([match], event_review=review)
    assert store.event_review(match.id) == review


def test_adaptive_monte_carlo_reproducibility(data):
    from fiai.analytics import forecast

    matches, now = data
    model = forecast(matches[-3], matches, as_of=now.date())
    runs, probabilities = model.simulate_adaptive(maximum=10000, target=0.008, seed=7)
    assert 4096 <= runs <= 10000
    assert (runs, probabilities) == model.simulate_adaptive(
        maximum=10000, target=0.008, seed=7
    )
    assert all(lo <= p <= hi for p, lo, hi in probabilities.values())

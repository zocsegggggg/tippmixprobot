import json
from datetime import date
from math import isfinite
from pathlib import Path

from .domain import Match, match_id
from .time_ranges import now_utc

ATTRIBUTION = "StatsBomb Open Data · helyileg importált történelmi eseményadat"
ROOT = "https://github.com/statsbomb/open-data"


def read_array(path: Path, limit: int):
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"Túl nagy JSON-fájl: {path.name}.")
    rows = json.loads(data)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("A StatsBomb JSON-nak rekordtömböt kell tartalmaznia.")
    return rows


def import_review(matches_path: Path, events_path: Path) -> tuple[Match, dict]:
    try:
        raw_id = int(events_path.stem)
    except ValueError as exc:
        raise ValueError(
            "Az eseményfájl neve a StatsBomb mérkőzésazonosítója legyen."
        ) from exc
    matches = read_array(matches_path, 8_000_000)
    selected = [row for row in matches if row.get("match_id") == raw_id]
    if len(selected) != 1:
        raise ValueError("Az eseményfájlhoz pontosan egy mérkőzésrekord szükséges.")
    row = selected[0]
    events = read_array(events_path, 24_000_000)
    if not events or len(events) > 25_000:
        raise ValueError("Érvénytelen eseményszám.")
    try:
        sides = ("home", "away")
        team_ids = [row[f"{side}_team"][f"{side}_team_id"] for side in sides]
        names = [row[f"{side}_team"][f"{side}_team_name"] for side in sides]
        team_data = {key: empty_team(name) for key, name in zip(team_ids, names)}
        regulation = [event for event in events if event["period"] in (1, 2)]
        if {
            event["period"]
            for event in regulation
            if event["type"]["name"] == "Half End"
        } != {1, 2}:
            raise ValueError("A két rendes játékidejű félidő eseményei szükségesek.")
        players = {}
        for event in regulation:
            key = event["team"]["id"]
            if key not in team_data:
                raise ValueError(
                    "Az eseményállomány csapatai eltérnek a mérkőzés adataitól."
                )
            team = team_data[key]
            event_name = event["type"]["name"]
            if event_name == "Starting XI":
                team["formation"] = str(event["tactics"]["formation"])
                team["starting"] = [
                    {
                        "name": item["player"]["name"],
                        "position": item["position"]["name"],
                    }
                    for item in event["tactics"]["lineup"]
                ]
            if event_name == "Own Goal For":
                team["goals"] += 1
            if event_name in {"Pass", "Shot"}:
                athlete = event["player"]
                player = players.setdefault(
                    athlete["id"], empty_team(athlete["name"]) | {"team": team["name"]}
                )
                record_event(event, event_name, team, player)
        for stats in list(team_data.values()) + list(players.values()):
            stats["xg"] = round(stats["xg"], 6) if stats["shot_xg_count"] else None
        match = Match(
            match_id("statsbomb", str(raw_id)),
            "statsbomb",
            row["competition"]["competition_name"],
            row["season"]["season_name"],
            date.fromisoformat(row["match_date"]),
            names[0],
            names[1],
            *(team_data[key]["goals"] for key in team_ids),
        )
        match_goals = (row["home_score"], row["away_score"])
        has_extra_periods = any(e["period"] in (3, 4) for e in events)
        if (
            not has_extra_periods
            and (match.home_goals, match.away_goals) != match_goals
        ):
            raise ValueError(
                "Az eseményfájl góljai eltérnek a mérkőzés végeredményétől."
            )
    except (AttributeError, KeyError, TypeError, IndexError) as exc:
        raise ValueError("A StatsBomb mérkőzés- vagy eseményrekord hiányos.") from exc
    return match, {
        "source": ATTRIBUTION,
        "url": ROOT,
        "source_id": raw_id,
        "imported_at": now_utc().isoformat(),
        "period": "Rendes játékidő, hosszabbítás és büntetőpárbaj nélkül",
        "event_count": len(regulation),
        "teams": list(team_data.values()),
        "players": sorted(players.values(), key=lambda p: (p["team"], p["name"])),
    }


def empty_team(name):
    return {
        "name": name,
        "shots": 0,
        "goals": 0,
        "on_target": 0,
        "xg": 0.0,
        "shot_xg_count": 0,
        "passes": 0,
        "passes_completed": 0,
        "starting": [],
        "formation": None,
    }


def record_event(event, event_name, team, player):
    if event_name == "Pass":
        for stats in (team, player):
            stats["passes"] += 1
            stats["passes_completed"] += "outcome" not in event["pass"]
        return
    shot = event["shot"]
    outcome = shot["outcome"]["name"]
    xg = shot.get("statsbomb_xg")
    if xg is not None and (
        type(xg) not in (int, float) or not isfinite(xg) or not 0 <= xg <= 1
    ):
        raise ValueError("Érvénytelen StatsBomb xG-érték.")
    for stats in (team, player):
        stats["shots"] += 1
        stats["goals"] += outcome == "Goal"
        stats["on_target"] += outcome in {"Goal", "Saved", "Saved to Post"}
        if xg is not None:
            stats["shot_xg_count"] += 1
            stats["xg"] += xg

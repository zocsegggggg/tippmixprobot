import csv
import io
import json
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.robotparser import RobotFileParser
from zoneinfo import ZoneInfo

import httpx

from .domain import Match, match_id
from .storage import Store

HOST = "https://raw.githubusercontent.com"
ROOT = f"{HOST}/openfootball/football.json/master"
USER_AGENT = "FootballIntelligenceAI/0.1"
MAX_BYTES = 8 * 1024 * 1024
LEAGUES = {
    "en.1": ("Premier League", "Europe/London"),
    "de.1": ("Bundesliga", "Europe/Berlin"),
    "es.1": ("La Liga", "Europe/Madrid"),
    "it.1": ("Serie A", "Europe/Rome"),
    "fr.1": ("Ligue 1", "Europe/Paris"),
}


def clean(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Szöveges mező szükséges.")
    return " ".join(unicodedata.normalize("NFC", value).split())


def csv_matches(path: Path) -> list[Match]:
    with path.open("rb") as file:
        raw = file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Az import maximális mérete 8 MiB.")
    with io.StringIO(raw.decode("utf-8-sig"), newline="") as text:
        rows = csv.DictReader(text)
        required = {
            "date",
            "league",
            "season",
            "home",
            "away",
            "home_goals",
            "away_goals",
        }
        if not rows.fieldnames or not required.issubset(rows.fieldnames):
            raise ValueError("Hiányzó CSV-oszlopok: " + ", ".join(sorted(required)))
        matches = []
        for row in rows:
            try:
                if None in row or any(row[key] is None for key in required):
                    raise ValueError("Az oszlopok száma eltér a fejlécétől.")
                day = date.fromisoformat(row["date"].strip())
                league, season, home, away = (
                    clean(row[k]) for k in ("league", "season", "home", "away")
                )
                goals = [row[k].strip() for k in ("home_goals", "away_goals")]
                kickoff = (
                    datetime.fromisoformat(row["kickoff"].strip())
                    if row.get("kickoff")
                    else None
                )
                original_id = clean(row.get("id") or "") or day.isoformat()
                matches.append(
                    Match(
                        match_id("csv", league, season, home, away, original_id),
                        "csv",
                        league,
                        season,
                        day,
                        home,
                        away,
                        *(int(goal) if goal else None for goal in goals),
                        kickoff,
                    )
                )
            except (ValueError, TypeError) as error:
                raise ValueError(f"CSV {rows.line_num}. sor: {error}") from error
    if not matches:
        raise ValueError("A CSV nem tartalmaz mérkőzést.")
    return matches


def openfootball_matches(payload: bytes, league: str, season: str) -> list[Match]:
    _, local_zone = LEAGUES[league]
    result = []
    rows = json.loads(payload)["matches"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("A forrás nem tartalmaz mérkőzéslistát.")
    for row in rows:
        day = date.fromisoformat(row["date"])
        home, away = clean(row["team1"]), clean(row["team2"])
        score = row.get("score")
        scores = score.get("ft") if isinstance(score, dict) else score
        if scores is None:
            scores = [None, None]
        if not isinstance(scores, list) or len(scores) != 2:
            raise ValueError("Az OpenFootball végeredmény formátuma érvénytelen.")
        kickoff = None
        if value := row.get("time"):
            if re.fullmatch(r"[0-9]{1,2}:[0-9]{2}", value):
                hour, minute = map(int, value.split(":"))
                kickoff = datetime(
                    day.year,
                    day.month,
                    day.day,
                    hour,
                    minute,
                    tzinfo=ZoneInfo(local_zone),
                )
        result.append(
            Match(
                match_id("openfootball", league, season, home, away),
                "openfootball",
                league,
                season,
                day,
                home,
                away,
                *scores,
                kickoff,
            )
        )
    return result


def seasons(today: date) -> tuple[str, str]:
    start = today.year if today.month >= 7 else today.year - 1
    return tuple(f"{year}-{(year + 1) % 100:02d}" for year in (start - 1, start))


def bounded_response(client: httpx.Client, url: str, headers=None):
    with client.stream("GET", url, headers=headers) as response:
        payload = bytearray()
        if response.status_code == 200:
            for chunk in response.iter_bytes(chunk_size=65536):
                payload.extend(chunk)
                if len(payload) > MAX_BYTES:
                    raise ValueError(
                        "Az online adatállomány meghaladja a méretkorlátot."
                    )
        return response.status_code, response.headers, bytes(payload)


def retry_delay(header: str | None, now: datetime) -> int:
    if header:
        try:
            return max(60, int(header))
        except ValueError:
            try:
                return max(
                    60, int((parsedate_to_datetime(header) - now).total_seconds())
                )
            except (TypeError, ValueError, OverflowError):
                pass
    return 3600


def sync_openfootball(
    store: Store, league: str, *, today=None, transport=None
) -> list[str]:
    if league not in LEAGUES:
        raise ValueError("Ismeretlen OpenFootball-bajnokság.")
    now = datetime.now(timezone.utc)
    if (
        blocked := store.setting("openfootball_blocked_until")
    ) and now < datetime.fromisoformat(blocked):
        raise ValueError(f"Az OpenFootball lekérése szünetel eddig: {blocked}.")
    if store.setting("openfootball_denied", False):
        raise ValueError(
            "A forrás hozzáférési tiltást jelzett. A lekérés fel van függesztve."
        )
    report = []
    with httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=12,
        follow_redirects=False,
        transport=transport,
    ) as client:
        status, headers, data = bounded_response(client, f"{HOST}/robots.txt")
        robots = RobotFileParser()
        if status == 200:
            robots.parse(data.decode("utf-8", errors="replace").splitlines())
        elif status != 404:
            suspend(store, status, headers, now)
            raise ValueError(f"A robots.txt ellenőrzése sikertelen (HTTP {status}).")
        delay = robots.crawl_delay(USER_AGENT) or 0
        request_rate = robots.request_rate(USER_AGENT)
        if request_rate and request_rate.requests:
            delay = max(delay, request_rate.seconds / request_rate.requests)
        if delay:
            raise ValueError(
                "A forrás egyedi lekérési ütemezést ír elő. Az automatikus lekérés szünetel."
            )
        for season in seasons(today or now.date()):
            key = f"{season}/{league}.json"
            url = f"{ROOT}/{key}"
            if not robots.can_fetch(USER_AGENT, url) and status == 200:
                raise ValueError("A robots.txt tiltja a hozzáférést.")
            cached = store.snapshot(key)
            conditional = {}
            if cached:
                if now - datetime.fromisoformat(cached["checked_at"]) < timedelta(
                    minutes=30
                ):
                    report.append(f"{season} · gyorsítótár")
                    continue
                for column, header in [
                    ("etag", "If-None-Match"),
                    ("modified", "If-Modified-Since"),
                ]:
                    if cached[column]:
                        conditional[header] = cached[column]
            code, response_headers, payload = bounded_response(client, url, conditional)
            if code == 404:
                report.append(f"{season} · nincs közzétett adatállomány")
                continue
            if code == 304 and cached:
                payload = cached["payload"]
            elif code != 200:
                suspend(store, code, response_headers, now)
                raise ValueError(f"OpenFootball HTTP {code} ({season}).")
            elif "json" not in response_headers.get("content-type", "").lower():
                # GitHub Raw commonly returns text/plain for JSON.
                if not payload.lstrip().startswith(b"{"):
                    store.set_setting("openfootball_denied", True)
                    raise ValueError(
                        "A forrás nem JSON-választ adott. A lekérés fel van függesztve."
                    )
            matches = openfootball_matches(payload, league, season)
            etag = response_headers.get("etag") or (
                cached["etag"] if code == 304 else None
            )
            modified = response_headers.get("last-modified") or (
                cached["modified"] if code == 304 else None
            )
            store.save_matches(matches, (key, payload, etag, modified, now.isoformat()))
            report.append(f"{season} · {len(matches)} mérkőzés")
    return report


def suspend(store: Store, code: int, headers, now: datetime):
    if code in (401, 403):
        store.set_setting("openfootball_denied", True)
    elif code == 429 or code >= 500:
        delay = min(3600 * 24 * 365, retry_delay(headers.get("retry-after"), now))
        store.set_setting(
            "openfootball_blocked_until", (now + timedelta(seconds=delay)).isoformat()
        )

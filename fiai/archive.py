from datetime import datetime

from .analytics import hits
from .domain import Leg, Match
from .generator import local_check
from .time_ranges import utc


def settlement(snapshot: dict, matches: dict[str, Match]) -> str:
    if snapshot["demo"]:
        return "Demó"
    pending = False
    lost = False
    for event in snapshot["events"]:
        match = matches.get(event["match_id"])
        if match is None or match.kickoff is None:
            return "Ellenőrizetlen"
        if utc(match.kickoff) != datetime.fromisoformat(event["kickoff"]):
            return "Időpont módosult"
        if not match.finished:
            pending = True
        elif not hits(event["market"], match.home_goals, match.away_goals):
            lost = True
    if lost:
        return "Sikertelen"
    return "Függőben" if pending else "Sikeres"


def recheck(snapshot, matches, rules, now):
    state = settlement(snapshot, matches)
    status, note = local_check(
        [Leg(event["match_id"], event["market"]) for event in snapshot["events"]],
        rules,
        now,
    )
    if state in {"Időpont módosult", "Ellenőrizetlen"}:
        status, note = (
            "EXPIRED",
            "A mentett mérkőzések adatai megváltoztak vagy hiányoznak.",
        )
    return {
        "checked_at": utc(now).isoformat(),
        "state": state,
        "local_status": status,
        "rule_version": rules.version if rules else None,
        "detail": note,
        "provider_status": "PROVIDER_VERIFICATION_DISABLED",
    }

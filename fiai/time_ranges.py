from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .domain import Match

BUDAPEST = ZoneInfo("Europe/Budapest")


def utc(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("Az időponthoz időzóna kell.")
    return value.astimezone(timezone.utc)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True, slots=True)
class KickoffWindow:
    hours: int = 72
    lead_minutes: int = 0
    earliest: datetime | None = None
    latest: datetime | None = None
    finish_by: datetime | None = None

    def bounds(self, now: datetime) -> tuple[datetime, datetime]:
        if not 1 <= self.hours <= 720 or self.lead_minutes < 0:
            raise ValueError("Az időhorizont 1–720 óra lehet.")
        now = utc(now)
        start = now + timedelta(minutes=self.lead_minutes)
        end = now + timedelta(hours=self.hours)
        if self.earliest is not None:
            start = max(start, utc(self.earliest))
        if self.latest is not None:
            end = min(end, utc(self.latest))
        if self.finish_by is not None:
            end = min(end, utc(self.finish_by) - timedelta(minutes=120))
        return start, end

    def contains(self, match: Match, now: datetime) -> bool:
        if match.finished or match.kickoff is None:
            return False
        start, end = self.bounds(now)
        kickoff = utc(match.kickoff)
        return start <= kickoff <= end and kickoff > utc(now)


def local_day(match: Match):
    return match.kickoff.astimezone(BUDAPEST).date() if match.kickoff else match.day

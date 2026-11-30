from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256


def match_id(*parts: str) -> str:
    return sha256("\x1f".join(parts).encode()).hexdigest()[:32]


@dataclass(frozen=True, slots=True)
class Match:
    id: str
    source: str
    league: str
    season: str
    day: date
    home: str
    away: str
    home_goals: int | None = None
    away_goals: int | None = None
    kickoff: datetime | None = None

    def __post_init__(self):
        for value in (
            self.id,
            self.source,
            self.league,
            self.season,
            self.home,
            self.away,
        ):
            if not value.strip() or len(value) > 200 or any(ord(c) < 32 for c in value):
                raise ValueError("Hiányzó vagy érvénytelen szöveges mező.")
        if self.home.casefold() == self.away.casefold():
            raise ValueError("A két csapatnak különböznie kell.")
        if (self.home_goals is None) != (self.away_goals is None):
            raise ValueError("Az eredményhez mindkét gólszám szükséges.")
        for goals in (self.home_goals, self.away_goals):
            if goals is not None and (type(goals) is not int or not 0 <= goals <= 99):
                raise ValueError(
                    "A gólszámnak 0 és 99 közötti egész számnak kell lennie."
                )
        if self.kickoff is not None and self.kickoff.utcoffset() is None:
            raise ValueError("A kezdéshez időzóna szükséges.")

    @property
    def finished(self) -> bool:
        return self.home_goals is not None


@dataclass(frozen=True, slots=True)
class Leg:
    match_id: str
    market: str

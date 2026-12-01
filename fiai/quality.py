from dataclasses import dataclass
from datetime import date

from .analytics import Forecast
from .domain import Match


@dataclass(frozen=True, slots=True)
class Quality:
    score: int
    sample: int
    age_days: int | None
    issues: tuple[str, ...]

    @property
    def label(self) -> str:
        return next(
            label
            for threshold, label in (
                (85, "Kiváló"),
                (70, "Jó"),
                (55, "Közepes"),
                (30, "Hiányos"),
                (0, "Nem értékelhető"),
            )
            if self.score >= threshold
        )


def assess(match: Match, model: Forecast, earlier: list[Match], as_of: date) -> Quality:
    teams = {match.home.casefold(), match.away.casefold()}
    relevant = [
        row for row in earlier if teams & {row.home.casefold(), row.away.casefold()}
    ]
    latest = max((row.day for row in relevant), default=None)
    age = (min(match.day, as_of) - latest).days if latest else None
    sample = min(model.home_sample, model.away_sample)
    sample_score = min(40, sample * 4)
    age_score = (
        25
        if age is not None and age <= 21
        else 15
        if age is not None and age <= 60
        else 0
    )
    issues = ["Keretadat és független forrásellenőrzés hiányzik."]
    if match.kickoff is None:
        issues.append("Pontos kezdési időpont hiányzik.")
    if not age_score:
        issues.append("Friss csapateredmény nem elérhető.")
    if sample < 8:
        issues.append("Kisebb hazai vagy idegenbeli minta.")
    # Current result feeds don't provide independent checks or detailed player coverage.
    score = sample_score + age_score + (15 if match.kickoff else 0)
    return Quality(score, sample, age, tuple(issues))

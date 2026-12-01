from dataclasses import dataclass
from datetime import date
from statistics import mean

from .analytics import Forecast, outcome, poisson
from .domain import Match


@dataclass(frozen=True, slots=True)
class TeamRun:
    opponent: str
    home: bool
    day: date
    goals_for: int
    goals_against: int
    match: Match

    @property
    def result(self):
        return {"1": "Győzelem", "X": "Döntetlen", "2": "Vereség"}[
            outcome(self.goals_for, self.goals_against)
        ]


def team_results(team: str, earlier: list[Match]) -> list[TeamRun]:
    result = []
    for row in sorted(earlier, key=lambda match: (match.day, match.id), reverse=True):
        if row.home.casefold() == team.casefold():
            result.append(
                TeamRun(row.away, True, row.day, row.home_goals, row.away_goals, row)
            )
        elif row.away.casefold() == team.casefold():
            result.append(
                TeamRun(row.home, False, row.day, row.away_goals, row.home_goals, row)
            )
    return result


def comparison(teams: list[list[TeamRun]], target: date):
    result = []

    def add_group(title, left, right):
        result.append((f"{title} · minta", str(len(left)), str(len(right))))
        for label, field in (
            ("lőtt gól / meccs", "goals_for"),
            ("kapott gól / meccs", "goals_against"),
        ):
            values = [
                f"{mean(getattr(row, field) for row in team):.2f}" if team else "—"
                for team in (left, right)
            ]
            result.append((f"{title} · {label}", *values))

    home, away = teams
    add_group("365 nap", home, away)
    add_group(
        "30 nap",
        *[[row for row in team if (target - row.day).days <= 30] for team in teams],
    )
    add_group(
        "Hazai / idegenbeli",
        [row for row in home if row.home],
        [row for row in away if not row.home],
    )
    result.append(
        (
            "Napok az utolsó meccs óta",
            *((target - team[0].day).days if team else "—" for team in teams),
        )
    )
    return result


def sensitivity(model: Forecast) -> list[tuple[str, float, float, float]]:
    scenarios = [
        ("Alapmodell", model.lambda_home, model.lambda_away),
        ("Hazai gólráta −10%", model.lambda_home * 0.9, model.lambda_away),
        ("Hazai gólráta +10%", model.lambda_home * 1.1, model.lambda_away),
        ("Vendég gólráta −10%", model.lambda_home, model.lambda_away * 0.9),
        ("Vendég gólráta +10%", model.lambda_home, model.lambda_away * 1.1),
    ]
    rows = []
    for name, hr, ar in scenarios:
        values = {key: 0.0 for key in ("1", "X", "2")}
        for h, hp in enumerate(poisson(hr)):
            for a, ap in enumerate(poisson(ar)):
                values[outcome(h, a)] += hp * ap
        rows.append((name, values["1"], values["X"], values["2"]))
    return rows

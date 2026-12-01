from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from math import exp, log
from random import Random
from statistics import mean

from .challengers import dixon_coles_trial, elo_1x2
from .domain import Match

VERSION = "poisson-venue-v1"
MARKETS = {
    "1": "Hazai győzelem",
    "X": "Döntetlen",
    "2": "Vendéggyőzelem",
    "1X": "Hazai vagy döntetlen",
    "X2": "Vendég vagy döntetlen",
    "12": "Bármelyik csapat nyer",
    "O1.5": "Több mint 1,5 gól",
    "U1.5": "Kevesebb mint 1,5 gól",
    "O2.5": "Több mint 2,5 gól",
    "U2.5": "Kevesebb mint 2,5 gól",
    "O3.5": "Több mint 3,5 gól",
    "U3.5": "Kevesebb mint 3,5 gól",
    "BTTS": "Mindkét csapat szerez gólt",
    "NO_BTTS": "Legalább az egyik csapat gól nélkül",
    "H-1.5": "Hazai hendikep −1,5",
    "A+1.5": "Vendég hendikep +1,5",
}


def outcome(home: int, away: int) -> str:
    return "1" if home > away else "2" if away > home else "X"


def hits(market: str, home: int, away: int) -> bool:
    if market not in MARKETS:
        raise ValueError("Ismeretlen piac.")
    if market in ("1", "X", "2", "1X", "X2", "12"):
        return outcome(home, away) in market
    if market == "BTTS":
        return home > 0 and away > 0
    if market == "NO_BTTS":
        return home == 0 or away == 0
    if market == "H-1.5":
        return home - away >= 2
    if market == "A+1.5":
        return home - away < 2
    line = float(market[1:])
    return home + away > line if market.startswith("O") else home + away < line


def poisson(rate: float) -> list[float]:
    values = [exp(-rate)]
    while len(values) < 12 or 1.0 - sum(values) > 1e-13:
        values.append(values[-1] * rate / len(values))
    norm = sum(values)
    return [p / norm for p in values]


@dataclass(frozen=True)
class Forecast:
    lambda_home: float
    lambda_away: float
    sample: int
    home_sample: int
    away_sample: int
    grid: tuple[tuple[int, int, float], ...]

    def probability(self, *markets: str) -> float:
        return sum(p for h, a, p in self.grid if all(hits(m, h, a) for m in markets))

    def probabilities(self) -> dict[str, float]:
        return {market: self.probability(market) for market in MARKETS}

    def simulate(self, runs=10000, seed=42) -> dict[str, tuple[float, float, float]]:
        if not 1000 <= runs <= 200000:
            raise ValueError("A szimuláció 1 000 és 200 000 közötti futást támogat.")
        rng = Random(seed)
        scores = rng.choices(
            [(h, a) for h, a, _ in self.grid],
            weights=[p for _, _, p in self.grid],
            k=runs,
        )
        frequencies = defaultdict(int)
        for score in scores:
            frequencies[score] += 1
        estimates = {}
        for market in MARKETS:
            p = sum(n for (h, a), n in frequencies.items() if hits(market, h, a)) / runs
            scale = 1 + 1.96**2 / runs
            center = (p + 1.96**2 / (2 * runs)) / scale
            radius = (
                1.96 * (p * (1 - p) / runs + 1.96**2 / (4 * runs**2)) ** 0.5 / scale
            )
            estimates[market] = p, max(0.0, center - radius), min(1.0, center + radius)
        return estimates

    def simulate_adaptive(self, *, seed=42, target=0.012, maximum=32768):
        if not 4096 <= maximum <= 200000 or not 0 < target < 0.5:
            raise ValueError("Érvénytelen adaptív szimulációs beállítás.")
        count = 4096
        while True:
            result = self.simulate(runs=count, seed=seed)
            if count == maximum or all(
                (hi - lo) / 2 <= target for _, lo, hi in result.values()
            ):
                return count, result
            count = min(maximum, count * 2)


def history(match: Match, matches: list[Match], *, as_of=None) -> list[Match]:
    start = match.day - timedelta(days=365)
    cutoff = min(match.day, as_of) if as_of is not None else match.day
    return [
        past
        for past in matches
        if past.finished
        and past.source == match.source
        and past.league == match.league
        and start <= past.day < cutoff
    ]


def forecast(match: Match, matches: list[Match], *, as_of=None) -> Forecast:
    past = history(match, matches, as_of=as_of)
    home = [m for m in past if m.home.casefold() == match.home.casefold()]
    away = [m for m in past if m.away.casefold() == match.away.casefold()]
    if len(past) < 24 or min(len(home), len(away)) < 4:
        raise ValueError(
            "Legalább 24 ligaeredmény és csapatonként 4 megfelelő helyszínű eredmény kell az előző évből."
        )
    avg_home = max(0.15, mean(m.home_goals for m in past))
    avg_away = max(0.15, mean(m.away_goals for m in past))

    def smooth(rows, field, prior):
        weighted = [
            (2 ** (-(match.day - m.day).days / 120), getattr(m, field)) for m in rows
        ]
        return (sum(w * goals for w, goals in weighted) + 5 * prior) / (
            sum(w for w, _ in weighted) + 5
        )

    h_rate = (
        smooth(home, "home_goals", avg_home)
        * smooth(away, "home_goals", avg_home)
        / avg_home
    )
    a_rate = (
        smooth(away, "away_goals", avg_away)
        * smooth(home, "away_goals", avg_away)
        / avg_away
    )
    h_rate, a_rate = [max(0.05, min(8.0, rate)) for rate in (h_rate, a_rate)]
    grid = tuple(
        (h, a, p * q)
        for h, p in enumerate(poisson(h_rate))
        for a, q in enumerate(poisson(a_rate))
    )
    return Forecast(h_rate, a_rate, len(past), len(home), len(away), grid)


def team_summary(
    target: Match, matches: list[Match], team: str, days=365, *, as_of=None
) -> dict:
    results = []
    for match in sorted(
        history(target, matches, as_of=as_of), key=lambda item: item.day, reverse=True
    ):
        if (target.day - match.day).days > days:
            continue
        if team.casefold() == match.home.casefold():
            results.append((match.home_goals, match.away_goals))
        elif team.casefold() == match.away.casefold():
            results.append((match.away_goals, match.home_goals))
    form = ["Gy" if a > b else "D" if a == b else "V" for a, b in results]
    return {
        "matches": len(results),
        "wins": form.count("Gy"),
        "draws": form.count("D"),
        "losses": form.count("V"),
        "goals_for": sum(a for a, _ in results),
        "goals_against": sum(b for _, b in results),
        "recent": " ".join(form[:5]),
    }


def backtest(
    matches: list[Match], *, limit=400, league=None, since=None, until=None
) -> dict:
    results = sorted(
        (
            m
            for m in matches
            if m.finished
            and (league is None or m.league == league)
            and (since is None or since <= m.day)
            and (until is None or m.day <= until)
        ),
        key=lambda m: m.day,
    )[-limit:]
    rows = []
    bins = [[] for _ in range(10)]
    baseline_losses = []
    elo_losses = []
    scores = []
    log_losses = []
    brier = []
    correct = 0
    for match in results:
        try:
            model = forecast(match, matches)
        except ValueError:
            continue
        observed = outcome(match.home_goals, match.away_goals)
        probabilities = {
            market: model.probability(market) for market in ("1", "X", "2")
        }
        baseline_rows = history(match, matches)
        baseline = 1 + sum(
            outcome(m.home_goals, m.away_goals) == observed for m in baseline_rows
        )
        baseline /= len(baseline_rows) + 3
        baseline_losses.append(-log(baseline))
        elo_losses.append(-log(elo_1x2(match, baseline_rows)[observed]))
        probability = next(
            (
                p
                for h, a, p in model.grid
                if (h, a) == (match.home_goals, match.away_goals)
            ),
            0.0,
        )
        scores.append(
            (
                match.day,
                match.home_goals,
                match.away_goals,
                probability,
                model.lambda_home,
                model.lambda_away,
            )
        )
        log_losses.append(-log(max(1e-15, probabilities[observed])))
        brier.append(
            sum((p - (market == observed)) ** 2 for market, p in probabilities.items())
        )
        predicted = max(probabilities, key=probabilities.get)
        correct += predicted == observed
        for market, probability in probabilities.items():
            bins[min(9, int(probability * 10))].append(
                (probability, int(market == observed))
            )
        rows.append((match.day, probabilities, observed))
    if not rows:
        raise ValueError("Nincs elegendő történelmi minta az időrendi visszateszthez.")
    return {
        "evaluated": len(rows),
        "skipped": len(results) - len(rows),
        "log_loss": mean(log_losses),
        "baseline_log_loss": mean(baseline_losses),
        "elo_log_loss": mean(elo_losses),
        "dixon_coles": dixon_coles_trial(scores),
        "brier": mean(brier),
        "accuracy": correct / len(rows),
        "calibration": calibration_trial(rows),
        "bins": [
            (i, len(items), mean(p for p, _ in items), mean(y for _, y in items))
            for i, items in enumerate(bins)
            if items
        ],
    }


def temperature_scale(
    probabilities: dict[str, float], temperature: float
) -> dict[str, float]:
    scaled = {key: value ** (1 / temperature) for key, value in probabilities.items()}
    total = sum(scaled.values())
    return {key: value / total for key, value in scaled.items()}


def calibration_trial(rows: list[tuple]) -> dict | None:
    if len(rows) < 80:
        return None
    cutoff = rows[len(rows) * 2 // 3][0]
    calibration = [row for row in rows if row[0] < cutoff]
    holdout = [row for row in rows if row[0] >= cutoff]
    if len(calibration) < 50 or len(holdout) < 25:
        return None

    def loss(dataset, temperature):
        return mean(
            -log(max(1e-15, temperature_scale(p, temperature)[observed]))
            for _, p, observed in dataset
        )

    candidates = (1.0, 0.75, 0.85, 0.95, 1.05, 1.15, 1.3, 1.5)
    fitted = min(candidates, key=lambda t: loss(calibration, t))
    return {
        "temperature": fitted,
        "calibration_count": len(calibration),
        "holdout_count": len(holdout),
        "holdout_start": cutoff.isoformat(),
        "raw_log_loss": loss(holdout, 1.0),
        "calibrated_log_loss": loss(holdout, fitted),
    }

from collections import defaultdict
from itertools import groupby
from math import log, sqrt
from statistics import mean

from .domain import Match


def elo_1x2(target: Match, earlier: list[Match]) -> dict[str, float]:
    """Use day-level updates to avoid dependence on an unknown kickoff order."""
    ratings = defaultdict(lambda: 1500.0)
    for _, day_matches in groupby(
        sorted(earlier, key=lambda row: row.day), key=lambda row: row.day
    ):
        changes = defaultdict(float)
        for match in day_matches:
            home, away = match.home.casefold(), match.away.casefold()
            actual = (
                1
                if match.home_goals > match.away_goals
                else 0.5
                if (match.home_goals == match.away_goals)
                else 0
            )
            expected = 1 / (1 + 10 ** ((ratings[away] - ratings[home] - 65) / 400))
            delta = 24 * (actual - expected)
            changes[home] += delta
            changes[away] -= delta
        for team, change in changes.items():
            ratings[team] += change

    home_strength = 10 ** (
        (ratings[target.home.casefold()] - ratings[target.away.casefold()] + 65) / 400
    )
    draw_rate = (4 + sum(m.home_goals == m.away_goals for m in earlier)) / (
        16 + len(earlier)
    )
    draw_strength = 2 * draw_rate / (1 - draw_rate) * sqrt(home_strength)
    total = home_strength + draw_strength + 1
    return {"1": home_strength / total, "X": draw_strength / total, "2": 1 / total}


def low_score_weight(
    home: int, away: int, home_rate: float, away_rate: float, rho: float
) -> float:
    if (home, away) == (0, 0):
        return 1 - home_rate * away_rate * rho
    if (home, away) == (0, 1):
        return 1 + home_rate * rho
    if (home, away) == (1, 0):
        return 1 + away_rate * rho
    if (home, away) == (1, 1):
        return 1 - rho
    return 1.0


def dixon_coles_trial(rows: list[tuple]) -> dict | None:
    """Tune the low-score adjustment on earlier scorelines, then measure exact-score log loss."""
    if len(rows) < 80:
        return None
    cutoff = rows[len(rows) * 2 // 3][0]
    fit = [row for row in rows if row[0] < cutoff]
    holdout = [row for row in rows if row[0] >= cutoff]
    if len(fit) < 50 or len(holdout) < 25:
        return None

    def safe_rho(home_rate, away_rate, rho):
        # Preserve positive probabilities even at the largest supported goal rates.
        return min(
            0.95 / (home_rate * away_rate), max(-0.95 / max(home_rate, away_rate), rho)
        )

    def loss(dataset, rho):
        scores = []
        for _, h, a, p, home_rate, away_rate in dataset:
            weight = low_score_weight(
                h, a, home_rate, away_rate, safe_rho(home_rate, away_rate, rho)
            )
            scores.append(-log(max(1e-15, p * weight)))
        return mean(scores)

    fitted = min(
        (0.0, -0.2, -0.15, -0.1, -0.05, 0.05, 0.1), key=lambda rho: loss(fit, rho)
    )
    return {
        "rho": fitted,
        "fit_count": len(fit),
        "holdout_count": len(holdout),
        "raw_log_loss": loss(holdout, 0.0),
        "adjusted_log_loss": loss(holdout, fitted),
    }

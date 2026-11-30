from dataclasses import dataclass
from enum import StrEnum
from math import isfinite, prod

from .analytics import MARKETS, Forecast
from .domain import Leg


class Compliance(StrEnum):
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    UNKNOWN = "UNKNOWN"
    EXPIRED = "EXPIRED"
    DISABLED = "DISABLED"


@dataclass(frozen=True)
class SlipResult:
    probability: float
    independence_assumed: bool
    compliance: Compliance = Compliance.UNKNOWN


def evaluate(legs: list[Leg], forecasts: dict[str, Forecast]) -> SlipResult:
    if not 1 <= len(legs) <= 12 or len(set(legs)) != len(legs):
        raise ValueError("1–12 különböző esemény szükséges.")
    groups = {}
    for leg in legs:
        groups.setdefault(leg.match_id, []).append(leg.market)
    return SlipResult(
        prod(
            forecasts[match_id].probability(*markets)
            for match_id, markets in groups.items()
        ),
        independence_assumed=len(groups) > 1,
    )


def probability_band(
    probability: float, *, calibrated: bool, split_nineties=False
) -> str | None:
    if not isfinite(probability) or not 0 <= probability <= 1:
        raise ValueError("A valószínűségnek 0 és 1 közé kell esnie.")
    if not calibrated:
        return None
    thresholds = (90, 80, 70, 60, 50) if split_nineties else (80, 70, 60, 50)
    return next(
        (f"{value}%+" for value in thresholds if probability >= value / 100), None
    )


def odds_statistics(odds: list[float]) -> tuple[float, list[float]]:
    if len(odds) < 2 or any(not isfinite(odd) or odd <= 1 for odd in odds):
        raise ValueError("Legalább két, 1-nél nagyobb decimális odds szükséges.")
    implied = [1 / odd for odd in odds]
    total = sum(implied)
    return total - 1, [p / total for p in implied]


def top_simulated_legs(forecasts: dict[str, Forecast], count: int) -> list[Leg]:
    if not 1 <= count <= 12:
        raise ValueError("Válassz 1–12 eseményt.")
    if len(forecasts) < count:
        raise ValueError(
            "Ehhez a kötésszámhoz nincs elég értékelhető közelgő mérkőzés."
        )
    candidates = []
    for match_id, model in forecasts.items():
        # Use one leg per match and exclude alternate descriptions of the same outcome.
        probabilities = {
            market: model.probability(market)
            for market in MARKETS
            if market not in ("H-1.5", "A+1.5")
        }
        market = max(probabilities, key=probabilities.get)
        candidates.append((probabilities[market], match_id, market))
    ranked = sorted(candidates, key=lambda row: (-row[0], row[1], row[2]))
    return [Leg(match_id, market) for _, match_id, market in ranked[:count]]

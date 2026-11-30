from datetime import datetime, timedelta, timezone
from itertools import permutations
from random import Random

from .domain import Match, match_id


def demo_matches() -> list[Match]:
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    first_day = now.date() - timedelta(days=120)
    teams = ["Duna FC", "Fenyves SC", "Holdfény SK", "Körös SE", "Réti AC", "Tölgy FC"]
    rng = Random(144)
    result = []
    for index, (home, away) in enumerate(list(permutations(teams, 2)) * 2):
        day = first_day + timedelta(days=index * 2)
        result.append(
            Match(
                match_id("demo", day.isoformat(), home, away),
                "demo",
                "Bemutató liga",
                "DEMO",
                day,
                home,
                away,
                rng.randrange(4),
                rng.randrange(4),
            )
        )
    for index, (home, away) in enumerate(zip(teams[::2], teams[1::2])):
        kickoff = now + timedelta(hours=18 + 24 * index)
        day = kickoff.date()
        result.append(
            Match(
                match_id("demo", day.isoformat(), home, away),
                "demo",
                "Bemutató liga",
                "DEMO",
                day,
                home,
                away,
                kickoff=kickoff,
            )
        )
    return result

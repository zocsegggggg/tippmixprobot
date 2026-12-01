from collections import defaultdict

from .domain import Match
from .time_ranges import utc


def fixture_key(match: Match):
    # Exact case-insensitive names only. Cross-provider aliases need an explicit mapping.
    return frozenset((match.home.casefold(), match.away.casefold())), match.day


def conflicting_ids(matches: list[Match]) -> set[str]:
    groups = defaultdict(list)
    for match in matches:
        groups[fixture_key(match)].append(match)
    conflicts = set()
    for rows in groups.values():
        if len(rows) <= 1:
            continue
        kicks = {utc(row.kickoff) for row in rows if row.kickoff}
        results = {
            (row.home.casefold(), row.home_goals, row.away_goals)
            if row.home.casefold() < row.away.casefold()
            else (row.away.casefold(), row.away_goals, row.home_goals)
            for row in rows
            if row.finished
        }
        orientations = {(row.home.casefold(), row.away.casefold()) for row in rows}
        if len(kicks) > 1 or len(results) > 1 or len(orientations) > 1:
            conflicts.update(row.id for row in rows)
    return conflicts

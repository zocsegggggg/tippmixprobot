import csv
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from hashlib import sha256
from io import StringIO
from math import isclose, isfinite
from pathlib import Path
from threading import Event

from .analytics import MARKETS, VERSION, forecast, history
from .compliance import ManualRules
from .domain import Leg, Match
from .quality import Quality, assess
from .slips import Compliance
from .time_ranges import BUDAPEST, KickoffWindow, now_utc, utc
from .verification import conflicting_ids, fixture_key

RISK_PROFILES = ("Nagyon alacsony", "Alacsony", "Közepes", "Magas", "Nagyon magas")
# Heuristic screen. The thresholds are not fitted to historical payout outcomes.
RISK_LIMITS = (0.25, 0.40, 0.58, 0.77, 1.0)
MAX_SEARCH_NODES = 80_000


class OddsKind(StrEnum):
    FAIR = "Matematikai fair odds"
    IMPORTED = "Importált odds"


@dataclass(frozen=True, slots=True)
class Quote:
    odds: float
    captured_at: datetime
    kickoff: datetime

    def __post_init__(self):
        if not isfinite(self.odds) or self.odds <= 1:
            raise ValueError("Az importált oddsnak 1-nél nagyobbnak kell lennie.")
        utc(self.captured_at)
        utc(self.kickoff)

    def usable(self, kickoff: datetime, now: datetime, max_age: int) -> bool:
        age = utc(now) - utc(self.captured_at)
        return utc(self.kickoff) == utc(kickoff) and timedelta() <= age <= timedelta(
            hours=max_age
        )


def load_quotes(path: Path) -> dict[Leg, Quote]:
    with path.open("rb") as file:
        raw = file.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Az oddsfájl legfeljebb 2 MB lehet.")
    rows = csv.DictReader(StringIO(raw.decode("utf-8-sig")), strict=True)
    required = {"match_id", "market", "odds", "captured_at", "kickoff"}
    if rows.fieldnames is None or not required <= set(rows.fieldnames):
        raise ValueError("Oszlopok: match_id, market, odds, captured_at, kickoff.")
    quotes = {}
    for row in rows:
        try:
            leg = Leg(row["match_id"].strip(), row["market"].strip())
            if not leg.match_id or leg.market not in MARKETS or leg in quotes:
                raise ValueError
            quotes[leg] = Quote(
                float(row["odds"].replace(",", ".")),
                datetime.fromisoformat(row["captured_at"]),
                datetime.fromisoformat(row["kickoff"]),
            )
        except (ValueError, AttributeError) as exc:
            raise ValueError(
                f"Érvénytelen vagy ismételt odds a(z) {rows.line_num}. sorban."
            ) from exc
    if not quotes:
        raise ValueError("A fájl nem tartalmaz oddsadatot.")
    return quotes


@dataclass(frozen=True, slots=True)
class Bounds:
    minimum: float = 1.0
    maximum: float | None = None

    def __post_init__(self):
        if not isfinite(self.minimum) or self.minimum < 1:
            raise ValueError("Az odds alsó határa legalább 1.")
        if self.maximum is not None and (
            not isfinite(self.maximum) or self.maximum < self.minimum
        ):
            raise ValueError("Az odds felső határa legalább az alsó határ legyen.")

    def contains(self, value: float) -> bool:
        return (value >= self.minimum or isclose(value, self.minimum)) and (
            self.maximum is None
            or value <= self.maximum
            or isclose(value, self.maximum)
        )


@dataclass(frozen=True, slots=True)
class GeneratorSettings:
    window: KickoffWindow = KickoffWindow()
    min_legs: int = 2
    max_legs: int = 2
    max_risk: int = 3
    total_odds: Bounds = Bounds()
    leg_odds: Bounds = Bounds()
    odds_kind: OddsKind = OddsKind.FAIR
    markets: tuple[str, ...] = tuple(MARKETS)
    include_leagues: frozenset[str] = frozenset()
    exclude_leagues: frozenset[str] = frozenset()
    min_quality: int = 0
    max_quote_age: int = 24
    max_results: int = 12
    order: str = "probability"
    require_local: bool = False

    def __post_init__(self):
        if not 1 <= self.min_legs <= self.max_legs <= 12:
            raise ValueError("A kötésszám 1 és 12 közé essen.")
        if not self.markets or any(m not in MARKETS for m in self.markets):
            raise ValueError("Válassz legalább egy támogatott piacot.")
        if (
            not 0 <= self.max_risk < len(RISK_PROFILES)
            or not 0 <= self.min_quality <= 100
        ):
            raise ValueError("Érvénytelen kockázati vagy adatminőségi határ.")
        if not 1 <= self.max_results <= 50 or not 1 <= self.max_quote_age <= 168:
            raise ValueError("Érvénytelen eredménykorlát vagy oddsfrissesség.")
        if self.order not in {"probability", "quality", "odds", "kickoff", "risk"}:
            raise ValueError("Ismeretlen rendezés.")


@dataclass(frozen=True, slots=True)
class Candidate:
    match: Match
    market: str
    probability: float
    odds: float
    quality: Quality
    quote_at: datetime | None = None

    @property
    def leg(self) -> Leg:
        return Leg(self.match.id, self.market)


@dataclass(frozen=True, slots=True)
class Combination:
    events: tuple[Candidate, ...]
    probability: float
    odds: float
    risk: int
    quality: int
    local_status: str
    rule_detail: str
    rule_version: str | None

    @property
    def id(self) -> str:
        key = "|".join(
            sorted(f"{event.match.id}:{event.market}" for event in self.events)
        )
        return sha256(key.encode()).hexdigest()[:10].upper()

    @property
    def first(self) -> datetime:
        return min(utc(event.match.kickoff) for event in self.events)

    def snapshot(self, odds_kind: OddsKind, demo: bool, now: datetime) -> dict:
        return {
            "id": self.id,
            "created_at": utc(now).isoformat(),
            "demo": demo,
            "model": VERSION,
            "probability": self.probability,
            "odds": self.odds,
            "odds_kind": str(odds_kind),
            "risk": self.risk,
            "quality": self.quality,
            "local_status": self.local_status,
            "rule_detail": self.rule_detail,
            "rule_version": self.rule_version,
            "provider_status": "PROVIDER_VERIFICATION_DISABLED",
            "events": [
                {
                    "match_id": e.match.id,
                    "home": e.match.home,
                    "away": e.match.away,
                    "league": e.match.league,
                    "source": e.match.source,
                    "market": e.market,
                    "kickoff": utc(e.match.kickoff).isoformat(),
                    "probability": e.probability,
                    "odds": e.odds,
                    "sample": e.quality.sample,
                    "quote_at": utc(e.quote_at).isoformat() if e.quote_at else None,
                }
                for e in self.events
            ],
        }


@dataclass(frozen=True, slots=True)
class Generation:
    choices: tuple[Combination, ...]
    scanned: int
    candidates: int
    examined: int
    skipped: Counter
    bounded: bool
    cancelled: bool


def local_check(
    legs: list[Leg], rules: ManualRules | None, now: datetime
) -> tuple[str, str]:
    if len(set(legs)) != len(legs):
        return "LOCAL_REJECTED", "Ismétlődő esemény."
    if rules is None:
        return "UNKNOWN", "Helyi szabályfájl nincs betöltve."
    status, note = rules.check(legs, now.astimezone(BUDAPEST).date())
    if status == Compliance.REJECTED:
        return "LOCAL_REJECTED", note
    if status == Compliance.EXPIRED:
        return "EXPIRED", note
    return "LOCAL_VALID", note


def risk_band(probability: float, weakest: float, quality: int, legs: int) -> int:
    score = (
        0.67 * (1 - probability)
        + 0.18 * (1 - weakest)
        + 0.1 * (1 - quality / 100)
        + 0.05 * (legs - 1) / 11
    )
    return next(i for i, limit in enumerate(RISK_LIMITS) if score <= limit)


def generate(
    matches: list[Match],
    settings: GeneratorSettings,
    *,
    as_of: datetime | None = None,
    clock: Callable[[], datetime] = now_utc,
    quotes: Mapping[Leg, Quote] | None = None,
    rules: ManualRules | None = None,
    cancel: Event | None = None,
    progress: Callable[[str], None] | None = None,
) -> Generation:
    anchor = utc(as_of) if as_of is not None else utc(clock())
    settings.window.bounds(anchor)
    quotes = quotes or {}
    cancel = cancel if cancel is not None else Event()
    progress = progress or (lambda _: None)
    skip = Counter()
    groups = {}
    invalid = conflicting_ids(matches)
    settled = {fixture_key(row) for row in matches if row.finished}
    scanned = 0
    progress("Mérkőzések és előzmények szűrése")
    as_of_day = anchor.astimezone(BUDAPEST).date()
    # Group histories once, keeping the model's source and league separation.
    pools = {}
    for row in matches:
        if row.finished and row.id not in invalid:
            pools.setdefault((row.source, row.league), []).append(row)
    for match in matches:
        if cancel.is_set():
            break
        if match.finished:
            continue
        scanned += 1
        if match.id in invalid:
            skip["Ellentmondó forrásadat"] += 1
            continue
        if fixture_key(match) in settled:
            skip["Másik forrás szerint már befejezett"] += 1
            continue
        if not settings.window.contains(match, anchor):
            skip["Időablakon kívüli vagy ismeretlen kezdés"] += 1
            continue
        if (
            settings.include_leagues
            and match.league not in settings.include_leagues
            or match.league in settings.exclude_leagues
        ):
            skip["Bajnokságszűrő"] += 1
            continue
        pool = pools.get((match.source, match.league), [])
        try:
            model = forecast(match, pool, as_of=as_of_day)
        except ValueError:
            skip["Kevés történelmi adat"] += 1
            continue
        quality = assess(match, model, history(match, pool, as_of=as_of_day), as_of_day)
        if quality.score < settings.min_quality:
            skip["Adatminőségi küszöb"] += 1
            continue
        events = []
        for market in dict.fromkeys(settings.markets):
            probability = model.probability(market)
            if not 0 < probability <= 1:
                continue
            quote = None
            if settings.odds_kind == OddsKind.FAIR:
                odds = 1 / probability
            else:
                quote = quotes.get(Leg(match.id, market))
                if quote is None or not quote.usable(
                    match.kickoff, anchor, settings.max_quote_age
                ):
                    skip["Hiányzó, elavult vagy módosult odds"] += 1
                    continue
                odds = quote.odds
            if settings.leg_odds.contains(odds):
                events.append(
                    Candidate(
                        match,
                        market,
                        probability,
                        odds,
                        quality,
                        quote.captured_at if quote else None,
                    )
                )
            else:
                skip["Eseményenkénti odds"] += 1
        if events:
            key = fixture_key(match)
            old = groups.get(key)
            if old is None or (
                events[0].quality.score,
                match.source == "openfootball",
            ) > (old[0].quality.score, old[0].match.source == "openfootball"):
                groups[key] = sorted(events, key=lambda e: (-e.probability, e.market))

    groups = list(groups.values())
    groups.sort(key=lambda group: (-group[0].probability, group[0].match.id))
    count = sum(map(len, groups))
    progress("Kombinációk és helyi szabályok vizsgálata")
    results = []
    examined = 0
    bounded = False
    nodes = 0
    seen = set()

    def ranking(item):
        first = {
            "probability": -item.probability,
            "quality": -item.quality,
            "odds": -item.odds,
            "kickoff": item.first,
            "risk": item.risk,
        }[settings.order]
        return first, -item.probability, item.id

    def search(offset, remaining, events, probability, odds, weakest, quality):
        nonlocal nodes, examined, bounded
        if cancel.is_set() or bounded:
            return
        nodes += 1
        if nodes >= MAX_SEARCH_NODES:
            bounded = True
            return
        if not remaining:
            examined += 1
            if not settings.total_odds.contains(odds):
                skip["Összesített odds"] += 1
                return
            risk = risk_band(probability, weakest, quality, len(events))
            if risk > settings.max_risk:
                skip["Kockázati határ"] += 1
                return
            status, note = local_check([event.leg for event in events], rules, anchor)
            if (
                status == "LOCAL_REJECTED"
                or settings.require_local
                and status != "LOCAL_VALID"
            ):
                skip["Helyi szabályellenőrzés"] += 1
                return
            result = Combination(
                events,
                probability,
                odds,
                risk,
                quality,
                status,
                note,
                rules.version if rules else None,
            )
            if result.id not in seen:
                seen.add(result.id)
                results.append(result)
                results.sort(key=ranking)
                del results[settings.max_results :]
            return

        for index in range(offset, len(groups) - remaining + 1):
            for event in groups[index]:
                if cancel.is_set() or bounded:
                    return
                new_odds = odds * event.odds
                if not isfinite(new_odds):
                    skip["Nem értékelhető összesített odds"] += 1
                    continue
                maximum = settings.total_odds.maximum
                if (
                    maximum is not None
                    and new_odds > maximum
                    and not isclose(new_odds, maximum)
                ):
                    skip["Összesített odds felső határa"] += 1
                    continue
                search(
                    index + 1,
                    remaining - 1,
                    events + (event,),
                    probability * event.probability,
                    new_odds,
                    min(weakest, event.probability),
                    min(quality, event.quality.score),
                )

    for size in range(settings.min_legs, settings.max_legs + 1):
        search(0, size, (), 1.0, 1.0, 1.0, 100)
    progress("Időkorlát és adatok újbóli ellenőrzése")
    finish = anchor if as_of is not None else utc(clock())
    accepted = []
    for result in results:
        if all(
            settings.window.contains(e.match, anchor)
            and e.match.kickoff > finish
            and settings.window.contains(e.match, finish)
            and (
                settings.odds_kind != OddsKind.IMPORTED
                or quotes[e.leg].usable(e.match.kickoff, finish, settings.max_quote_age)
            )
            for e in result.events
        ):
            accepted.append(result)
        else:
            skip["Generálás közben lejárt időkorlát"] += 1
    cancelled = cancel.is_set()
    return Generation(
        tuple(accepted) if not cancelled else (),
        scanned,
        count,
        examined,
        skip,
        bounded,
        cancelled,
    )

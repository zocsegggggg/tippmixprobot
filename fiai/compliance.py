import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from .analytics import MARKETS
from .domain import Leg
from .slips import Compliance

SERVICES = ("Tippmix", "TippmixPRO")
OFFICIAL_HOSTS = {
    "tippmix.hu",
    "www.tippmix.hu",
    "tippmixpro.hu",
    "www.tippmixpro.hu",
    "szerencsejatek.hu",
    "www.szerencsejatek.hu",
    "bet.szerencsejatek.hu",
}
MAX_RULE_BYTES = 256 * 1024


@dataclass(frozen=True)
class ManualRules:
    service: str
    version: str
    source: str
    rule_id: str
    reviewed: date
    start: date
    end: date
    minimum: int
    maximum: int
    allow_same_match: bool
    forbidden_pairs: tuple[frozenset[str], ...]

    @classmethod
    def parse(cls, raw):
        try:
            service = raw["service"]
            reviewed, start, end = (
                date.fromisoformat(raw[key])
                for key in ("reviewed", "valid_from", "valid_until")
            )
            version, rule_id, source = (
                raw[key].strip() for key in ("version", "rule_id", "source")
            )
            link = urlsplit(source)
            if service not in SERVICES or not version or not rule_id:
                raise ValueError(
                    "Érvénytelen szolgáltatás, verzió vagy szabályazonosító."
                )
            if (
                link.scheme != "https"
                or link.hostname not in OFFICIAL_HOSTS
                or link.username
                or link.password
                or link.port not in (None, 443)
            ):
                raise ValueError(
                    "A hivatkozásnak hivatalos HTTPS-oldalra kell mutatnia."
                )
            if start > end:
                raise ValueError("Érvénytelen érvényességi időszak.")
            minimum, maximum, same = (
                raw["min_legs"],
                raw["max_legs"],
                raw["allow_same_match"],
            )
            if (
                type(minimum) is not int
                or type(maximum) is not int
                or not 1 <= minimum <= maximum <= 12
                or type(same) is not bool
            ):
                raise ValueError(
                    "Érvénytelen kötésszám vagy azonos meccsre vonatkozó jelző."
                )
            rows = raw.get("forbidden_pairs", [])
            if (
                not isinstance(rows, list)
                or len(rows) > 200
                or any(
                    not isinstance(p, list)
                    or len(p) != 2
                    or not all(m in MARKETS for m in p)
                    for p in rows
                )
            ):
                raise ValueError("A tiltott párokhoz két érvényes piackód kell.")
            return cls(
                service,
                version,
                source,
                rule_id,
                reviewed,
                start,
                end,
                minimum,
                maximum,
                same,
                tuple(frozenset(pair) for pair in rows),
            )
        except (KeyError, TypeError, AttributeError) as error:
            raise ValueError("A szabályfájl szerkezete érvénytelen.") from error

    def check(self, legs: list[Leg], today: date) -> tuple[Compliance, str]:
        if today < self.reviewed or not self.start <= today <= self.end:
            return Compliance.EXPIRED, f"{self.rule_id} · dátum szerint inaktív."
        if not self.minimum <= len(legs) <= self.maximum:
            return (
                Compliance.REJECTED,
                f"{self.rule_id} · kötésszám: {self.minimum}–{self.maximum}.",
            )
        for index, leg in enumerate(legs):
            for other in legs[index + 1 :]:
                if not self.allow_same_match and leg.match_id == other.match_id:
                    return (
                        Compliance.REJECTED,
                        f"{self.rule_id} · azonos mérkőzés szerepel többször.",
                    )
                if frozenset((leg.market, other.market)) in self.forbidden_pairs:
                    return Compliance.REJECTED, f"{self.rule_id} · tiltott piaci pár."
        return (
            Compliance.UNKNOWN,
            f"{self.rule_id} · az importált korlátozások teljesülnek.",
        )


def read_rules(path: Path):
    with path.open("rb") as file:
        raw = file.read(MAX_RULE_BYTES + 1)
    if len(raw) > MAX_RULE_BYTES:
        raise ValueError("A szabályfájl maximális mérete 256 KiB.")
    value = json.loads(raw.decode("utf-8-sig"))
    ManualRules.parse(value)
    return value

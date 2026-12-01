import json
from dataclasses import asdict, dataclass
from datetime import date

from .analytics import VERSION
from .config import RESOURCES
from .domain import Match
from .sources import ROOT

SECTIONS = (
    ("facts", "Ellenőrizhető adatok"),
    ("model", "Modellszámítás"),
    ("context", "Értelmezés és ellenérvek"),
    ("missing", "Hiányzó adatok és bizonytalanság"),
)
REPORT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [key for key, _title in SECTIONS],
    "properties": {
        key: {"type": "array", "items": {"type": "string"}, "maxItems": 6}
        for key, _title in SECTIONS
    },
}


@dataclass(frozen=True, slots=True)
class Evidence:
    id: str
    section: str
    text: str
    source: str
    match_id: str | None = None
    url: str | None = None
    collected_at: str | None = None
    published_at: str | None = None
    teams: tuple[str, ...] = ()
    event_day: str | None = None
    quality: str | None = None
    status: str = "forrás szerint"


class Registry:
    def __init__(self, evidence):
        self.items = {item.id: item for item in evidence}
        if len(self.items) != len(evidence):
            raise ValueError("Ismételt bizonyítékazonosító.")

    def context(self, mode, detail):
        return json.dumps(
            {
                "adatnezet": mode,
                "reszletesseg": detail,
                "bizonyitekok": [
                    {
                        "id": item.id,
                        "section": item.section,
                        "text": item.text,
                        "source": item.source,
                    }
                    for item in self.items.values()
                ],
            },
            ensure_ascii=False,
        )

    def validate(self, raw):
        if len(raw) > 8000:
            raise ValueError("Túl hosszú AI-válasz.")
        value = json.loads(raw)
        if not isinstance(value, dict) or set(value) != {key for key, _ in SECTIONS}:
            raise ValueError("Az AI-válasz sémája érvénytelen.")
        for section, _ in SECTIONS:
            refs = value[section]
            if not isinstance(refs, list) or len(refs) > 6:
                raise ValueError("Érvénytelen bizonyítéklista.")
            if any(
                not isinstance(ref, str)
                or ref not in self.items
                or self.items[ref].section != section
                for ref in refs
            ):
                raise ValueError("Ismeretlen vagy téves kategóriájú bizonyíték.")
        if not any(value.values()):
            raise ValueError("Az AI nem választott bizonyítékot.")
        return value

    def render(self, selection=None):
        output = []
        for key, title in SECTIONS:
            ids = (
                selection[key]
                if selection is not None
                else [item.id for item in self.items.values() if item.section == key]
            )
            if key == "missing":
                ids = [
                    *ids,
                    *(item.id for item in self.items.values() if item.section == key),
                ]
            ids = tuple(dict.fromkeys(ids))
            if ids:
                output.append(title)
                for ref in ids:
                    item = self.items[ref]
                    lines = [f"• {item.text} [{ref}]", f"  Forrás: {item.source}"]
                    if item.url:
                        lines.append(f"  {item.url}")
                    if item.collected_at:
                        lines.append(f"  Begyűjtés ellenőrzése: {item.collected_at}")
                    output.extend(lines)
                output.append("")
        return "\n".join(output).strip()

    def records(self):
        return [asdict(item) for item in self.items.values()]


def knowledge(question: str):
    words = set(question.casefold().split())
    raw = (RESOURCES / "knowledge_hu.md").read_text(encoding="utf-8").split("\n## ")[1:]
    notes = []
    for index, chunk in enumerate(raw, 1):
        title, _, text = chunk.partition("\n")
        notes.append(
            Evidence(
                f"K{index}",
                "context",
                f"{title}. {text.strip()}",
                "FIAI helyi szakmai tudásbázis",
                status="szerkesztett jegyzet",
            )
        )
    return sorted(
        notes,
        key=lambda note: len(words & set(note.text.casefold().split())),
        reverse=True,
    )[:3]


def match_registry(
    match: Match | None,
    model,
    teams,
    quality,
    snapshot,
    question: str,
    cutoff: date,
    event_review=None,
):
    entries = []
    if match is None:
        entries.append(
            Evidence("D1", "missing", "Nincs kijelölt mérkőzés.", "Alkalmazás")
        )
        return Registry(entries + knowledge(question))
    url = (
        f"{ROOT}/{match.season}/{match.league}.json"
        if match.source == "openfootball"
        else None
    )
    source = {
        "openfootball": "OpenFootball",
        "csv": "Helyi CSV-import",
        "demo": "FIAI demó · szintetikus adatok",
    }.get(match.source, match.source)
    common = {
        "match_id": match.id,
        "collected_at": snapshot["checked_at"] if snapshot else None,
        "teams": (match.home, match.away),
        "event_day": match.day.isoformat(),
    }
    entries.append(
        Evidence(
            "F1",
            "facts",
            f"{match.home} – {match.away} · {match.league} · {match.day}.",
            source,
            url=url,
            **common,
        )
    )
    for side, (name, rows) in enumerate(zip((match.home, match.away), teams), 1):
        for index, row in enumerate(rows[:2], 1):
            historical = row.match
            link = (
                f"{ROOT}/{historical.season}/{historical.league}.json"
                if historical.source == "openfootball"
                else None
            )
            entries.append(
                Evidence(
                    f"F{side}{index}",
                    "facts",
                    f"{name} – {row.opponent}: {row.goals_for}–{row.goals_against} ({row.day}).",
                    source,
                    match_id=historical.id,
                    url=link,
                    teams=(historical.home, historical.away),
                    event_day=historical.day.isoformat(),
                )
            )
    if model is not None:
        values = " · ".join(
            f"{label} {model.probability(key):.1%}"
            for label, key in (("Hazai", "1"), ("Döntetlen", "X"), ("Vendég", "2"))
        )
        entries.extend(
            (
                Evidence(
                    "M1",
                    "model",
                    values + f" · {model.sample} ligameccs. Nyers modellbecslés.",
                    VERSION,
                    quality=quality.label,
                    status="számított érték",
                    **common,
                ),
                Evidence(
                    "M2",
                    "model",
                    f"Becsült gólráta: {model.lambda_home:.2f} – {model.lambda_away:.2f}.",
                    VERSION,
                    quality=quality.label,
                    status="számított érték",
                    **common,
                ),
            )
        )
        for index, issue in enumerate(quality.issues, 1):
            entries.append(
                Evidence(f"D{index}", "missing", issue, "FIAI adatminőség", **common)
            )
    else:
        entries.append(
            Evidence(
                "D1",
                "missing",
                "Nincs elegendő adat a helyszínspecifikus modellhez.",
                "FIAI adatminőség",
                **common,
            )
        )
    if event_review:
        for index, team in enumerate(event_review["teams"], 1):
            coverage = f"{team['shot_xg_count']}/{team['shots']} lövés"
            xg = "hiányzik" if team["xg"] is None else f"{team['xg']:.2f} ({coverage})"
            entries.append(
                Evidence(
                    f"S{index}",
                    "facts",
                    f"{team['name']}: {team['shots']} lövés, {team['passes_completed']} sikeres passz, xG {xg}.",
                    event_review["source"],
                    match_id=match.id,
                    url=event_review["url"],
                    collected_at=event_review["imported_at"],
                    event_day=match.day.isoformat(),
                    teams=(team["name"],),
                )
            )
        entries.append(
            Evidence(
                "D0",
                "missing",
                "A történelmi eseményfájl nem ad aktuális sérülési vagy keretadatokat.",
                event_review["source"],
                match_id=match.id,
            )
        )
        return Registry(entries + knowledge(question))
    entries.append(
        Evidence(
            "D0",
            "missing",
            f"A minta időhatára: {min(match.day, cutoff)}. "
            "A várható kezdőcsapat, sérülések és taktikai eseményadatok hiányoznak.",
            source,
            url=url,
            **common,
        )
    )
    return Registry(entries + knowledge(question))

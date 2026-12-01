import csv
from datetime import datetime, timezone

from PySide6.QtWidgets import (
    QFileDialog,
    QCheckBox,
    QHBoxLayout,
    QPushButton,
    QTabWidget,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..analytics import MARKETS, VERSION, forecast, history, team_summary
from ..evidence import match_registry
from ..match_report import comparison, sensitivity, team_results
from ..quality import assess
from ..sources import LEAGUES
from ..time_ranges import BUDAPEST, now_utc
from ..verification import conflicting_ids
from .widgets import display_time, label, table


class AnalysisPage(QWidget):
    def __init__(self, store, submit, add_leg):
        super().__init__()
        self.store = store
        self.submit = submit
        self.add_leg = add_leg
        self.target = None
        self.result = None
        self.matches = []
        self.advanced = False
        self.teams = ([], [])
        self.quality = None
        self.snapshot = None
        self.event_review = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.title = label("Mérkőzéselemzés", "pageTitle")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        self.note = label("Nyiss meg egy mérkőzést az elemzéshez.", "muted")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.summary = label("", "muted")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        metrics = QHBoxLayout()
        self.cards = []
        for title in ("Hazai győzelem", "Döntetlen", "Vendéggyőzelem"):
            column = QVBoxLayout()
            column.addWidget(label(title, "muted"))
            value = label("—", "metric")
            column.addWidget(value)
            self.cards.append(value)
            metrics.addLayout(column, 1)
        layout.addLayout(metrics)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.view, self.model = table(
            ("Piac", "Becsült esély", "Monte Carlo (95%-os MC-intervallum)")
        )
        self.view.setColumnWidth(1, 120)
        self.view.setColumnWidth(2, 270)
        self.tabs.addTab(self.view, "Előrejelzés")
        teams, self.team_table = table(("Mutató", "Hazai", "Vendég"))
        self.tabs.addTab(teams, "Csapatok")
        recent, self.form_table = table(
            ("Csapat · Ellenfél", "Időpont", "Gólok", "Eredmény")
        )
        recent.setColumnWidth(1, 112)
        recent.setColumnWidth(3, 104)
        self.tabs.addTab(recent, "Korábbi forma")
        self.sources = QPlainTextEdit()
        self.sources.setReadOnly(True)
        self.tabs.addTab(self.sources, "Források")
        self.players_view, self.player_model = table(
            ("Játékos", "Csapat", "Lövés", "xG", "Passz")
        )
        self.tabs.addTab(self.players_view, "Játékosok")
        self.lineups_view, self.lineup_model = table(
            ("Játékos", "Csapat", "Szerepkör", "Felállás")
        )
        self.tabs.addTab(self.lineups_view, "Kezdőcsapatok")
        self.scenarios, self.scenario_model = table(
            ("Szcenárió", "Hazai", "Döntetlen", "Vendég")
        )
        self.tabs.addTab(self.scenarios, "Érzékenység")
        controls = QHBoxLayout()
        self.simulate = QPushButton("10 000 szimuláció")
        self.simulate.setObjectName("primary")
        self.simulate.clicked.connect(self.run_simulation)
        self.add = QPushButton("Kiválasztott piac a szelvényre")
        self.add.clicked.connect(self.select_leg)
        self.export = QPushButton("CSV-export")
        self.export.clicked.connect(self.write_csv)
        for button in (self.simulate, self.add, self.export):
            controls.addWidget(button)
            button.setEnabled(False)
        self.math = QPushButton("Részletes magyarázat")
        self.math.setCheckable(True)
        self.math.toggled.connect(lambda _: self.update_note())
        controls.addWidget(self.math)
        self.adaptive = QCheckBox("Adaptív futásszám")
        controls.addWidget(self.adaptive)
        controls.addStretch()
        layout.addLayout(controls)

    def set_advanced(self, enabled):
        self.advanced = enabled
        self.tabs.setTabVisible(self.tabs.indexOf(self.scenarios), enabled)
        self.view.setColumnHidden(2, not enabled)
        self.adaptive.setVisible(enabled)
        self.update_note()

    def update_note(self):
        if not self.target or not self.result:
            return
        model, quality = self.result, self.quality
        note = (
            self.info
            + f"\nBecsült gólok: {model.lambda_home:.2f} – {model.lambda_away:.2f} · Adatminőség: {quality.label}"
        )
        if self.advanced or self.math.isChecked():
            note += (
                f"\n{VERSION} · {model.sample} ligameccs · {model.home_sample} hazai, {model.away_sample} idegenbeli adat"
                f" · Minőség {quality.score}/100. A modell helyszín és frissesség szerint súlyoz."
            )
        self.note.setText(note)

    def registry(self, question):
        return match_registry(
            self.target,
            self.result,
            self.teams,
            self.quality,
            self.snapshot,
            question,
            now_utc().astimezone(BUDAPEST).date(),
            self.event_review,
        )

    def update_data(self, matches, demo):
        previous = self.matches
        self.matches = matches
        self.demo = demo
        if self.target:
            replacement = next((m for m in matches if m.id == self.target.id), None)

            def relevant(rows):
                return [
                    m
                    for m in rows
                    if m.finished
                    and m.source == self.target.source
                    and m.league == self.target.league
                ]

            if replacement != self.target or relevant(previous) != relevant(matches):
                started = self.target
                self.show_match(replacement, save=not demo)
                if replacement and started.kickoff != replacement.kickoff:
                    self.summary.setText(
                        "Megváltozott a kezdési időpont. " + self.summary.text()
                    )

    def show_match(self, match, *, save=True):
        self.target = match
        self.result = None
        self.title.setText(
            f"{match.home} – {match.away}" if match else "Mérkőzéselemzés"
        )
        self.summary.clear()
        self.teams = ([], [])
        self.snapshot = None
        self.event_review = None
        self.quality = None
        for model in (
            self.team_table,
            self.form_table,
            self.scenario_model,
            self.player_model,
            self.lineup_model,
        ):
            model.replace([])
        self.sources.clear()
        if match:
            now = datetime.now(timezone.utc)
            cutoff = now.astimezone(BUDAPEST).date()
            conflicts = conflicting_ids(self.matches)
            trustworthy = [row for row in self.matches if row.id not in conflicts]
            historical = history(match, trustworthy, as_of=cutoff)
            h2h = [
                m for m in historical if {m.home, m.away} == {match.home, match.away}
            ]
            teams = [
                team_summary(match, trustworthy, t, as_of=cutoff)
                for t in (match.home, match.away)
            ]
            forms = [
                f"{t}: {row['wins']} Gy / {row['draws']} D / {row['losses']} V · "
                f"gólok {row['goals_for']}–{row['goals_against']} · utolsó 5: {row['recent'] or '—'}"
                for t, row in zip((match.home, match.away), teams)
            ]
            self.summary.setText(
                "\n".join(forms) + f"\nEgymás ellen a mintában: {len(h2h)}"
            )
            info = (
                f"{LEAGUES.get(match.league, (match.league,))[0]} · {match.day:%Y.%m.%d.} · "
                f"{display_time(match)} · {match.source}"
            )
            self.teams = [
                team_results(name, historical) for name in (match.home, match.away)
            ]
            values = comparison(self.teams, min(match.day, cutoff))
            if match.source == "statsbomb":
                self.event_review = self.store.event_review(match.id)
            if self.event_review:
                home_stats, away_stats = self.event_review["teams"]
                for key, title in (
                    ("xg", "StatsBomb xG"),
                    ("shots", "Lövés"),
                    ("on_target", "Kaput eltaláló lövés"),
                    ("passes_completed", "Sikeres passz"),
                    ("passes", "Passz"),
                ):
                    values.append(
                        (
                            title,
                            *[
                                "—" if stats[key] is None else stats[key]
                                for stats in (home_stats, away_stats)
                            ],
                        )
                    )
                self.player_model.replace(
                    [
                        (
                            p["name"],
                            p["team"],
                            p["shots"],
                            "—" if p["xg"] is None else f"{p['xg']:.2f}",
                            p["passes_completed"],
                        )
                        for p in self.event_review["players"]
                    ]
                )
                self.lineup_model.replace(
                    [
                        (p["name"], team["name"], p["position"], team["formation"])
                        for team in self.event_review["teams"]
                        for p in team["starting"]
                    ]
                )
            self.team_table.replace(values)
            self.form_table.replace(
                [
                    (
                        f"{name} · {row.opponent}",
                        row.day.isoformat(),
                        f"{row.goals_for}–{row.goals_against}",
                        row.result,
                    )
                    for name, run in zip((match.home, match.away), self.teams)
                    for row in run[:10]
                ]
            )
            if match.source == "openfootball":
                self.snapshot = self.store.snapshot(
                    f"{match.season}/{match.league}.json"
                )
            if self.snapshot:
                checked = datetime.fromisoformat(
                    self.snapshot["checked_at"]
                ).astimezone(BUDAPEST)
                info += f" · Ellenőrizve {checked:%m.%d. %H:%M}"
            if match.finished:
                info += f" · {match.home_goals}–{match.away_goals} · történelmi elemzés"
            self.info = info
            try:
                if match.id in conflicts:
                    raise ValueError(
                        "A források kezdési vagy eredményadata eltér. Manuális ellenőrzés szükséges."
                    )
                self.result = forecast(match, trustworthy, as_of=cutoff)
            except ValueError as error:
                self.note.setText(f"{info}\n{error}")
            else:
                r = self.result
                self.quality = assess(match, r, historical, cutoff)
                self.update_note()
                self.scenario_model.replace(
                    [
                        (name, f"{home:.1%}", f"{draw:.1%}", f"{away:.1%}")
                        for name, home, draw, away in sensitivity(r)
                    ]
                )
                self.scenarios.setToolTip(
                    "±10% gólráta-próba; nincs hozzárendelt forgatókönyv-valószínűség."
                )
                top = sorted(r.grid, key=lambda score: score[2], reverse=True)[:3]
                self.summary.setText(
                    self.summary.text()
                    + "\nLegvalószínűbb eredmények: "
                    + " · ".join(f"{h}–{a} ({p:.1%})" for h, a, p in top)
                )
                future = now < match.kickoff if match.kickoff else cutoff < match.day
                if save and not self.demo and not match.finished and future:
                    self.store.save_forecast(match, VERSION, r.probabilities())
            self.sources.setPlainText(self.registry("mérkőzés források").render())
        else:
            self.note.setText("Nyiss meg egy mérkőzést az elemzéshez.")
        for view in (self.players_view, self.lineups_view):
            self.tabs.setTabVisible(self.tabs.indexOf(view), bool(self.event_review))
        self.render()

    def render(self, sim=None):
        for button in (self.simulate, self.add, self.export):
            button.setEnabled(self.result is not None)
        for key, card in zip(("1", "X", "2"), self.cards):
            card.setText(f"{self.result.probability(key):.1%}" if self.result else "—")
        rows = []
        if self.result:
            for key, value in self.result.probabilities().items():
                if sim:
                    p, low, high = sim[key]
                    interval = f"{p:.1%}  [{low:.1%} – {high:.1%}]"
                else:
                    interval = "—"
                rows.append((MARKETS[key], f"{value:.1%}", interval))
        self.model.replace(rows)

    def run_simulation(self):
        result = self.result
        if result:
            self.view.setColumnHidden(2, False)
            if self.adaptive.isChecked() and self.advanced:

                def show(value):
                    if self.result is result:
                        runs, estimates = value
                        self.render(estimates)
                        self.note.setText(
                            self.note.text() + f" · Adaptív szimuláció: {runs:,} futás."
                        )

                self.submit(
                    "Adaptív Monte Carlo",
                    result.simulate_adaptive,
                    show,
                    intensive=True,
                )
                return
            self.submit(
                "Monte Carlo",
                result.simulate,
                lambda values: self.render(values) if self.result is result else None,
                intensive=True,
            )

    def select_leg(self):
        index = self.view.currentIndex()
        if index.isValid() and self.result:
            self.add_leg(self.target, list(MARKETS)[index.row()])

    def write_csv(self):
        if not self.result:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Előrejelzés exportálása", "fiai-elorejelzes.csv", "CSV (*.csv)"
        )
        if path:
            match, probabilities = self.target, self.result.probabilities()

            def export():
                with open(path, "w", newline="", encoding="utf-8-sig") as file:
                    writer = csv.writer(file)
                    writer.writerow(
                        ["match_id", "source", "date", "model", "market", "probability"]
                    )
                    writer.writerows(
                        (match.id, match.source, str(match.day), VERSION, market, p)
                        for market, p in probabilities.items()
                    )

            self.submit("CSV-export", export)

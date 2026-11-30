import csv
from datetime import date, datetime, timezone
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QListWidget,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..analytics import MARKETS, VERSION, forecast, history, team_summary
from ..compliance import SERVICES, ManualRules, read_rules
from ..domain import Leg
from ..slips import Compliance, evaluate, top_simulated_legs
from .widgets import heading, label, panel, table, upcoming


class AnalysisPage(QWidget):
    def __init__(self, store, submit, add_leg):
        super().__init__()
        self.store = store
        self.submit = submit
        self.add_leg = add_leg
        self.target = None
        self.result = None
        self.matches = []
        layout = QVBoxLayout(self)
        self.title = label("Mérkőzéselemzés", "pageTitle")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        self.note = label("Nyiss meg egy mérkőzést az elemzéshez.", "muted")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.summary = label("", "muted")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        cards = QHBoxLayout()
        self.cards = []
        for title in ("HAZAI", "DÖNTETLEN", "VENDÉG"):
            box, card = panel()
            card.addWidget(label(title, "eyebrow"))
            value = label("—", "metric")
            card.addWidget(value)
            self.cards.append(value)
            cards.addWidget(box, 1)
        layout.addLayout(cards)
        self.view, self.model = table(
            ("Piac", "Modell", "Monte Carlo (95%-os MC-intervallum)")
        )
        self.view.setColumnWidth(1, 100)
        self.view.setColumnWidth(2, 270)
        layout.addWidget(self.view, 1)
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
        controls.addStretch()
        layout.addLayout(controls)

    def update_data(self, matches, demo):
        self.matches = matches
        self.demo = demo
        if self.target:
            replacement = next((m for m in matches if m.id == self.target.id), None)
            self.show_match(replacement, save=False)

    def show_match(self, match, *, save=True):
        self.target = match
        self.result = None
        self.title.setText(
            f"{match.home} – {match.away}" if match else "Mérkőzéselemzés"
        )
        self.summary.clear()
        if match:
            now = datetime.now(timezone.utc)
            cutoff = datetime.now().astimezone().date()
            historical = history(match, self.matches, as_of=cutoff)
            h2h = [
                m for m in historical if {m.home, m.away} == {match.home, match.away}
            ]
            teams = [
                team_summary(match, self.matches, t, as_of=cutoff)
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
            info = f"{match.day} · {match.league} · {match.source}"
            if match.finished:
                info += f" · {match.home_goals}–{match.away_goals} · történelmi elemzés"
            try:
                self.result = forecast(match, self.matches, as_of=cutoff)
            except ValueError as error:
                self.note.setText(f"{info}\n{error}")
            else:
                r = self.result
                self.note.setText(
                    f"{info}\nPoisson · λ {r.lambda_home:.2f} / {r.lambda_away:.2f} · "
                    f"minta {r.sample} (hazai {r.home_sample}, vendég {r.away_sample}) · nyers becslés"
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
        else:
            self.note.setText("Nyiss meg egy mérkőzést az elemzéshez.")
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
            self.submit(
                "Monte Carlo",
                result.simulate,
                lambda values: self.render(values) if self.result is result else None,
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


class SlipsPage(QWidget):
    def __init__(self, store, submit):
        super().__init__()
        self.store = store
        self.submit = submit
        self.demo = True
        self.matches = {}
        self.legs = []
        layout = QVBoxLayout(self)
        heading(layout, "Szelvényszimuláció", "Statisztikai próbaszelvény")
        row = QHBoxLayout()
        self.match_combo = QComboBox()
        self.market_combo = QComboBox()
        for code, name in MARKETS.items():
            self.market_combo.addItem(name, code)
        add = QPushButton("Hozzáadás")
        add.clicked.connect(self.add_selected)
        for widget in (self.match_combo, self.market_combo, add):
            row.addWidget(widget, 1 if widget is self.match_combo else 0)
        layout.addLayout(row)
        automatic = QHBoxLayout()
        automatic.addWidget(label("Új próbaszelvény", "muted"))
        self.leg_count = QSpinBox()
        self.leg_count.setRange(1, 12)
        self.leg_count.setValue(2)
        self.leg_count.setAccessibleName("Események száma a próbaszelvényen")
        automatic.addWidget(self.leg_count)
        create = QPushButton("Összeállítás a következő 72 órából")
        create.clicked.connect(self.generate)
        automatic.addWidget(create)
        automatic.addStretch()
        layout.addLayout(automatic)
        self.items = QListWidget()
        layout.addWidget(self.items, 1)
        controls = QHBoxLayout()
        remove = QPushButton("Kijelölt esemény törlése")
        remove.clicked.connect(self.remove)
        controls.addWidget(remove)
        controls.addStretch()
        self.service = QComboBox()
        self.service.addItems(SERVICES)
        self.service.currentIndexChanged.connect(self.refresh)
        rules = QPushButton("Helyi szabályfájl…")
        rules.clicked.connect(self.import_rules)
        controls.addWidget(self.service)
        controls.addWidget(rules)
        layout.addLayout(controls)
        self.summary = label("", "muted")
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.update_data([], True)

    def import_rules(self):
        file, _ = QFileDialog.getOpenFileName(
            self, "Helyi szabályfájl", "", "JSON (*.json)"
        )
        if not file:
            return
        try:
            raw = read_rules(Path(file))
            self.store.set_setting(f"rules_{raw['service']}", raw)
        except (OSError, ValueError) as error:
            self.summary.setText(str(error))
            return
        self.service.setCurrentText(raw["service"])
        self.refresh()
        if not self.legs:
            self.summary.setText(f"A(z) {raw['service']} kézi szabályfájl betöltve.")

    def update_data(self, matches, demo):
        self.demo = demo
        previous = self.match_combo.currentData()
        self.matches = {m.id: m for m in matches}
        self.legs = [leg for leg in self.legs if leg.match_id in self.matches]
        self.match_combo.clear()
        for match in reversed(matches):
            if not match.finished:
                self.match_combo.addItem(
                    f"{match.day} · {match.home} – {match.away}", match.id
                )
        index = self.match_combo.findData(previous)
        if index >= 0:
            self.match_combo.setCurrentIndex(index)
        self.refresh()

    def generate(self):
        rows = list(self.matches.values())
        count = self.leg_count.value()
        previous_slip = self.legs.copy()

        def run():
            models = {}
            for match in upcoming(rows):
                try:
                    models[match.id] = forecast(match, rows, as_of=date.today())
                except ValueError:
                    continue
            return top_simulated_legs(models, count)

        def show(legs):
            if list(self.matches.values()) == rows and self.legs == previous_slip:
                self.legs = legs
                self.refresh()

        self.submit(
            "Próbaszelvény összeállítása", run, show, on_error=self.summary.setText
        )

    def add_selected(self):
        match = self.matches.get(self.match_combo.currentData())
        if match:
            self.add_leg(match, self.market_combo.currentData())

    def add_leg(self, match, market):
        leg = Leg(match.id, market)
        if leg not in self.legs and len(self.legs) < 12:
            self.legs.append(leg)
            self.refresh()

    def remove(self):
        row = self.items.currentRow()
        if row >= 0:
            self.legs.pop(row)
            self.refresh()

    def refresh(self):
        self.items.clear()
        for leg in self.legs:
            match = self.matches[leg.match_id]
            self.items.addItem(f"{match.home} – {match.away}  ·  {MARKETS[leg.market]}")
        if not self.legs:
            self.summary.setText("Adj hozzá egy mérkőzéspiacot az együttes becsléshez.")
            return
        try:
            rows = list(self.matches.values())
            forecasts = {
                key: forecast(self.matches[key], rows, as_of=date.today())
                for key in {leg.match_id for leg in self.legs}
            }
            result = evaluate(self.legs, forecasts)
        except ValueError as error:
            self.summary.setText(str(error))
            return
        assumption = (
            "Mérkőzések között függetlenséget feltételez a modell."
            if result.independence_assumed
            else "Közös eredményeloszlásból számítva."
        )
        service = self.service.currentText()
        raw = self.store.setting(f"rules_{service}")
        if raw and not self.demo:
            status, detail = ManualRules.parse(raw).check(self.legs, date.today())
            detail = f" · kézi szabályfájl · {detail}"
        else:
            status, detail = Compliance.UNKNOWN, ""
        self.summary.setText(
            f"Nyers együttes valószínűség: {result.probability:.1%} · {assumption}\n"
            f"{service}: {status}{detail}\nKalibrált kategória nem áll rendelkezésre."
        )

from datetime import date
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..analytics import MARKETS, forecast
from ..compliance import SERVICES, ManualRules, read_rules
from ..domain import Leg
from ..slips import Compliance, evaluate
from .widgets import heading, label


class ManualSlipPage(QWidget):
    def __init__(self, store):
        super().__init__()
        self.store = store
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

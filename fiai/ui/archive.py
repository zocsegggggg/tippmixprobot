from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..analytics import MARKETS
from ..archive import recheck, settlement
from ..compliance import SERVICES, ManualRules
from ..generator import RISK_PROFILES, Bounds
from ..time_ranges import BUDAPEST, now_utc
from .generator import OddsInput, export_slip, spin
from .widgets import heading, label, table


class ArchivePage(QWidget):
    def __init__(self, store, submit):
        super().__init__()
        self.store = store
        self.submit = submit
        self.entries = []
        self.matches = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        heading(
            layout,
            "Mentett szelvények",
            "Eredeti szimulációk és a későbbi ellenőrzések.",
        )
        filters = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.addItems(["Minden adatnézet", "Valós adatok", "Demó"])
        self.mode.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.mode)
        self.state = QComboBox()
        self.state.addItems(
            [
                "Minden állapot",
                "Függőben",
                "Sikeres",
                "Sikertelen",
                "Ellenőrizetlen",
                "Időpont módosult",
                "Demó",
            ]
        )
        self.state.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.state)
        self.risk = QComboBox()
        self.risk.addItems(["Minden kockázat", *RISK_PROFILES])
        self.risk.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.risk)
        self.count = spin(0, 12, 0)
        self.count.setSpecialValueText("Bármely kötésszám")
        self.count.setAccessibleName("Kötésszám")
        self.count.valueChanged.connect(self.refresh)
        filters.addWidget(self.count)
        filters.addStretch()
        layout.addLayout(filters)
        refine = QPushButton("Dátum, esély és odds")
        refine.setCheckable(True)
        filters.insertWidget(filters.count() - 1, refine)
        extra = QWidget()
        extra_row = QHBoxLayout(extra)
        extra_row.setContentsMargins(0, 0, 0, 0)
        self.period = QComboBox()
        for title, days in (
            ("Bármely mentési dátum", None),
            ("Ma", 1),
            ("Utolsó 7 nap", 7),
            ("Utolsó 30 nap", 30),
            ("Utolsó 90 nap", 90),
        ):
            self.period.addItem(title, days)
        self.probability = QComboBox()
        for title, limits in (
            ("Bármely nyers esély", (0, 1.01)),
            ("50% alatt", (0, 0.5)),
            ("50–69%", (0.5, 0.7)),
            ("70–89%", (0.7, 0.9)),
            ("90% felett", (0.9, 1.01)),
        ):
            self.probability.addItem(title, limits)
        self.low = OddsInput(1)
        self.low.setMinimum(1.0)
        self.high = OddsInput(0)
        self.low.setAccessibleName("Elmentett szelvény minimum oddsa")
        self.high.setAccessibleName("Elmentett szelvény maximum oddsa")
        extra_row.addWidget(self.period)
        extra_row.addWidget(self.probability)
        extra_row.addWidget(label("Min. odds"))
        extra_row.addWidget(self.low)
        extra_row.addWidget(label("Max. odds"))
        extra_row.addWidget(self.high)
        extra_row.addStretch()
        for widget in (self.period, self.probability):
            widget.currentIndexChanged.connect(self.refresh)
        for widget in (self.low, self.high):
            widget.valueChanged.connect(self.refresh)
        layout.addWidget(extra)
        extra.hide()
        refine.toggled.connect(extra.setVisible)
        self.view, self.model = table(
            ("Szelvény", "Mentve", "Esemény", "Esély", "Összodds", "Állapot")
        )
        for index, width in enumerate((154, 150, 78, 82, 88, 140)):
            self.view.setColumnWidth(index, width)
        self.view.selectionModel().currentRowChanged.connect(lambda *_: self.details())
        layout.addWidget(self.view, 2)
        self.note = label(
            "A generátorban elmentett szelvények itt jelennek meg.", "muted"
        )
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.detail_view, self.detail_model = table(
            ("Esemény", "Kezdés", "Esély", "Odds", "Forrás")
        )
        self.detail_view.setColumnWidth(1, 150)
        layout.addWidget(self.detail_view, 2)
        actions = QHBoxLayout()
        self.service = QComboBox()
        self.service.addItems(SERVICES)
        self.check_button = QPushButton("Újraellenőrzés")
        self.check_button.clicked.connect(self.check)
        self.export_button = QPushButton("CSV-export")
        self.export_button.clicked.connect(self.export)
        for widget in (self.service, self.check_button, self.export_button):
            actions.addWidget(widget)
        actions.addStretch()
        layout.addLayout(actions)
        self.refresh()

    def update_data(self, matches, demo):
        if not demo:
            self.matches = {m.id: m for m in matches}
        else:
            self.matches = {m.id: m for m in self.store.matches()}
        self.refresh()

    def refresh(self):
        old = self.current()
        mode = self.mode.currentIndex()
        state = self.state.currentText() if self.state.currentIndex() else None
        risk = self.risk.currentIndex() - 1
        period = self.period.currentData()
        cutoff = (
            now_utc().astimezone(BUDAPEST).date() - timedelta(days=period - 1)
            if period
            else None
        )
        probability_min, probability_max = self.probability.currentData()
        odds_min, odds_max = self.low.value(), self.high.value() or None
        try:
            bounds = Bounds(odds_min, odds_max)
        except ValueError as error:
            self.entries = []
            self.model.replace([])
            self.details()
            self.note.setText(str(error))
            return
        entries = (
            (key, data, settlement(data, self.matches))
            for key, data in self.store.saved_slips()
            if (mode == 0 or data["demo"] == (mode == 2))
            and (risk < 0 or risk == data["risk"])
            and (not self.count.value() or self.count.value() == len(data["events"]))
            and probability_min <= data["probability"] < probability_max
            and bounds.contains(data["odds"])
            and (
                cutoff is None
                or datetime.fromisoformat(data["created_at"])
                .astimezone(BUDAPEST)
                .date()
                >= cutoff
            )
        )
        self.entries = [
            (key, data, result)
            for key, data, result in entries
            if state in (None, result)
        ]
        self.model.replace(
            [
                (
                    data["id"],
                    datetime.fromisoformat(data["created_at"])
                    .astimezone(BUDAPEST)
                    .strftime("%Y.%m.%d. %H:%M"),
                    len(data["events"]),
                    f"{data['probability']:.1%}",
                    f"{data['odds']:.2f}",
                    result,
                )
                for _, data, result in self.entries
            ]
        )
        if self.entries:
            index = next(
                (i for i, row in enumerate(self.entries) if old and row[0] == old[0]), 0
            )
            self.view.selectRow(index)
        self.details()

    def current(self):
        row = self.view.currentIndex().row()
        return self.entries[row] if 0 <= row < len(self.entries) else None

    def details(self):
        item = self.current()
        for button in (self.check_button, self.export_button):
            button.setEnabled(bool(item))
        if not item:
            self.note.setText("Nincs a szűrőknek megfelelő mentett szelvény.")
            self.detail_model.replace([])
            return
        key, data, result = item
        latest = self.store.latest_slip_check(key)
        message = f"{data['odds_kind']} · {result} · {data['model']}\nMentett helyi állapot: {data['local_status']}"
        if latest:
            checked = datetime.fromisoformat(latest["checked_at"]).astimezone(BUDAPEST)
            message += f" · Utolsó ellenőrzés: {checked:%m.%d. %H:%M}, {latest['local_status']}"
            if latest["rule_version"]:
                message += f" ({latest['rule_version']})"
        self.note.setText(message + " · Szolgáltatói ellenőrzés kikapcsolva.")
        self.detail_model.replace(
            [
                (
                    f"{e['home']} – {e['away']} · {MARKETS[e['market']]}",
                    datetime.fromisoformat(e["kickoff"])
                    .astimezone(BUDAPEST)
                    .strftime("%m.%d. %H:%M"),
                    f"{e['probability']:.1%}",
                    f"{e['odds']:.2f}",
                    e["source"],
                )
                for e in data["events"]
            ]
        )

    def check(self):
        item = self.current()
        if item:
            key, data, _ = item
            raw = self.store.setting(f"rules_{self.service.currentText()}")
            rules = ManualRules.parse(raw) if raw and not data["demo"] else None
            self.store.record_slip_check(
                key, recheck(data, self.matches, rules, now_utc())
            )
            self.details()

    def export(self):
        item = self.current()
        if item:
            _, data, _ = item
            filename, _ = QFileDialog.getSaveFileName(
                self, "Szelvény exportálása", f"{data['id']}.csv", "CSV (*.csv)"
            )
            if filename:
                self.submit(
                    "Szelvény exportálása", lambda: export_slip(Path(filename), data)
                )

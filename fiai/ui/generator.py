import csv
from datetime import datetime
from pathlib import Path
from threading import Event

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..analytics import MARKETS
from ..compliance import SERVICES, ManualRules
from ..generator import (
    Bounds,
    GeneratorSettings,
    OddsKind,
    RISK_PROFILES,
    generate,
    load_quotes,
)
from ..time_ranges import BUDAPEST, KickoffWindow, now_utc
from .manual_slip import ManualSlipPage
from .widgets import display_time, heading, label, table


class OddsInput(QDoubleSpinBox):
    def __init__(self, default):
        super().__init__()
        self.setLocale(QLocale.c())
        self.setDecimals(2)
        self.setRange(0, 1000000)
        self.setSingleStep(0.1)
        if default == 0:
            self.setSpecialValueText("Korlátlan")
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.setGroupSeparatorShown(False)
        self.setValue(default)

    def validate(self, text, pos):
        return super().validate(text.replace(",", "."), pos)

    def valueFromText(self, text):
        return super().valueFromText(text.replace(",", "."))


def spin(minimum, maximum, default):
    field = QSpinBox()
    field.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    field.setRange(minimum, maximum)
    field.setValue(default)
    return field


def nullable_time(field):
    value = field.text().strip()
    return datetime.fromisoformat(value) if value else None


class GeneratorPage(QWidget):
    def __init__(self, store, submit, archived):
        super().__init__()
        self.store = store
        self.submit = submit
        self.archived = archived
        self.matches = []
        self.demo = True
        self.cancelled = Event()
        self.quotes = {}
        self.choices = ()
        self.run_kind = None
        self.active_settings = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        heading(
            layout,
            "Szelvénygenerátor",
            "Szimuláció a kiválasztott mérkőzések és oddsadatok alapján.",
        )
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        workspace = QWidget()
        body = QHBoxLayout(workspace)
        body.setContentsMargins(12, 12, 12, 12)
        body.setSpacing(16)
        self.tabs.addTab(workspace, "Szimuláció")
        self.manual = ManualSlipPage(store)
        self.tabs.addTab(self.manual, "Kézi szelvény")

        controls = QScrollArea()
        controls.setWidgetResizable(True)
        controls.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        controls.setMinimumWidth(276)
        controls.setMaximumWidth(360)
        body.addWidget(controls, 3)
        form_widget = QWidget()
        form = QVBoxLayout(form_widget)
        form.setContentsMargins(0, 0, 12, 0)
        form.setSpacing(12)
        controls.setWidget(form_widget)

        form.addWidget(label("Beállítások", "section"))
        fields = QFormLayout()
        fields.setSpacing(8)
        fields.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.risk = QComboBox()
        self.risk.addItems(RISK_PROFILES)
        self.risk.setCurrentIndex(3)
        fields.addRow("Legnagyobb kockázat", self.risk)
        self.min_odds = OddsInput(1)
        self.min_odds.setMinimum(1.0)
        self.max_odds = OddsInput(0)
        fields.addRow("Minimum összodds", self.min_odds)
        fields.addRow("Maximum összodds", self.max_odds)
        self.leg_count = spin(1, 12, 2)
        fields.addRow("Események száma", self.leg_count)
        self.hours = QComboBox()
        for value in (3, 6, 12, 24, 48, 72, 168):
            self.hours.addItem(
                f"Következő {value} óra" if value != 168 else "Következő 7 nap", value
            )
        self.hours.addItem("Egyéni időszak", None)
        self.hours.setCurrentIndex(5)
        fields.addRow("Időhorizont", self.hours)
        self.odds_kind = QComboBox()
        self.odds_kind.addItem("Fair odds (modell)", OddsKind.FAIR)
        self.odds_kind.addItem("Importált odds", OddsKind.IMPORTED)
        fields.addRow("Odds típusa", self.odds_kind)
        form.addLayout(fields)
        self.risk_note = label("", "muted")
        self.risk_note.setWordWrap(True)
        form.addWidget(self.risk_note)
        self.risk.currentIndexChanged.connect(self.update_risk)
        self.update_risk()
        self.import_button = QPushButton("Oddsok importálása…")
        self.import_button.clicked.connect(self.import_odds)
        form.addWidget(self.import_button)
        self.import_button.hide()
        self.odds_kind.currentIndexChanged.connect(
            lambda index: self.import_button.setVisible(index == 1)
        )

        custom = QWidget()
        custom_form = QFormLayout(custom)
        custom_form.setContentsMargins(0, 0, 0, 0)
        self.earliest = QLineEdit()
        self.latest = QLineEdit()
        for field in (self.earliest, self.latest):
            field.setPlaceholderText("ÉÉÉÉ-HH-NNTÓÓ:PP+01:00")
        custom_form.addRow("Legkorábbi kezdés", self.earliest)
        custom_form.addRow("Legkésőbbi kezdés", self.latest)
        form.addWidget(custom)
        custom.hide()
        self.hours.currentIndexChanged.connect(
            lambda _: custom.setVisible(self.hours.currentData() is None)
        )
        extra_toggle = QPushButton("További beállítások")
        extra_toggle.setCheckable(True)
        form.addWidget(extra_toggle)
        extra = QWidget()
        extended = QFormLayout(extra)
        extended.setContentsMargins(0, 0, 0, 0)
        self.minimum_legs = spin(0, 12, 0)
        self.minimum_legs.setSpecialValueText("Pontos kötésszám")
        self.leg_min, self.leg_max = OddsInput(1), OddsInput(0)
        self.leg_min.setMinimum(1)
        self.lead = spin(0, 1440, 0)
        self.finish_by = QLineEdit()
        self.finish_by.setPlaceholderText("ÉÉÉÉ-HH-NNTÓÓ:PP+01:00")
        self.league = QComboBox()
        self.league.addItem("Minden bajnokság", None)
        self.exclude = QCheckBox("A kiválasztott liga kizárása")
        self.market = QComboBox()
        for text, values in (
            ("Minden támogatott piac", tuple(MARKETS)),
            ("Végeredmény", ("1", "X", "2")),
            ("Dupla esély", ("1X", "X2", "12")),
            ("Gólszám", tuple(m for m in MARKETS if m.startswith(("O", "U")))),
            ("Mindkét csapat szerez gólt", ("BTTS", "NO_BTTS")),
            ("Hendikep", ("H-1.5", "A+1.5")),
        ):
            self.market.addItem(text, values)
        self.quality = spin(0, 100, 0)
        self.max_age = spin(1, 168, 24)
        self.result_limit = spin(1, 50, 12)
        self.sort = QComboBox()
        for name, key in (
            ("Becsült esély", "probability"),
            ("Adatminőség", "quality"),
            ("Odds", "odds"),
            ("Kezdés", "kickoff"),
            ("Kockázat", "risk"),
        ):
            self.sort.addItem(name, key)
        self.service = QComboBox()
        self.service.addItems(SERVICES)
        self.require_local = QCheckBox("Helyi szabálynak megfelel")
        for text, widget in (
            ("Minimum kötésszám", self.minimum_legs),
            ("Minimum eseményodds", self.leg_min),
            ("Maximum eseményodds", self.leg_max),
            ("Minimum hátralévő perc", self.lead),
            ("Várható befejezés eddig", self.finish_by),
            ("Bajnokság", self.league),
            ("", self.exclude),
            ("Piac", self.market),
            ("Min. adatminőség", self.quality),
            ("Odds max. életkora (óra)", self.max_age),
            ("Max. találatok", self.result_limit),
            ("Rendezés", self.sort),
            ("Helyi szabály", self.service),
            ("", self.require_local),
        ):
            extended.addRow(text, widget)
        form.addWidget(extra)
        extra.hide()
        extra_toggle.toggled.connect(extra.setVisible)
        form.addStretch()

        right = QVBoxLayout()
        right.setSpacing(8)
        body.addLayout(right, 7)
        actions = QHBoxLayout()
        self.run_button = QPushButton("Szimuláció indítása")
        self.run_button.setObjectName("primary")
        self.run_button.clicked.connect(self.generate)
        self.stop_button = QPushButton("Megszakítás")
        self.stop_button.clicked.connect(self.cancelled.set)
        self.stop_button.setEnabled(False)
        actions.addWidget(self.run_button)
        actions.addWidget(self.stop_button)
        actions.addStretch()
        right.addLayout(actions)
        self.summary = label("Válassz feltételeket, majd indíts szimulációt.", "muted")
        self.summary.setWordWrap(True)
        right.addWidget(self.summary)
        self.view, self.model = table(
            ("Szelvény", "Kötés", "Becsült esély", "Összodds", "Kockázat")
        )
        for index, width in enumerate((116, 88, 123, 92, 130)):
            self.view.setColumnWidth(index, width)
        self.view.selectionModel().currentRowChanged.connect(
            lambda *_: self.render_selection()
        )
        right.addWidget(self.view, 2)
        self.details = label("", "muted")
        self.details.setWordWrap(True)
        right.addWidget(self.details)
        self.detail_view, self.detail_model = table(
            ("Mérkőzés · Piac", "Kezdés", "Esély", "Odds")
        )
        for index, width in enumerate((280, 114, 66, 66)):
            self.detail_view.setColumnWidth(index, width)
        right.addWidget(self.detail_view, 2)
        footer = QHBoxLayout()
        self.save = QPushButton("Mentés")
        self.save.clicked.connect(self.save_choice)
        self.recheck = QPushButton("Ellenőrzés")
        self.recheck.clicked.connect(self.recheck_choice)
        self.export = QPushButton("CSV-export")
        self.export.clicked.connect(self.export_choice)
        footer.addWidget(self.save)
        footer.addWidget(self.recheck)
        footer.addWidget(self.export)
        footer.addStretch()
        right.addLayout(footer)
        self.render_selection()

    def update_risk(self):
        self.risk_note.setText(
            f"{RISK_PROFILES[self.risk.currentIndex()]} határ. A szűrő a becsült esélyt, a mintát "
            "és az eseményszámot veszi figyelembe."
        )

    def update_data(self, matches, demo):
        changed = self.matches != matches or self.demo != demo
        selected = self.league.currentData()
        self.matches = matches
        self.demo = demo
        self.manual.update_data(matches, demo)
        if changed:
            self.league.clear()
            self.league.addItem("Minden bajnokság", None)
            for name in sorted({m.league for m in matches}):
                self.league.addItem(name, name)
            self.league.setCurrentIndex(max(0, self.league.findData(selected)))
            self.choices = ()
            self.model.replace([])
            self.render_selection()

    def add_leg(self, match, market):
        self.manual.add_leg(match, market)
        self.tabs.setCurrentWidget(self.manual)

    def import_odds(self):
        if self.stop_button.isEnabled():
            return
        name, _ = QFileDialog.getOpenFileName(
            self, "Oddsok importálása", "", "CSV (*.csv)"
        )
        if not name:
            return
        try:
            self.quotes = load_quotes(Path(name))
        except (OSError, ValueError, csv.Error) as error:
            self.summary.setText(str(error))
            return
        self.choices = ()
        self.model.replace([])
        self.render_selection()
        self.summary.setText(f"{len(self.quotes)} importált odds.")

    def settings(self):
        hours = self.hours.currentData()
        earliest, latest = (
            (None, None)
            if hours
            else (nullable_time(self.earliest), nullable_time(self.latest))
        )
        if hours is None and (earliest is None or latest is None):
            raise ValueError(
                "Az egyéni időszakhoz két időzónás kezdési határ szükséges."
            )
        league = self.league.currentData()
        excluded = self.exclude.isChecked()
        window = KickoffWindow(
            hours or 720,
            self.lead.value(),
            earliest,
            latest,
            nullable_time(self.finish_by),
        )
        start, end = window.bounds(now_utc())
        if start > end:
            raise ValueError(
                "A kezdési időhatárok nem adnak érvényes jövőbeli időablakot."
            )
        return GeneratorSettings(
            window=window,
            min_legs=self.minimum_legs.value() or self.leg_count.value(),
            max_legs=self.leg_count.value(),
            max_risk=self.risk.currentIndex(),
            total_odds=Bounds(self.min_odds.value(), self.max_odds.value() or None),
            leg_odds=Bounds(self.leg_min.value(), self.leg_max.value() or None),
            odds_kind=self.odds_kind.currentData(),
            markets=tuple(self.market.currentData()),
            include_leagues=frozenset({league})
            if league and not excluded
            else frozenset(),
            exclude_leagues=frozenset({league}) if league and excluded else frozenset(),
            min_quality=self.quality.value(),
            max_quote_age=self.max_age.value(),
            max_results=self.result_limit.value(),
            order=self.sort.currentData(),
            require_local=self.require_local.isChecked(),
        )

    def generate(self):
        if self.stop_button.isEnabled():
            return
        try:
            settings = self.settings()
        except ValueError as error:
            self.summary.setText(str(error))
            return
        rows, quotes, demo = self.matches, self.quotes, self.demo
        raw = self.store.setting(f"rules_{self.service.currentText()}")
        rules = ManualRules.parse(raw) if raw and not demo else None
        self.cancelled.clear()

        def run(emit):
            return generate(
                rows,
                settings,
                quotes=quotes,
                rules=rules,
                cancel=self.cancelled,
                progress=emit,
            )

        def finish(report):
            if self.matches != rows or self.demo != demo:
                self.summary.setText("Az adatok megváltoztak. Indíts új szimulációt.")
                return
            self.active_settings = settings
            self.run_kind = settings.odds_kind
            self.choices = report.choices
            self.model.replace(
                [
                    (
                        r.id,
                        len(r.events),
                        f"{r.probability:.1%}",
                        f"{r.odds:.2f}",
                        RISK_PROFILES[r.risk],
                    )
                    for r in self.choices
                ]
            )
            note = f"{report.scanned} mérkőzés · {report.candidates} esemény · {report.examined} vizsgált kombináció."
            if report.cancelled:
                note = "A szimulációt megszakítottad."
            elif report.skipped:
                note += (
                    " Leggyakoribb kizárás: "
                    + report.skipped.most_common(1)[0][0]
                    + "."
                )
            if not self.choices and not report.cancelled:
                note += " Nincs a beállításoknak megfelelő szelvény."
            if report.bounded:
                note += " A keresés elérte a vizsgálati korlátot."
            self.summary.setText(note)
            if self.choices:
                self.view.selectRow(0)
            self.render_selection()

        def done():
            self.run_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            self.import_button.setEnabled(True)

        if self.submit(
            "Szelvényszimuláció",
            run,
            finish,
            stream=self.summary.setText,
            finished=done,
            on_error=self.summary.setText,
            intensive=True,
        ):
            self.run_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.import_button.setEnabled(False)
            self.choices = ()
            self.model.replace([])
            self.render_selection()

    def choice(self):
        row = self.view.currentIndex().row()
        return self.choices[row] if 0 <= row < len(self.choices) else None

    def render_selection(self):
        result = self.choice()
        for button in (self.save, self.export, self.recheck):
            button.setEnabled(bool(result))
        if result is None:
            self.detail_model.replace([])
            self.details.clear()
            return

        def name(event):
            match = event.match
            return (
                f"{match.home} – {match.away} · {match.league}\n{MARKETS[event.market]}"
            )

        self.detail_model.replace(
            [
                (
                    name(e),
                    display_time(e.match),
                    f"{e.probability:.1%}",
                    f"{e.odds:.2f}",
                )
                for e in result.events
            ]
        )
        first = result.first.astimezone(BUDAPEST)
        last = max(e.match.kickoff for e in result.events).astimezone(BUDAPEST)
        independence = (
            " · Mérkőzésenkénti függetlenséget feltételez"
            if len(result.events) > 1
            else ""
        )
        self.details.setText(
            f"{self.run_kind} · Adatminőség {result.quality}/100 · {first:%m.%d. %H:%M} – {last:%m.%d. %H:%M}\n"
            f"Helyi szabály: {result.local_status} · Szolgáltatói ellenőrzés kikapcsolva{independence}"
        )
        self.details.setToolTip(
            result.rule_detail
            + (
                f" · Szabályverzió: {result.rule_version}"
                if result.rule_version
                else ""
            )
        )

    def recheck_choice(self):
        result = self.choice()
        if result is None:
            return
        from ..archive import recheck

        now = now_utc()
        raw = self.store.setting(f"rules_{self.service.currentText()}")
        rules = ManualRules.parse(raw) if raw and not self.demo else None
        check = recheck(
            result.snapshot(self.run_kind, self.demo, now),
            {m.id: m for m in self.matches},
            rules,
            now,
        )
        expired = any(
            not self.active_settings.window.contains(e.match, now)
            for e in result.events
        )
        if self.run_kind == OddsKind.IMPORTED:
            expired |= any(
                not self.quotes[e.leg].usable(
                    e.match.kickoff, now, self.active_settings.max_quote_age
                )
                for e in result.events
            )
        self.summary.setText(
            "Az időkorlát vagy az importált odds lejárt."
            if expired
            else f"Helyi ellenőrzés: {check['local_status']} · {check['detail']}"
        )

    def save_choice(self):
        result = self.choice()
        if result is not None:
            now = now_utc()
            if any(
                not self.active_settings.window.contains(e.match, now)
                for e in result.events
            ):
                self.summary.setText(
                    "A szelvény időkorlátja lejárt. Indíts új szimulációt."
                )
                return
            if self.run_kind == OddsKind.IMPORTED and any(
                not self.quotes[e.leg].usable(
                    e.match.kickoff, now, self.active_settings.max_quote_age
                )
                for e in result.events
            ):
                self.summary.setText("Az importált odds lejárt. Indíts új szimulációt.")
                return
            self.store.record_slip(result.snapshot(self.run_kind, self.demo, now))
            self.archived()
            self.summary.setText(f"{result.id} elmentve a Mentett szelvények közé.")

    def export_choice(self):
        result = self.choice()
        if result:
            path, _ = QFileDialog.getSaveFileName(
                self, "Szelvény exportálása", f"{result.id}.csv", "CSV (*.csv)"
            )
            if path:
                snapshot = result.snapshot(self.run_kind, self.demo, now_utc())
                self.submit(
                    "Szelvény exportálása", lambda: export_slip(Path(path), snapshot)
                )


def export_slip(path: Path, data: dict):
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        fields = (
            "match_id",
            "market",
            "kickoff",
            "probability",
            "odds",
            "odds_kind",
            "total_probability",
        )
        writer = csv.DictWriter(file, fields, extrasaction="ignore")
        writer.writeheader()
        for event in data["events"]:
            writer.writerow(
                dict(
                    event,
                    odds_kind=data["odds_kind"],
                    total_probability=data["probability"],
                )
            )

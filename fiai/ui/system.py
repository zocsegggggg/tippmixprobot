import json
from pathlib import Path

import psutil
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..analytics import backtest, outcome
from ..sources import LEAGUES, csv_matches, sync_openfootball
from .widgets import heading, label, panel, table


class SourcesPage(QWidget):
    def __init__(self, store, submit, refresh, status_change):
        super().__init__()
        self.store = store
        self.submit = submit
        self.refresh = refresh
        self.status_change = status_change
        layout = QVBoxLayout(self)
        heading(layout, "Adatforrások", "Mérkőzésnaptár, végeredmények és helyi import")
        box, content = panel()
        content.addWidget(label("OpenFootball", "section"))
        note = label(
            "Public domain · GitHub Raw · az aktuális és előző szezon. "
            "Kezdési időpont és eredmény a közzétett adatok szerint.",
            "muted",
        )
        note.setWordWrap(True)
        content.addWidget(note)
        row = QHBoxLayout()
        self.leagues = QComboBox()
        for code, (name, _) in LEAGUES.items():
            self.leagues.addItem(name, code)
        self.leagues.setCurrentIndex(
            max(0, self.leagues.findData(store.setting("league", "en.1")))
        )
        self.leagues.currentIndexChanged.connect(
            lambda: store.set_setting("league", self.leagues.currentData())
        )
        sync = QPushButton("Frissítés")
        sync.setObjectName("primary")
        sync.clicked.connect(self.sync)
        row.addWidget(self.leagues, 1)
        row.addWidget(sync)
        content.addLayout(row)
        self.monitor = QCheckBox("Automatikus óránkénti frissítés")
        self.monitor.setChecked(store.setting("monitor", False))
        self.monitor.toggled.connect(self.set_monitor)
        content.addWidget(self.monitor)
        layout.addWidget(box)
        manual, content = panel()
        content.addWidget(label("Helyi mérkőzésfájl", "section"))
        content.addWidget(label("UTF-8 CSV · a mezőket a README ismerteti.", "muted"))
        load = QPushButton("CSV importálása…")
        load.clicked.connect(self.load_csv)
        content.addWidget(load)
        layout.addWidget(manual)
        self.report = label("", "muted")
        self.report.setWordWrap(True)
        layout.addWidget(self.report)
        layout.addStretch()

    def set_monitor(self, enabled):
        self.store.set_setting("monitor", enabled)
        self.status_change()
        if enabled:
            self.sync()

    def sync(self):
        if self.store.setting("demo", True):
            self.report.setText(
                "Az online frissítéshez válts valós adatokra a felső sávban."
            )
            return
        league = self.leagues.currentData()

        def run():
            before = {
                m.id: (m.day, m.kickoff, m.finished)
                for m in self.store.matches()
                if m.source == "openfootball" and m.league == league
            }
            report = sync_openfootball(self.store, league)
            after = [
                m
                for m in self.store.matches()
                if m.source == "openfootball" and m.league == league
            ]
            new_results = sum(
                m.finished and m.id in before and not before[m.id][2] for m in after
            )
            revised = sum(
                m.id in before and (m.day, m.kickoff) != before[m.id][:2] for m in after
            )
            return report, new_results, revised

        def complete(result):
            report, new_results, revised = result
            change = f"Új végeredmény: {new_results} · módosult kezdés: {revised}"
            self.report.setText("\n".join(report + [change]))
            self.refresh()
            return change if new_results or revised else None

        self.submit(
            "OpenFootball frissítés",
            run,
            complete,
            notification=True,
            on_error=lambda message: (self.report.setText(message), self.refresh()),
        )

    def load_csv(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Mérkőzések importálása", "", "CSV (*.csv)"
        )
        if path:

            def run():
                matches = csv_matches(Path(path))
                self.store.save_matches(matches)
                return len(matches)

            def complete(count):
                self.report.setText(
                    f"{count} mérkőzés importálva. A valós adatnézetben érhető el."
                )
                self.refresh()

            self.submit("CSV-import", run, complete, on_error=self.report.setText)


class PerformancePage(QWidget):
    def __init__(self, store, submit):
        super().__init__()
        self.store = store
        self.submit = submit
        self.matches = []
        self.demo = True
        layout = QVBoxLayout(self)
        heading(
            layout,
            "Modellteljesítmény",
            "Időrendi visszateszt és rögzített előrejelzések",
        )
        self.metrics = label("", "muted")
        self.metrics.setWordWrap(True)
        layout.addWidget(self.metrics)
        run = QPushButton("1X2 visszateszt indítása")
        run.setObjectName("primary")
        run.clicked.connect(self.evaluate)
        controls = QHBoxLayout()
        self.league = QComboBox()
        self.league.addItem("Minden bajnokság")
        controls.addWidget(self.league, 1)
        controls.addWidget(run)
        layout.addLayout(controls)
        self.cal_view, self.cal_model = table(
            ("Sáv", "Elemszám", "Átlagos becslés", "Gyakoriság")
        )
        layout.addWidget(self.cal_view, 1)
        layout.addWidget(label("Rögzített előrejelzések", "section"))
        self.result_view, self.result_model = table(
            ("Mérkőzés", "Dátum", "Végeredmény", "P(tény)")
        )
        layout.addWidget(self.result_view, 1)

    def update_data(self, matches, demo):
        if self.matches != matches or self.demo != demo:
            selected = self.league.currentData()
            self.league.clear()
            self.league.addItem("Minden bajnokság")
            for league in sorted({m.league for m in matches}):
                self.league.addItem(LEAGUES.get(league, (league,))[0], league)
            self.league.setCurrentIndex(max(0, self.league.findData(selected)))
            self.cal_model.replace([])
            self.metrics.setText(
                "Legfeljebb 400 végeredmény értékelése, kizárólag korábbi tanítóadatokkal."
            )
        self.matches = matches
        self.demo = demo
        rows = []
        for row in self.store.forecast_results(demo=demo):
            home, away = row["home_goals"], row["away_goals"]
            if home is None:
                result, value = "Függőben", "—"
            else:
                result = f"{home}:{away}"
                value = f"{json.loads(row['probabilities'])[outcome(home, away)]:.1%}"
            rows.append((f"{row['home']} – {row['away']}", row["day"], result, value))
        self.result_model.replace(rows)

    def evaluate(self):
        matches = self.matches
        league = self.league.currentData()

        def show(result):
            if self.matches != matches or self.league.currentData() != league:
                return
            self.metrics.setText(
                f"Értékelt: {result['evaluated']} · kimaradt: {result['skipped']} · "
                f"találati arány: {result['accuracy']:.1%}\n"
                f"Brier: {result['brier']:.3f} · log loss: {result['log_loss']:.3f} · "
                f"ligaalapú referencia: {result['baseline_log_loss']:.3f} · Elo: {result['elo_log_loss']:.3f}"
            )
            if trial := result["calibration"]:
                text = (
                    f"Kalibrációs próba: {trial['calibration_count']} illesztési és "
                    f"{trial['holdout_count']} későbbi tesztmérkőzés · "
                    f"teszt log loss: {trial['raw_log_loss']:.3f} → {trial['calibrated_log_loss']:.3f}"
                )
                self.metrics.setText(self.metrics.text() + "\n" + text)
            if trial := result["dixon_coles"]:
                detail = (
                    f"Dixon–Coles · ρ {trial['rho']:.2f} · későbbi pontos eredmény log loss: "
                    f"{trial['raw_log_loss']:.3f} → {trial['adjusted_log_loss']:.3f}"
                )
                self.metrics.setText(self.metrics.text() + "\n" + detail)
            self.cal_model.replace(
                [
                    (f"{i * 10}–{(i + 1) * 10}%", n, f"{p:.1%}", f"{y:.1%}")
                    for i, n, p, y in result["bins"]
                ]
            )

        self.submit(
            "Időrendi visszateszt",
            lambda: backtest(matches, league=league),
            show,
            on_error=self.metrics.setText,
        )


class SystemPage(QWidget):
    def __init__(self, store, submit, status_change):
        super().__init__()
        layout = QVBoxLayout(self)
        heading(
            layout, "Rendszer", "Erőforrások, háttérmód és SQLite-biztonsági mentés"
        )
        resources, content = panel()
        content.addWidget(label("Erőforrások", "section"))
        self.stats = label("", "muted")
        content.addWidget(self.stats)
        self.game = QCheckBox("Gaming Mode · az ütemezett frissítések szüneteltetése")
        self.game.setChecked(store.setting("gaming", False))
        self.game.toggled.connect(
            lambda enabled: (store.set_setting("gaming", enabled), status_change())
        )
        content.addWidget(self.game)
        self.tray = QCheckBox("Bezáráskor a tálcán marad")
        self.tray.setChecked(store.setting("keep_tray", False))
        self.tray.toggled.connect(
            lambda enabled: store.set_setting("keep_tray", enabled)
        )
        content.addWidget(self.tray)
        layout.addWidget(resources)
        backup, content = panel()
        content.addWidget(label("Adatbázis", "section"))
        location = label(str(store.path), "muted")
        location.setWordWrap(True)
        content.addWidget(location)
        save = QPushButton("Biztonsági mentés…")

        def create_backup():
            file, _ = QFileDialog.getSaveFileName(
                self, "SQLite-mentés", "fiai-mentes.sqlite3", "SQLite (*.sqlite3)"
            )
            if file:
                submit("Adatbázis mentése", lambda: store.backup(Path(file)))

        save.clicked.connect(create_backup)
        content.addWidget(save)
        layout.addWidget(backup)
        layout.addWidget(label("Tevékenységnapló", "section"))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(300)
        layout.addWidget(self.log, 1)
        self.update_stats()

    def update_stats(self):
        memory = psutil.virtual_memory()
        self.stats.setText(
            f"CPU {psutil.cpu_percent():.0f}% · {psutil.cpu_count()} logikai szál · "
            f"RAM {memory.percent:.0f}% / {memory.total / 1024**3:.1f} GiB"
        )

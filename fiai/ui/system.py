import json
from datetime import date, timedelta
from statistics import mean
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
from ..statsbomb import import_review
from .charts import CalibrationChart
from .widgets import heading, label, panel, table
from ..time_ranges import BUDAPEST, now_utc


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
        all_leagues = QCheckBox("Minden támogatott liga automatikus frissítése")
        all_leagues.setChecked(store.setting("monitor_all", False))
        all_leagues.toggled.connect(
            lambda value: store.set_setting("monitor_all", value)
        )
        content.addWidget(all_leagues)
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
        historical, content = panel()
        content.addWidget(label("StatsBomb Open Data", "section"))
        details = label(
            "Helyi történelmi mérkőzés- és eseményfájl. xG, lövések, passzok és kezdők.",
            "muted",
        )
        details.setWordWrap(True)
        content.addWidget(details)
        import_events = QPushButton("StatsBomb JSON importálása…")
        import_events.clicked.connect(self.load_history)
        content.addWidget(import_events)
        layout.addWidget(historical)
        self.report = label("", "muted")
        self.report.setWordWrap(True)
        layout.addWidget(self.report)
        layout.addStretch()

    def set_monitor(self, enabled):
        self.store.set_setting("monitor", enabled)
        self.status_change()
        if enabled and not self.store.setting("gaming", False):
            self.sync_automatic()

    def sync_automatic(self):
        leagues = list(LEAGUES) if self.store.setting("monitor_all", False) else None
        self.sync(leagues)

    def sync(self, leagues=None):
        if self.store.setting("demo", True):
            self.report.setText(
                "Az online frissítéshez válts valós adatokra a felső sávban."
            )
            return
        leagues = leagues or [self.leagues.currentData()]

        def run():
            before = {
                m.id: (m.day, m.kickoff, m.finished)
                for m in self.store.matches()
                if m.source == "openfootball" and m.league in leagues
            }
            report = []
            for league in leagues:
                report.extend(
                    f"{LEAGUES[league][0]} · {line}"
                    for line in sync_openfootball(self.store, league)
                )
            after = [
                m
                for m in self.store.matches()
                if m.source == "openfootball" and m.league in leagues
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
            self.store.set_setting(
                "last_source_sync",
                now_utc().astimezone(BUDAPEST).strftime("%m.%d. %H:%M"),
            )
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
                self.store.set_setting(
                    "last_source_sync",
                    now_utc().astimezone(BUDAPEST).strftime("%m.%d. %H:%M"),
                )
                self.refresh()

            self.submit("CSV-import", run, complete, on_error=self.report.setText)

    def load_history(self):
        matches, _ = QFileDialog.getOpenFileName(
            self, "Versenysorozat mérkőzésfájlja", "", "JSON (*.json)"
        )
        if not matches:
            return
        events, _ = QFileDialog.getOpenFileName(
            self, "A mérkőzés eseményfájlja", "", "JSON (*.json)"
        )
        if not events:
            return

        def run():
            match, review = import_review(Path(matches), Path(events))
            self.store.save_matches([match], event_review=review)
            return match

        def done(match):
            self.report.setText(
                f"{match.home} – {match.away} importálva. Keresd a Befejezett mérkőzések között."
            )
            self.refresh()

        self.submit("StatsBomb import", run, done, on_error=self.report.setText)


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
            "Statisztikák",
            "Rögzített előrejelzések és időrendi modellértékelés",
        )
        self.overview = label("", "section")
        self.overview.setWordWrap(True)
        layout.addWidget(self.overview)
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
        self.period = QComboBox()
        for name, days in (
            ("Összes időszak", None),
            ("Ma", 1),
            ("Tegnap", 0),
            ("7 nap", 7),
            ("30 nap", 30),
            ("90 nap", 90),
        ):
            self.period.addItem(name, days)
        self.period.currentIndexChanged.connect(self.update_records)
        self.league.currentIndexChanged.connect(self.update_records)
        controls.addWidget(self.period)
        controls.addWidget(run)
        layout.addLayout(controls)
        self.cal_view, self.cal_model = table(
            ("Sáv", "Elemszám", "Átlagos becslés", "Gyakoriság")
        )
        layout.addWidget(self.cal_view, 1)
        self.chart = CalibrationChart()
        layout.addWidget(self.chart, 1)
        self.advanced = False
        layout.addWidget(label("Rögzített előrejelzések", "section"))
        self.result_view, self.result_model = table(
            ("Mérkőzés", "Dátum", "Végeredmény", "P(tény)")
        )
        layout.addWidget(self.result_view, 1)

    def set_advanced(self, enabled):
        self.advanced = enabled
        self.cal_view.setVisible(enabled)
        self.chart.setVisible(enabled and bool(self.chart.bins))

    def update_data(self, matches, demo):
        if self.matches != matches or self.demo != demo:
            selected = self.league.currentData()
            self.league.clear()
            self.league.addItem("Minden bajnokság")
            for league in sorted({m.league for m in matches}):
                self.league.addItem(LEAGUES.get(league, (league,))[0], league)
            self.league.setCurrentIndex(max(0, self.league.findData(selected)))
            self.cal_model.replace([])
            self.chart.set_bins([])
            self.chart.hide()
            self.metrics.setText(
                "Legfeljebb 400 végeredmény értékelése, kizárólag korábbi tanítóadatokkal."
            )
        self.matches = matches
        self.demo = demo
        self.update_records()

    def dates(self):
        day = now_utc().astimezone(BUDAPEST).date()
        days = self.period.currentData()
        if days is None:
            return None, None
        if days == 0:
            previous = day - timedelta(days=1)
            return previous, previous
        return day - timedelta(days=days - 1), day

    def update_records(self):
        if not hasattr(self, "result_model"):
            return
        league = self.league.currentData()
        since, until = self.dates()
        rows = []
        confidence = []
        hits = 0
        for row in self.store.forecast_results(demo=self.demo):
            day = date.fromisoformat(row["day"])
            if (league and row["league"] != league) or (
                since and not since <= day <= until
            ):
                continue
            home, away = row["home_goals"], row["away_goals"]
            if home is None:
                result, value = "Függőben", "—"
            else:
                result = f"{home}:{away}"
                probabilities = json.loads(row["probabilities"])
                actual = outcome(home, away)
                value = f"{probabilities[actual]:.1%}"
                prediction = max(("1", "X", "2"), key=probabilities.__getitem__)
                confidence.append(probabilities[prediction])
                hits += prediction == actual
            rows.append((f"{row['home']} – {row['away']}", row["day"], result, value))
        self.result_model.replace(rows)
        if confidence:
            count = len(confidence)
            self.overview.setText(
                f"{count} kiértékelt · {hits} sikeres · {count - hits} sikertelen · "
                f"Találat {hits / count:.1%} · Átlagos becslés {mean(confidence):.1%}"
            )
        else:
            self.overview.setText(
                "Az időszakban nincs kiértékelt rögzített előrejelzés."
            )

    def evaluate(self):
        matches = self.matches
        league = self.league.currentData()
        dates = self.dates()

        def show(result):
            if (
                self.matches != matches
                or self.league.currentData() != league
                or self.dates() != dates
            ):
                return
            self.metrics.setText(
                f"Értékelt: {result['evaluated']} · kimaradt: {result['skipped']} · "
                f"találati arány: {result['accuracy']:.1%}\n"
                f"Brier: {result['brier']:.3f} · log loss: {result['log_loss']:.3f} · "
                f"ligaalapú referencia: {result['baseline_log_loss']:.3f} · Elo: {result['elo_log_loss']:.3f}"
            )
            if self.advanced and (trial := result["calibration"]):
                text = (
                    f"Kalibrációs próba: {trial['calibration_count']} illesztési és "
                    f"{trial['holdout_count']} későbbi tesztmérkőzés · "
                    f"teszt log loss: {trial['raw_log_loss']:.3f} → {trial['calibrated_log_loss']:.3f}"
                )
                self.metrics.setText(self.metrics.text() + "\n" + text)
            if self.advanced and (trial := result["dixon_coles"]):
                detail = (
                    f"Dixon–Coles · ρ {trial['rho']:.2f} · későbbi pontos eredmény log loss: "
                    f"{trial['raw_log_loss']:.3f} → {trial['adjusted_log_loss']:.3f}"
                )
                self.metrics.setText(self.metrics.text() + "\n" + detail)
            self.chart.set_bins(result["bins"])
            self.chart.setVisible(self.advanced and bool(self.chart.bins))
            self.cal_model.replace(
                [
                    (f"{i * 10}–{(i + 1) * 10}%", n, f"{p:.1%}", f"{y:.1%}")
                    for i, n, p, y in result["bins"]
                ]
            )

        self.submit(
            "Időrendi visszateszt",
            lambda: backtest(matches, league=league, since=dates[0], until=dates[1]),
            show,
            on_error=self.metrics.setText,
            intensive=True,
        )


class SystemPage(QWidget):
    def __init__(self, store, submit, status_change, set_theme, set_level):
        super().__init__()
        layout = QVBoxLayout(self)
        heading(layout, "Beállítások")
        prefs, prefs_layout = panel()
        prefs_layout.addWidget(label("Megjelenés és használat", "section"))
        options = QHBoxLayout()
        theme = QComboBox()
        theme.addItem("Sötét téma", "dark")
        theme.addItem("Világos téma", "light")
        theme.setCurrentIndex(max(0, theme.findData(store.setting("theme", "dark"))))
        theme.currentIndexChanged.connect(
            lambda _: (
                store.set_setting("theme", theme.currentData()),
                set_theme(theme.currentData()),
            )
        )
        self.level = QComboBox()
        self.level.addItems(["Egyszerű mód", "Haladó mód"])
        self.level.setCurrentIndex(int(store.setting("advanced", False)))
        self.level.currentIndexChanged.connect(
            lambda i: (store.set_setting("advanced", bool(i)), set_level(bool(i)))
        )
        for field in (theme, self.level):
            options.addWidget(field, 1)
        prefs_layout.addLayout(options)
        layout.addWidget(prefs)
        resources, content = panel()
        content.addWidget(label("Erőforrások", "section"))
        self.stats = label("", "muted")
        content.addWidget(self.stats)
        self.game = QCheckBox(
            "Gaming Mode · szünetelteti a frissítést és a nagy számításokat"
        )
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
        notify = QCheckBox("Opcionális asztali értesítések")
        notify.setChecked(store.setting("notifications", False))
        notify.toggled.connect(lambda value: store.set_setting("notifications", value))
        content.addWidget(notify)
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
        self.log_title = label("Tevékenységnapló", "section")
        layout.addWidget(self.log_title)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(300)
        layout.addWidget(self.log, 1)
        self.update_stats()

    def set_advanced(self, enabled):
        self.stats.setVisible(enabled)
        self.log.setVisible(enabled)
        self.log_title.setVisible(enabled)

    def update_stats(self):
        memory = psutil.virtual_memory()
        self.stats.setText(
            f"CPU {psutil.cpu_percent():.0f}% · {psutil.cpu_count()} logikai szál · "
            f"RAM {memory.percent:.0f}% / {memory.total / 1024**3:.1f} GiB"
        )

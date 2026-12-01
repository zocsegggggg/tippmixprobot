from datetime import timedelta

from PySide6.QtCore import QDate, QSortFilterProxyModel, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..sources import LEAGUES
from ..time_ranges import BUDAPEST, KickoffWindow, local_day, now_utc
from .widgets import display_time, heading, label, table

COUNTRIES = {
    "en": "Anglia",
    "de": "Németország",
    "es": "Spanyolország",
    "it": "Olaszország",
    "fr": "Franciaország",
}


class MatchesPage(QWidget):
    def __init__(self, open_match):
        super().__init__()
        self.open_match = open_match
        self.matches = []
        self.filtered = []
        self.analyzed = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        heading(layout, "Mérkőzések")
        controls = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Csapat vagy liga keresése…")
        self.search.setAccessibleName("Mérkőzéskeresés")
        self.search.textChanged.connect(self.refresh)
        controls.addWidget(self.search, 1)
        self.period = QComboBox()
        for title, key in (
            ("Ma", "today"),
            ("Holnap", "tomorrow"),
            ("Következő 24 óra", 24),
            ("Következő 48 óra", 48),
            ("Következő 72 óra", 72),
            ("Következő 7 nap", 168),
            ("Egyéni időszak", "custom"),
            ("Befejezett", "finished"),
            ("Minden mérkőzés", "all"),
        ):
            self.period.addItem(title, key)
        self.period.setCurrentIndex(4)
        self.period.setAccessibleName("Mérkőzések időszaka")
        self.period.currentIndexChanged.connect(self.change_period)
        controls.addWidget(self.period)
        self.league = QComboBox()
        self.league.addItem("Minden bajnokság", None)
        self.league.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.league)
        layout.addLayout(controls)

        filters = QHBoxLayout()
        self.country = QComboBox()
        self.country.addItem("Minden ország", None)
        for key, name in COUNTRIES.items():
            self.country.addItem(name, key)
        self.country.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.country)
        self.analysis = QComboBox()
        self.analysis.addItems(
            [
                "Minden elemzési állapot",
                "Elemzés kész",
                "Nincs elegendő adat",
                "Még nincs elemzés",
            ]
        )
        self.analysis.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.analysis)
        self.group = QPushButton("Bajnokság szerint")
        self.group.setCheckable(True)
        self.group.toggled.connect(self.change_sort)
        filters.addWidget(self.group)
        filters.addStretch()
        layout.addLayout(filters)
        self.dates = QWidget()
        date_row = QHBoxLayout(self.dates)
        date_row.setContentsMargins(0, 0, 0, 0)
        self.start, self.end = (
            QDateEdit(QDate.currentDate()),
            QDateEdit(QDate.currentDate()),
        )
        self.start.setAccessibleName("Időszak kezdete")
        self.end.setAccessibleName("Időszak vége")
        for field in (self.start, self.end):
            field.setCalendarPopup(True)
            field.dateChanged.connect(self.refresh)
            date_row.addWidget(field)
        date_row.addStretch()
        layout.addWidget(self.dates)
        self.dates.hide()
        self.view, self.model = table(
            ("Mérkőzés", "Bajnokság", "Kezdés", "Eredmény", "Elemzés")
        )
        self.view.setColumnWidth(1, 150)
        self.view.setColumnWidth(2, 132)
        self.view.setColumnWidth(3, 92)
        self.view.setColumnWidth(4, 140)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortRole(Qt.ItemDataRole.UserRole)
        self.view.setModel(self.proxy)
        self.view.setSortingEnabled(True)
        self.view.sortByColumn(2, Qt.SortOrder.AscendingOrder)
        self.view.activated.connect(self.open_selected)
        layout.addWidget(self.view, 1)
        bottom = QHBoxLayout()
        self.count = label("", "muted")
        bottom.addWidget(self.count, 1)
        show = QPushButton("Adatlap megnyitása")
        show.clicked.connect(lambda: self.open_selected(self.view.currentIndex()))
        bottom.addWidget(show)
        layout.addLayout(bottom)

    def change_period(self):
        self.dates.setVisible(self.period.currentData() == "custom")
        self.refresh()

    def change_sort(self, grouped):
        self.view.sortByColumn(1 if grouped else 2, Qt.SortOrder.AscendingOrder)

    def open_selected(self, index):
        if index.isValid():
            self.open_match(self.filtered[self.proxy.mapToSource(index).row()])

    def update_data(self, matches, _demo, *, analyzed=None):
        if self.matches != matches:
            selected = self.league.currentData()
            self.league.blockSignals(True)
            self.league.clear()
            self.league.addItem("Minden bajnokság", None)
            for key in sorted({m.league for m in matches}):
                self.league.addItem(LEAGUES.get(key, (key,))[0], key)
            self.league.setCurrentIndex(max(0, self.league.findData(selected)))
            self.league.blockSignals(False)
        self.matches = matches
        self.analyzed = analyzed or {}
        self.refresh()

    def refresh(self):
        search = self.search.text().casefold().strip()
        scope, league, country = (
            self.period.currentData(),
            self.league.currentData(),
            self.country.currentData(),
        )
        status_filter = self.analysis.currentIndex()
        now = now_utc()
        today = now.astimezone(BUDAPEST).date()
        status_labels = ("", "Elemzés kész", "Nincs elegendő adat", "Még nincs elemzés")
        date_from, date_until = self.start.date().toPython(), self.end.date().toPython()
        horizon = KickoffWindow(scope) if isinstance(scope, int) else None

        def in_period(match):
            if horizon:
                return horizon.contains(match, now)
            if scope == "finished":
                return match.finished
            day = local_day(match)
            if scope == "today":
                return day == today
            if scope == "tomorrow":
                return day == today + timedelta(days=1)
            if scope == "custom":
                return date_from <= day <= date_until
            return True

        rows = []
        self.filtered = []
        for match in self.matches:
            if (league and match.league != league) or (
                country
                and (
                    match.league not in LEAGUES or match.league.split(".")[0] != country
                )
            ):
                continue
            if not in_period(match):
                continue
            name = LEAGUES.get(match.league, (match.league,))[0]
            if (
                search
                not in f"{match.home} {match.away} {match.league} {name}".casefold()
            ):
                continue
            index = (
                1
                if self.analyzed.get(match.id)
                else 2
                if match.id in self.analyzed
                else 3
            )
            if status_filter and index != status_filter:
                continue
            self.filtered.append(match)
            start = display_time(match)
            if scope in {"all", "finished", "custom"}:
                start = f"{local_day(match):%Y.%m.%d.} " + (
                    match.kickoff.astimezone(BUDAPEST).strftime("%H:%M")
                    if match.kickoff
                    else "—"
                )
            rows.append(
                (
                    f"{match.home}  –  {match.away}",
                    name,
                    start,
                    f"{match.home_goals}:{match.away_goals}" if match.finished else "—",
                    status_labels[index],
                )
            )
        times = [
            match.kickoff.astimezone(BUDAPEST).isoformat()
            if match.kickoff
            else local_day(match).isoformat() + "T23:59:59"
            for match in self.filtered
        ]
        self.model.replace(rows, sort_values={2: times})
        self.count.setText(
            f"{len(rows)} mérkőzés" if rows else "Nincs a szűrőknek megfelelő mérkőzés."
        )

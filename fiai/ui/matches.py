from PySide6.QtCore import QSortFilterProxyModel, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..sources import LEAGUES
from .widgets import heading, label, table, upcoming


class MatchesPage(QWidget):
    def __init__(self, open_match):
        super().__init__()
        self.open_match = open_match
        self.matches = []
        self.filtered = []
        layout = QVBoxLayout(self)
        heading(layout, "Mérkőzések", "Keresés csapat vagy bajnokság szerint")
        controls = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Csapat vagy liga…")
        self.search.textChanged.connect(self.refresh)
        controls.addWidget(self.search, 1)
        self.period = QComboBox()
        self.period.addItems(["Következő 72 óra", "Minden mérkőzés", "Végeredmények"])
        self.period.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.period)
        layout.addLayout(controls)
        self.view, self.model = table(
            ("Mérkőzés", "Liga", "Dátum", "Eredmény", "Forrás")
        )
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortRole(Qt.ItemDataRole.UserRole)
        self.view.setModel(self.proxy)
        self.view.setSortingEnabled(True)
        self.view.sortByColumn(2, Qt.SortOrder.DescendingOrder)
        self.view.doubleClicked.connect(self.open_selected)
        layout.addWidget(self.view)
        bottom = QHBoxLayout()
        self.count = label("", "muted")
        bottom.addWidget(self.count, 1)
        show = QPushButton("Adatlap megnyitása")
        show.clicked.connect(lambda: self.open_selected(self.view.currentIndex()))
        bottom.addWidget(show)
        layout.addLayout(bottom)

    def open_selected(self, index):
        if index.isValid():
            self.open_match(self.filtered[self.proxy.mapToSource(index).row()])

    def update_data(self, matches, _demo):
        self.matches = matches
        self.refresh()

    def refresh(self):
        search = self.search.text().casefold().strip()
        scope = self.period.currentIndex()
        matches = upcoming(self.matches) if scope == 0 else self.matches
        self.filtered = [
            m
            for m in matches
            if (scope != 2 or m.finished)
            and search
            in f"{m.home} {m.away} {m.league} {LEAGUES.get(m.league, ('',))[0]}".casefold()
        ]
        self.model.replace(
            [
                (
                    f"{m.home}  –  {m.away}",
                    LEAGUES.get(m.league, (m.league,))[0],
                    m.kickoff.astimezone().strftime("%Y-%m-%d %H:%M")
                    if m.kickoff
                    else m.day.isoformat(),
                    f"{m.home_goals}:{m.away_goals}" if m.finished else "—",
                    m.source,
                )
                for m in self.filtered
            ]
        )
        self.count.setText(f"{len(self.filtered)} mérkőzés")

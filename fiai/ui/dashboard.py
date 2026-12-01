from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ..sources import LEAGUES
from ..time_ranges import BUDAPEST, local_day, now_utc
from .widgets import display_time, heading, label, table, upcoming


class Dashboard(QWidget):
    def __init__(self, navigate, open_match, open_recent, sync):
        super().__init__()
        self.fixtures = []
        self.recent = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        heading(layout, "Áttekintés")
        self.state = label("A mérkőzések figyelése szünetel.", "muted")
        layout.addWidget(self.state)

        metrics = QHBoxLayout()
        self.metrics = []
        for title in (
            "Mai mérkőzések",
            "Közelgő mérkőzések",
            "Számolt elemzések",
            "Utolsó adatfrissítés",
        ):
            column = QVBoxLayout()
            column.setSpacing(4)
            column.addWidget(label(title, "muted"))
            value = label("—", "metric")
            column.addWidget(value)
            metrics.addLayout(column, 1)
            self.metrics.append(value)
        layout.addLayout(metrics)

        line = QFrame()
        line.setObjectName("divider")
        layout.addWidget(line)
        title = QHBoxLayout()
        title.addWidget(label("Közelgő mérkőzések", "section"), 1)
        find = QPushButton("Mérkőzés keresése")
        find.clicked.connect(lambda: navigate("matches"))
        title.addWidget(find)
        layout.addLayout(title)
        self.view, self.model = table(("Mérkőzés", "Kezdés", "Bajnokság", "Elemzés"))
        for index, width in enumerate((320, 132, 130, 120)):
            self.view.setColumnWidth(index, width)
        self.view.clicked.connect(lambda index: open_match(self.fixtures[index.row()]))
        self.view.activated.connect(
            lambda index: open_match(self.fixtures[index.row()])
        )
        layout.addWidget(self.view, 3)
        self.empty = label("", "muted")
        layout.addWidget(self.empty)

        bottom = QHBoxLayout()
        bottom.addWidget(label("Legutóbbi elemzések", "section"), 1)
        for text, action in (
            ("Új szimuláció", lambda: navigate("slips")),
            ("AI megkérdezése", lambda: navigate("chat")),
            ("Adatfrissítés", sync),
        ):
            button = QPushButton(text)
            button.clicked.connect(action)
            bottom.addWidget(button)
        layout.addLayout(bottom)
        self.recent_view, self.recent_model = table(("Mérkőzés", "Kezdés", "Elemzés"))
        self.recent_view.clicked.connect(
            lambda index: open_recent(self.recent[index.row()])
        )
        self.recent_view.activated.connect(
            lambda index: open_recent(self.recent[index.row()])
        )
        layout.addWidget(self.recent_view, 2)
        self.recent_empty = label("A megnyitott elemzések itt jelennek meg.", "muted")
        layout.addWidget(self.recent_empty)
        layout.addStretch()

    def update_data(self, matches, demo, *, analyzed=None, last_sync=None):
        analyzed = analyzed or {}
        fixtures = upcoming(matches)
        self.fixtures = fixtures[:20]
        today = now_utc().astimezone(BUDAPEST).date()
        self.recent = [m for m in reversed(tuple(analyzed.values())) if m is not None][
            :10
        ]
        for metric, value in zip(
            self.metrics,
            (
                sum(local_day(m) == today for m in matches),
                len(fixtures),
                sum(m is not None for m in analyzed.values()),
                last_sync or "—",
            ),
        ):
            metric.setText(str(value))
        self.model.replace(
            [
                (
                    f"{m.home}  –  {m.away}",
                    display_time(m),
                    LEAGUES.get(m.league, (m.league,))[0],
                    "Elemzés kész" if analyzed.get(m.id) else "Megnyitható",
                )
                for m in self.fixtures
            ]
        )
        self.recent_model.replace(
            [
                (f"{m.home}  –  {m.away}", display_time(m), "Elemzés kész")
                for m in self.recent
            ]
        )
        self.empty.setText(
            "Nincs közelgő mérkőzés a tárolt adatokban." if not self.fixtures else ""
        )
        self.empty.setVisible(not self.fixtures)
        self.view.setVisible(bool(self.fixtures))
        self.view.setMaximumHeight(41 + 44 * max(3, min(len(self.fixtures), 10)))
        self.recent_view.setVisible(bool(self.recent))
        self.recent_view.setMaximumHeight(41 + 44 * max(1, min(len(self.recent), 6)))
        self.recent_empty.setVisible(not self.recent)

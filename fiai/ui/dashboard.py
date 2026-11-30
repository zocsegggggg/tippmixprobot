from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .widgets import Pitch, display_time, heading, label, panel, table, upcoming


class Dashboard(QWidget):
    def __init__(self, navigate, open_match):
        super().__init__()
        self.open_match = open_match
        self.fixtures = []
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        heading(layout, "Áttekintés")
        hero = QWidget()
        grid = QGridLayout(hero)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.addWidget(Pitch(), 0, 0)
        overlay = QWidget()
        overlay.setObjectName("heroOverlay")
        overlay.setStyleSheet("QWidget#heroOverlay {background: transparent;}")
        hero_layout = QVBoxLayout(overlay)
        hero_layout.setContentsMargins(23, 13, 20, 13)
        hero_layout.setSpacing(5)
        self.hero_tag = label("MÉRKŐZÉSFIGYELŐ", "heroTag")
        hero_layout.addWidget(self.hero_tag)
        hero_layout.addWidget(label("Következő 72 óra", "heroTitle"))
        self.hero_note = label("", "muted")
        hero_layout.addWidget(self.hero_note)
        button = QPushButton("Mérkőzések megnyitása  →")
        button.setObjectName("primary")
        button.clicked.connect(lambda: navigate("matches"))
        hero_layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        hero_layout.addStretch()
        grid.addWidget(overlay, 0, 0)
        layout.addWidget(hero)

        metrics = QHBoxLayout()
        self.metrics = []
        for title, footer in (
            ("KÖZELGŐ", "72 órás ablak"),
            ("EREDMÉNYEK", "Tárolt végeredmények"),
            ("SOROZATOK", "Az aktuális adatnézetben"),
            ("ADATFORRÁSOK", "Az aktuális adatnézetben"),
        ):
            card, content = panel()
            content.addWidget(label(title, "eyebrow"))
            value = label("0", "metric")
            content.addWidget(value)
            content.addWidget(label(footer, "muted"))
            metrics.addWidget(card, 1)
            self.metrics.append(value)
        layout.addLayout(metrics)

        lower = QHBoxLayout()
        fixtures, fixture_layout = panel()
        fixture_layout.addWidget(label("Közelgő mérkőzések", "section"))
        self.empty = label("", "muted")
        fixture_layout.addWidget(self.empty)
        self.view, self.model = table(("Mérkőzés", "Kezdés", "Liga"))
        self.view.setColumnWidth(1, 145)
        self.view.setColumnWidth(2, 115)
        self.view.doubleClicked.connect(
            lambda index: self.open_match(self.fixtures[index.row()])
        )
        fixture_layout.addWidget(self.view)
        lower.addWidget(fixtures, 7)

        info, info_layout = panel()
        info.setMinimumWidth(220)
        info_layout.addWidget(label("Adatállapot", "section"))
        self.mode = label("", "mode")
        info_layout.addWidget(self.mode)
        self.source = label("", "muted")
        self.source.setWordWrap(True)
        info_layout.addWidget(self.source)
        info_layout.addStretch()
        manage = QPushButton("Adatforrások  →")
        manage.clicked.connect(lambda: navigate("sources"))
        info_layout.addWidget(manage, 0, Qt.AlignmentFlag.AlignLeft)
        lower.addWidget(info, 3)
        layout.addLayout(lower, 1)

    def update_data(self, matches, demo):
        entries = upcoming(matches)
        self.fixtures = entries[:20]
        self.hero_note.setText(
            f"{len(entries)} mérkőzés · időpont nélküli események külön jelölve"
        )
        for metric, value in zip(
            self.metrics,
            (
                len(entries),
                sum(m.finished for m in matches),
                len({m.league for m in matches}),
                len({m.source for m in matches}),
            ),
        ):
            metric.setText(str(value))
        self.model.replace(
            [
                (f"{m.home}  –  {m.away}", display_time(m), m.league)
                for m in self.fixtures
            ]
        )
        self.empty.setText(
            "Ebben az időablakban nincs tárolt mérkőzés."
            if not entries
            else "Az adatlap dupla kattintással nyitható meg."
        )
        self.mode.setText("DEMO · SZIMULÁLT ADATOK" if demo else "VALÓS ADATOK")
        latest = max((m.day for m in matches if m.finished), default=None)
        if demo:
            self.source.setText("Fiktív csapatok és generált eredmények.")
        elif latest:
            self.source.setText(f"Legutóbbi tárolt végeredmény: {latest:%Y.%m.%d.}")
        else:
            self.source.setText(
                "Importálj CSV-t vagy frissítsd az OpenFootball adatait az Adatforrások oldalon."
            )

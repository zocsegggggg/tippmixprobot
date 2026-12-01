from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from .widgets import heading, label


class HelpPage(QWidget):
    def __init__(self, navigate):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        heading(
            layout,
            "Súgó",
            "A program fő funkciói és a megjelenített számok értelmezése.",
        )
        for title, description, page in (
            (
                "Mérkőzés megnyitása",
                "Válassz dátumot vagy keress a csapat nevére. Az adatlap a tárolt eredményekből áll össze.",
                "matches",
            ),
            (
                "Szelvényszimuláció",
                "Válassz időhorizontot, eseményszámot, kockázati és odds-határt. A modellezett fair odds a becsült esély reciproka.",
                "slips",
            ),
            (
                "Előrejelzések értékelése",
                "A statisztika elkülöníti az előre eltárolt becsléseket és az utólagos történelmi tesztet.",
                "performance",
            ),
            (
                "Helyi AI",
                "Indítsd el az Ollamát a számítógépen, és válassz letöltött helyi modellt.",
                "chat",
            ),
        ):
            row = QHBoxLayout()
            text = QVBoxLayout()
            text.addWidget(label(title, "section"))
            note = label(description, "muted")
            note.setWordWrap(True)
            text.addWidget(note)
            row.addLayout(text, 1)
            button = QPushButton("Megnyitás")
            button.setAccessibleName(title)
            button.clicked.connect(lambda _, key=page: navigate(key))
            row.addWidget(button)
            layout.addLayout(row)
        layout.addStretch()

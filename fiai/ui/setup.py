import psutil
from PySide6.QtWidgets import QCheckBox, QComboBox, QVBoxLayout, QWizard, QWizardPage

from ..sources import LEAGUES
from .widgets import STYLE, label


class SetupWizard(QWizard):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Football Intelligence AI · első indítás")
        self.resize(590, 365)

        page = self.page_with_text(
            "Üdvözlünk a FIAI-ban",
            "A demó internetkapcsolat nélkül kipróbálható. A valós nézetben saját CSV-t és "
            "az OpenFootball nyilvános mérkőzésadatait használhatod.",
        )
        self.mode = QComboBox()
        self.mode.addItems(["Demóadatok", "Valós adatok"])
        page.addWidget(self.mode)

        ram = psutil.virtual_memory().total / 1024**3
        model = "qwen2.5:1.5b" if ram < 16 else "qwen2.5:7b"
        self.page_with_text(
            "Helyi mesterséges intelligencia",
            f"{psutil.cpu_count()} logikai CPU-szál, {ram:.1f} GiB memória. "
            f"Kipróbálható helyi modell: {model}. Az Ollama telepítése és a modell letöltése "
            "opcionális. A lépéseket a README ismerteti.",
        )

        page = self.page_with_text(
            "Bajnokság és frissítés",
            "Az OpenFootball az aktuális és az előző szezon közzétett adatait szolgáltatja.",
        )
        self.league = QComboBox()
        for code, (name, _) in LEAGUES.items():
            self.league.addItem(name, code)
        page.addWidget(self.league)
        self.monitor = QCheckBox("Óránkénti OpenFootball-frissítés valós módban")
        page.addWidget(self.monitor)

    def page_with_text(self, title, text):
        page = QWizardPage()
        page.setTitle(title)
        layout = QVBoxLayout(page)
        note = label(text, "muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.addPage(page)
        return layout

    def accept(self):
        self.store.set_setting("demo", self.mode.currentIndex() == 0)
        self.store.set_setting("league", self.league.currentData())
        self.store.set_setting("monitor", self.monitor.isChecked())
        self.store.set_setting("onboarded", True)
        super().accept()

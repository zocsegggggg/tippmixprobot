import psutil
from PySide6.QtWidgets import QCheckBox, QComboBox, QVBoxLayout, QWizard, QWizardPage

from ..sources import LEAGUES
from .design import stylesheet
from .widgets import label


class SetupWizard(QWizard):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setStyleSheet(stylesheet(store.setting("theme", "dark")))
        self.setWindowTitle("Football Intelligence AI · első indítás")
        self.setButtonText(QWizard.WizardButton.FinishButton, "Program indítása")
        self.setButtonText(QWizard.WizardButton.NextButton, "Tovább")
        self.setButtonText(QWizard.WizardButton.BackButton, "Vissza")
        self.setButtonText(QWizard.WizardButton.CancelButton, "Bezárás")
        self.resize(600, 370)

        page = self.page_with_text(
            "Üdvözlünk a FIAI-ban",
            "A demót internetkapcsolat nélkül kipróbálhatod. A valós nézetbe az OpenFootball "
            "közzétett mérkőzései és saját CSV-fájljaid tölthetők be.",
        )
        self.mode = QComboBox()
        self.mode.addItems(["Demóadatok", "Valós adatok"])
        page.addWidget(self.mode)
        ram = psutil.virtual_memory().total / 1024**3
        free = psutil.disk_usage(str(store.path.parent)).free / 1024**3
        self.page_with_text(
            "Számítógép ellenőrzése",
            f"{psutil.cpu_count()} logikai CPU-szál · {ram:.1f} GiB RAM · {free:.1f} GiB szabad hely.",
        )

        model, size = (
            ("qwen2.5:1.5b", "kb. 1 GB") if ram < 16 else ("qwen2.5:7b", "kb. 4,7 GB")
        )
        self.page_with_text(
            "Helyi AI",
            f"Ajánlott modell: {model} ({size} tárhely). Az Ollama beállítása opcionális. "
            "Játék mellett a kisebb modell kevesebb memóriát igényel. A telepítés lépéseit a README tartalmazza.",
        )
        page = self.page_with_text(
            "Figyelt bajnokságok",
            "Az OpenFootball az aktuális és az előző szezon közzétett adatait szolgáltatja. "
            "A magyar bajnokság CSV-fájlból importálható.",
        )
        self.league = QComboBox()
        self.league.addItem("Öt támogatott európai liga", "all")
        for code, (name, _) in LEAGUES.items():
            self.league.addItem(name, code)
        page.addWidget(self.league)
        self.monitor = QCheckBox("Óránkénti OpenFootball-frissítés valós módban")
        page.addWidget(self.monitor)
        self.page_with_text(
            "Indítás",
            "A kezdőlapon megtalálod a mérkőzéseket, a szelvénygenerátort és az adatfrissítést. "
            "A beállításokat később bármikor módosíthatod.",
        )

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
        monitored = self.league.currentData()
        self.store.set_setting("league", "en.1" if monitored == "all" else monitored)
        self.store.set_setting("monitor_all", monitored == "all")
        self.store.set_setting("monitor", self.monitor.isChecked())
        self.store.set_setting("onboarded", True)
        super().accept()

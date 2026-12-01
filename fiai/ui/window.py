import logging
from datetime import datetime

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from ..demo import demo_matches
from .analysis import AnalysisPage
from .archive import ArchivePage
from .design import icon as nav_icon, stylesheet
from .generator import GeneratorPage
from .help import HelpPage
from .chat import ChatPage
from .dashboard import Dashboard
from .matches import MatchesPage
from .system import PerformancePage, SourcesPage, SystemPage
from .widgets import label

LOGGER = logging.getLogger(__name__)
PAGES = (
    ("dashboard", "Kezdőlap"),
    ("matches", "Mérkőzések"),
    ("slips", "Szelvénygenerátor"),
    ("archive", "Mentett szelvények"),
    ("chat", "AI asszisztens"),
    ("performance", "Statisztikák"),
    ("sources", "Adatforrások"),
    ("system", "Beállítások"),
    ("help", "Súgó"),
)
LABELS = dict(PAGES) | {"analysis": "Mérkőzésadatlap"}


class JobSignals(QObject):
    succeeded = Signal(object)
    failed = Signal(str)
    chunk = Signal(str)


class Job(QRunnable):
    def __init__(self, function, stream):
        super().__init__()
        self.function = function
        self.stream = stream
        self.signals = JobSignals()

    def run(self):
        try:
            value = (
                self.function(self.signals.chunk.emit)
                if self.stream
                else self.function()
            )
        except Exception as error:
            LOGGER.exception("Háttérfeladat hibája")
            self.signals.failed.emit(str(error))
        else:
            self.signals.succeeded.emit(value)


class Window(QMainWindow):
    def __init__(self, store, icon: QIcon):
        super().__init__()
        self.store = store
        self.demo = store.setting("demo", True)
        self.matches = []
        self.analyzed = {}
        self.theme = store.setting("theme", "dark")
        self.active = None
        self.exiting = False
        self.thread_pool = QThreadPool(self)
        self.thread_pool.setMaxThreadCount(1)
        self.setWindowTitle("Football Intelligence AI 2.0")
        self.setWindowIcon(icon)
        self.setStyleSheet(stylesheet(self.theme))
        self.setMinimumSize(960, 620)
        self.resize(1240, 740)
        root, main = QWidget(), QWidget()
        self.setCentralWidget(root)
        body = QHBoxLayout(root)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.sidebar = QWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(228)
        nav = QVBoxLayout(self.sidebar)
        nav.setContentsMargins(12, 20, 12, 16)
        nav.setSpacing(4)
        self.brand = label("  FIAI", "brand")
        nav.addWidget(self.brand)
        self.subtitle = label("  Football Intelligence", "muted")
        nav.addWidget(self.subtitle)
        nav.addSpacing(24)
        self.buttons = {}
        self.group = QButtonGroup(self)
        for index, (key, title) in enumerate(PAGES):
            if index == 6:
                nav.addSpacing(16)
            button = QPushButton(" " + title)
            button.setIcon(nav_icon(key, self.theme))
            button.setObjectName("nav")
            button.setCheckable(True)
            button.setToolTip(title)
            button.setAccessibleName(title)
            button.clicked.connect(lambda _, key=key: self.navigate(key))
            self.group.addButton(button)
            nav.addWidget(button)
            self.buttons[key] = button
        nav.addStretch()
        self.local = label("  Helyi AI · nincs ellenőrizve", "muted")
        nav.addWidget(self.local)
        self.monitor = label("", "muted")
        nav.addWidget(self.monitor)
        body.addWidget(self.sidebar)
        body.addWidget(main, 1)
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        toolbar = QWidget()
        toolbar.setObjectName("toolbar")
        top = QHBoxLayout(toolbar)
        top.setContentsMargins(24, 8, 24, 8)
        toolbar.setMinimumHeight(56)
        collapse = QPushButton()
        self.collapse = collapse
        collapse.setIcon(nav_icon("menu", self.theme))
        collapse.setObjectName("quiet")
        collapse.setAccessibleName("Navigáció összecsukása")
        collapse.clicked.connect(self.toggle_navigation)
        top.addWidget(collapse)
        self.breadcrumb = label("", "muted")
        top.addWidget(self.breadcrumb, 1)
        self.mode = QComboBox()
        self.mode.addItems(["Demóadatok", "Valós adatok"])
        self.mode.setCurrentIndex(0 if self.demo else 1)
        self.mode.currentIndexChanged.connect(self.change_mode)
        top.addWidget(self.mode)
        main_layout.addWidget(toolbar)
        padding = QWidget()
        content = QVBoxLayout(padding)
        content.setContentsMargins(24, 20, 24, 20)
        self.stack = QStackedWidget()
        content.addWidget(self.stack)
        main_layout.addWidget(padding, 1)
        self.pages = {
            "dashboard": Dashboard(
                self.navigate,
                self.open_match,
                self.open_match,
                self.sync_from_dashboard,
            ),
            "matches": MatchesPage(self.open_match),
            "analysis": AnalysisPage(store, self.submit, self.add_leg),
            "slips": GeneratorPage(store, self.submit, self.update_archive),
            "archive": ArchivePage(store, self.submit),
            "chat": ChatPage(store, self.submit, self.chat_context, self.set_ai_status),
            "performance": PerformancePage(store, self.submit),
            "sources": SourcesPage(store, self.submit, self.refresh, self.set_monitor),
            "system": SystemPage(
                store, self.submit, self.set_monitor, self.set_theme, self.set_level
            ),
            "help": HelpPage(self.navigate),
        }
        for page in self.pages.values():
            self.stack.addWidget(page)
        self.status = QLabel("Készen áll")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.statusBar().addWidget(self.status, 1)
        self.statusBar().addPermanentWidget(label("2.0", "muted"))
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("Football Intelligence AI")
        menu = QMenu(self)
        menu.addAction("Megnyitás", self.showNormal)
        menu.addAction("Kilépés", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.showNormal()
            if reason == QSystemTrayIcon.ActivationReason.Trigger
            else None
        )
        if self.tray.isSystemTrayAvailable():
            self.tray.show()
        else:
            self.pages["system"].tray.setEnabled(False)
            self.pages["system"].tray.setToolTip(
                "Az operációs rendszer tálcája nem elérhető."
            )
        full = QAction("Teljes képernyő", self)
        full.setShortcut("F11")
        full.triggered.connect(
            lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen()
        )
        self.addAction(full)
        self.refresh_timer = QTimer(self, interval=3600 * 1000)
        self.refresh_timer.timeout.connect(self.pages["sources"].sync_automatic)
        self.stats_timer = QTimer(self, interval=3000)
        self.stats_timer.timeout.connect(self.pages["system"].update_stats)
        self.stats_timer.start()
        self.clock_timer = QTimer(self, interval=60000)
        self.clock_timer.timeout.connect(self.update_upcoming)
        self.clock_timer.start()
        self.set_level(store.setting("advanced", False))
        self.refresh()
        self.navigate("dashboard")
        self.set_monitor()
        if self.refresh_timer.isActive():
            QTimer.singleShot(300, self.pages["sources"].sync_automatic)

    def toggle_navigation(self):
        collapsed = self.sidebar.width() > 64
        self.sidebar.setFixedWidth(64 if collapsed else 228)
        for key, title in PAGES:
            self.buttons[key].setText("" if collapsed else " " + title)
        for item in (self.subtitle, self.local, self.monitor):
            item.setVisible(not collapsed)
        self.collapse.setToolTip(
            "Navigáció kibontása" if collapsed else "Navigáció összecsukása"
        )

    def navigate(self, key):
        self.stack.setCurrentWidget(self.pages[key])
        self.buttons[key if key in self.buttons else "matches"].setChecked(True)
        self.breadcrumb.setText(LABELS[key])

    def set_theme(self, theme):
        self.theme = theme
        self.setStyleSheet(stylesheet(theme))
        for key, button in self.buttons.items():
            button.setIcon(nav_icon(key, theme))
        self.collapse.setIcon(nav_icon("menu", theme))

    def set_level(self, advanced):
        for key in ("analysis", "performance", "system"):
            self.pages[key].set_advanced(advanced)

    def set_ai_status(self, available):
        self.local.setText(
            "  Helyi AI · elérhető" if available else "  Helyi AI · nem elérhető"
        )

    def sync_from_dashboard(self):
        self.navigate("sources")
        self.pages["sources"].sync()

    def update_archive(self):
        self.pages["archive"].update_data(self.matches, self.demo)

    def change_mode(self, index):
        self.demo = index == 0
        self.store.set_setting("demo", self.demo)
        self.refresh()
        self.set_monitor()

    def set_monitor(self):
        enabled = self.store.setting("monitor", False)
        gaming = self.store.setting("gaming", False)
        if gaming:
            self.pages["chat"].cancelled.set()
            self.pages["slips"].cancelled.set()
        self.stats_timer.setInterval(12000 if gaming else 3000)
        if enabled and not self.demo and not gaming:
            self.refresh_timer.start()
            self.monitor.setText("  Figyelés aktív")
        else:
            self.refresh_timer.stop()
            self.monitor.setText("  Gaming Mode" if gaming else "  Figyelés szünetel")
        self.pages["dashboard"].state.setText(
            "A mérkőzések figyelése aktív."
            if self.refresh_timer.isActive()
            else "A mérkőzések figyelése szünetel."
        )

    def refresh(self):
        self.matches = demo_matches() if self.demo else self.store.matches()
        current = {row.id: row for row in self.matches}
        self.analyzed = {
            key: current[key] if value else None
            for key, value in self.analyzed.items()
            if key in current
        }
        if not self.demo:
            for record in reversed(self.store.forecast_results()):
                key = record["match_id"]
                if key in current and key not in self.analyzed:
                    self.analyzed[key] = current[key]
        for key in ("analysis", "slips", "performance", "archive"):
            self.pages[key].update_data(self.matches, self.demo)
        self.update_upcoming()

    def update_upcoming(self):
        self.pages["dashboard"].update_data(
            self.matches,
            self.demo,
            analyzed=self.analyzed,
            last_sync=self.store.setting("last_source_sync"),
        )
        self.pages["matches"].update_data(
            self.matches, self.demo, analyzed=self.analyzed
        )

    def open_match(self, match):
        self.pages["analysis"].show_match(match)
        self.analyzed.pop(match.id, None)
        self.analyzed[match.id] = match if self.pages["analysis"].result else None
        self.pages["performance"].update_data(self.matches, self.demo)
        self.update_upcoming()
        self.navigate("analysis")

    def add_leg(self, match, market):
        self.pages["slips"].add_leg(match, market)
        self.navigate("slips")

    def chat_context(self, question):
        analysis = self.pages["analysis"]
        mode = "SZIMULÁLT DEMÓ" if self.demo else "VALÓS ADATNÉZET"
        return mode, analysis.registry(question)

    def activity(self, message):
        self.status.setText(message)
        self.pages["system"].log.appendPlainText(
            f"{datetime.now():%H:%M:%S}  {message}"
        )
        LOGGER.info("%s", message)

    def submit(
        self,
        title,
        function,
        success=None,
        *,
        stream=None,
        finished=None,
        notification=False,
        on_error=None,
        intensive=False,
    ):
        if intensive and self.store.setting("gaming", False):
            message = (
                "A feladat Gaming Mode-ban szünetel. A Beállításokban indíthatod újra."
            )
            self.activity(message)
            if on_error:
                on_error(message)
            return False
        if self.active is not None:
            self.status.setText(
                "Az előző feladat még fut. Próbáld újra a befejezése után."
            )
            return False

        def finish(value, error):
            self.active = None
            try:
                if error:
                    self.activity(f"{title} · {value}")
                    if on_error:
                        on_error(value)
                else:
                    self.activity(f"{title} · befejezve")
                    message = success(value) if success else None
                    if (
                        notification
                        and message
                        and self.store.setting("notifications", False)
                        and not self.store.setting("gaming", False)
                        and self.tray.isVisible()
                    ):
                        self.tray.showMessage(title, message)
            except Exception as exc:
                LOGGER.exception("Feladat utófeldolgozási hiba")
                self.activity(f"{title} · {exc}")
            finally:
                if finished:
                    finished()
                if self.exiting:
                    QTimer.singleShot(0, self.close)

        job = Job(function, stream)
        self.active = job
        job.signals.succeeded.connect(
            lambda value: finish(value, False), Qt.ConnectionType.QueuedConnection
        )
        job.signals.failed.connect(
            lambda value: finish(value, True), Qt.ConnectionType.QueuedConnection
        )
        if stream:
            job.signals.chunk.connect(stream, Qt.ConnectionType.QueuedConnection)
        self.activity(f"{title} · fut")
        self.thread_pool.start(job)
        return True

    def quit(self):
        self.exiting = True
        self.close()

    def closeEvent(self, event):
        if (
            self.tray.isVisible()
            and self.store.setting("keep_tray", False)
            and not self.exiting
        ):
            self.hide()
            event.ignore()
        elif self.active is not None:
            self.exiting = True
            self.pages["chat"].cancelled.set()
            self.pages["slips"].cancelled.set()
            self.status.setText("Kilépés a háttérfeladat befejezésekor…")
            event.ignore()
        else:
            self.tray.hide()
            event.accept()

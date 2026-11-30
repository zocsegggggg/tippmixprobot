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
from .analysis import AnalysisPage, SlipsPage
from .chat import ChatPage
from .dashboard import Dashboard
from .matches import MatchesPage
from .system import PerformancePage, SourcesPage, SystemPage
from .widgets import STYLE, label

LOGGER = logging.getLogger(__name__)
PAGES = (
    ("dashboard", "Áttekintés", "▦"),
    ("matches", "Mérkőzések", "◉"),
    ("analysis", "Elemzés", "≋"),
    ("slips", "Szelvényszimuláció", "▤"),
    ("chat", "AI asszisztens", "✦"),
    ("performance", "Modellteljesítmény", "↗"),
    ("sources", "Adatforrások", "⇄"),
    ("system", "Rendszer", "⚙"),
)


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
        self.active = None
        self.exiting = False
        self.thread_pool = QThreadPool(self)
        self.thread_pool.setMaxThreadCount(1)
        self.setWindowTitle("Football Intelligence AI")
        self.setWindowIcon(icon)
        self.setStyleSheet(STYLE)
        self.setMinimumSize(1050, 675)
        self.resize(1280, 790)
        root, main = QWidget(), QWidget()
        self.setCentralWidget(root)
        body = QHBoxLayout(root)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.sidebar = QWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(228)
        nav = QVBoxLayout(self.sidebar)
        nav.setContentsMargins(13, 17, 13, 15)
        nav.setSpacing(7)
        brand = label("FIAI", "brand")
        nav.addWidget(brand)
        self.subtitle = label("FOOTBALL INTELLIGENCE", "eyebrow")
        nav.addWidget(self.subtitle)
        nav.addSpacing(17)
        self.buttons = {}
        self.group = QButtonGroup(self)
        for key, title, glyph in PAGES:
            button = QPushButton(f"{glyph}    {title}")
            button.setObjectName("nav")
            button.setCheckable(True)
            button.setToolTip(title)
            button.setAccessibleName(title)
            button.clicked.connect(lambda _, key=key: self.navigate(key))
            self.group.addButton(button)
            nav.addWidget(button)
            self.buttons[key] = button
        nav.addStretch()
        self.local = label("●  Helyi adatbázis", "muted")
        nav.addWidget(self.local)
        body.addWidget(self.sidebar)
        body.addWidget(main, 1)
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        toolbar = QWidget()
        toolbar.setObjectName("toolbar")
        top = QHBoxLayout(toolbar)
        top.setContentsMargins(17, 8, 18, 8)
        collapse = QPushButton("☰")
        collapse.setAccessibleName("Navigáció összecsukása")
        collapse.clicked.connect(self.toggle_navigation)
        top.addWidget(collapse)
        self.breadcrumb = label("", "muted")
        top.addWidget(self.breadcrumb, 1)
        self.monitor = label("", "muted")
        top.addWidget(self.monitor)
        self.mode = QComboBox()
        self.mode.addItems(["Demóadatok", "Valós adatok"])
        self.mode.setCurrentIndex(0 if self.demo else 1)
        self.mode.currentIndexChanged.connect(self.change_mode)
        top.addWidget(self.mode)
        main_layout.addWidget(toolbar)
        padding = QWidget()
        content = QVBoxLayout(padding)
        content.setContentsMargins(15, 8, 15, 12)
        self.stack = QStackedWidget()
        content.addWidget(self.stack)
        main_layout.addWidget(padding, 1)
        self.pages = {
            "dashboard": Dashboard(self.navigate, self.open_match),
            "matches": MatchesPage(self.open_match),
            "analysis": AnalysisPage(store, self.submit, self.add_leg),
            "slips": SlipsPage(store, self.submit),
            "chat": ChatPage(store, self.submit, self.chat_context),
            "performance": PerformancePage(store, self.submit),
            "sources": SourcesPage(store, self.submit, self.refresh, self.set_monitor),
            "system": SystemPage(store, self.submit, self.set_monitor),
        }
        for page in self.pages.values():
            self.stack.addWidget(page)
        self.status = QLabel("Készen áll")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.statusBar().addWidget(self.status, 1)
        self.statusBar().addPermanentWidget(label("FIAI  ·  0.1.0", "muted"))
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
        self.refresh_timer.timeout.connect(self.pages["sources"].sync)
        self.stats_timer = QTimer(self, interval=3000)
        self.stats_timer.timeout.connect(self.pages["system"].update_stats)
        self.stats_timer.start()
        self.clock_timer = QTimer(self, interval=60000)
        self.clock_timer.timeout.connect(self.update_upcoming)
        self.clock_timer.start()
        self.refresh()
        self.navigate("dashboard")
        self.set_monitor()
        if self.refresh_timer.isActive():
            QTimer.singleShot(300, self.pages["sources"].sync)

    def toggle_navigation(self):
        collapsed = self.sidebar.width() > 62
        self.sidebar.setFixedWidth(62 if collapsed else 228)
        for key, title, glyph in PAGES:
            self.buttons[key].setText(glyph if collapsed else f"{glyph}    {title}")
        self.subtitle.setVisible(not collapsed)
        self.local.setVisible(not collapsed)

    def navigate(self, key):
        self.stack.setCurrentWidget(self.pages[key])
        self.buttons[key].setChecked(True)
        self.breadcrumb.setText(next(title for k, title, _ in PAGES if k == key))

    def change_mode(self, index):
        self.demo = index == 0
        self.store.set_setting("demo", self.demo)
        self.refresh()
        self.set_monitor()

    def set_monitor(self):
        enabled = self.store.setting("monitor", False)
        gaming = self.store.setting("gaming", False)
        if enabled and not self.demo and not gaming:
            self.refresh_timer.start()
            self.monitor.setText("●  Figyelés aktív")
        else:
            self.refresh_timer.stop()
            self.monitor.setText("Gaming Mode" if gaming else "Figyelés szünetel")

    def refresh(self):
        if self.demo:
            self.matches = demo_matches()
        else:
            self.matches = self.store.matches()
        for key in ("dashboard", "matches", "analysis", "slips", "performance"):
            self.pages[key].update_data(self.matches, self.demo)

    def update_upcoming(self):
        for key in ("dashboard", "matches"):
            self.pages[key].update_data(self.matches, self.demo)

    def open_match(self, match):
        self.pages["analysis"].show_match(match)
        self.pages["performance"].update_data(self.matches, self.demo)
        self.navigate("analysis")

    def add_leg(self, match, market):
        self.pages["slips"].add_leg(match, market)
        self.navigate("slips")

    def chat_context(self):
        analysis = self.pages["analysis"]
        mode = "SZIMULÁLT DEMÓ" if self.demo else "VALÓS ADATNÉZET"
        return f"{mode}\n{analysis.title.text()}\n{analysis.note.text()}\n{analysis.summary.text()}"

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
    ):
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
                    if notification and message and self.tray.isVisible():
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
            self.status.setText("Kilépés a háttérfeladat befejezésekor…")
            event.ignore()
        else:
            self.tray.hide()
            event.accept()

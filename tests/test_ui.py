import os
from time import monotonic, sleep

from PySide6.QtCore import QThread
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from fiai.config import RESOURCES
from fiai.storage import Store
from fiai.ui.window import Window

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def await_job(app, window):
    end = monotonic() + 12
    while window.active is not None and monotonic() < end:
        app.processEvents()
        sleep(0.005)
    assert window.active is None


def test_desktop_workflow(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = Window(Store(tmp_path / "db.sqlite3"), QIcon(str(RESOURCES / "fiai.png")))
    window.show()
    app.processEvents()
    dashboard = window.pages["dashboard"]
    assert dashboard.model.rowCount() == 3
    for key, nav in window.buttons.items():
        nav.click()
        assert window.stack.currentWidget() is window.pages[key]
    window.open_match(dashboard.fixtures[0])
    analysis = window.pages["analysis"]
    assert analysis.result is not None
    assert analysis.model.rowCount() == 16
    analysis.simulate.click()
    await_job(app, window)
    assert "[" in analysis.model.rows[0][2]
    analysis.view.selectRow(0)
    analysis.add.click()
    generator = window.pages["slips"]
    assert generator.manual.items.count() == 1
    assert "UNKNOWN" in generator.manual.summary.text()
    generator.tabs.setCurrentIndex(0)
    generator.generate()
    await_job(app, window)
    assert generator.model.rowCount() > 0
    assert "függetlenséget" in generator.details.text()
    generator.save_choice()
    archive = window.pages["archive"]
    assert archive.model.rowCount() == 1
    assert archive.model.rows[0][-1] == "Demó"
    archive.check()
    assert "Utolsó ellenőrzés" in archive.note.text()
    archive.low.setValue(100)
    assert archive.model.rowCount() == 0
    archive.low.setValue(1)
    assert archive.model.rowCount() == 1
    performance = window.pages["performance"]
    performance.evaluate()
    await_job(app, window)
    assert performance.cal_model.rowCount() > 0
    seen = []
    assert window.submit(
        "Test",
        lambda: QThread.currentThread() != app.thread(),
        lambda result: seen.append((result, QThread.currentThread() == app.thread())),
    )
    await_job(app, window)
    assert seen == [(True, True)]
    window.mode.setCurrentIndex(1)
    assert not window.matches and dashboard.model.rowCount() == 0
    assert generator.manual.items.count() == 0
    settings = window.pages["system"]
    settings.game.setChecked(True)
    generator.generate()
    assert window.active is None and "Gaming Mode" in generator.summary.text()
    settings.game.setChecked(False)
    settings.level.setCurrentIndex(1)
    assert analysis.advanced and performance.advanced
    window.set_theme("light")
    assert "#fafafa" in window.styleSheet()
    window.toggle_navigation()
    assert window.sidebar.width() == 64
    window.toggle_navigation()
    assert window.sidebar.width() == 228
    window.close()


def test_desktop_window_sizes(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = Window(
        Store(tmp_path / "sizes.sqlite3"), QIcon(str(RESOURCES / "fiai.png"))
    )
    window.show()
    for width, height in ((1366, 768), (1920, 1080), (2560, 1440), (3840, 2160)):
        window.resize(width, height)
        for key in (
            "dashboard",
            "matches",
            "slips",
            "archive",
            "chat",
            "performance",
            "system",
        ):
            window.navigate(key)
            app.processEvents()
            page = window.pages[key]
            assert window.width() == width and window.height() == height
            assert page.width() > 900 and page.height() > 500
    window.close()

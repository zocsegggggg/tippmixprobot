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
    assert window.pages["slips"].items.count() == 1
    assert "UNKNOWN" in window.pages["slips"].summary.text()
    window.pages["slips"].generate()
    await_job(app, window)
    assert window.pages["slips"].items.count() == 2
    assert "függetlenséget" in window.pages["slips"].summary.text()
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
    assert window.pages["slips"].items.count() == 0
    window.close()

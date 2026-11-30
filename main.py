import argparse
import logging
import sqlite3
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QLockFile
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from fiai.config import RESOURCES, data_directory
from fiai.storage import Store
from fiai.ui.setup import SetupWizard
from fiai.ui.window import Window


def launch(app: QApplication, directory: Path, *, smoke=False) -> int:
    directory.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(directory / "fiai.lock"))
    if not lock.tryLock(0):
        raise RuntimeError("Ezt az adatmappát már használja egy másik FIAI-példány.")
    logs = directory / "logs"
    logs.mkdir(exist_ok=True)
    handler = RotatingFileHandler(
        logs / "fiai.log", maxBytes=1024**2, backupCount=3, encoding="utf-8"
    )
    logging.basicConfig(
        level=logging.INFO,
        handlers=[handler],
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    # HTTP request paths can include local model identifiers.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    store = Store(directory / "database" / "fiai.sqlite3")
    icon = QIcon(str(RESOURCES / "fiai.png"))
    app.setWindowIcon(icon)
    if not smoke and not store.setting("onboarded", False):
        SetupWizard(store).exec()
    window = Window(store, icon)
    window.show()
    if smoke:
        app.processEvents()
        if icon.isNull() or not window.matches or not window.isVisible():
            raise RuntimeError("A grafikus indítás ellenőrzése sikertelen.")
        window.open_match(window.pages["dashboard"].fixtures[0])
        if window.pages["analysis"].result is None:
            raise RuntimeError("A demóelemzés indítása sikertelen.")
        app.processEvents()
        window.close()
        logging.shutdown()
        lock.unlock()
        return 0
    return app.exec()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--restore", type=Path, metavar="MENTES")
    args = parser.parse_args()
    if args.restore:
        if args.smoke_test:
            parser.error("--restore és --smoke-test együtt nem használható")
        directory = args.data_dir or data_directory()
        directory.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(directory / "fiai.lock"))
        if not lock.tryLock(0):
            parser.exit(1, "A visszaállítás előtt zárd be a FIAI-t.\n")
        try:
            Store(directory / "database" / "fiai.sqlite3").restore(args.restore)
        except (ValueError, OSError, sqlite3.Error) as error:
            parser.exit(1, f"Visszaállítás sikertelen: {error}\n")
        finally:
            lock.unlock()
        print("A visszaállítás befejeződött.")
        return 0
    app = QApplication([sys.argv[0]])
    app.setApplicationName("Football Intelligence AI")
    try:
        if args.smoke_test:
            with TemporaryDirectory(prefix="fiai-smoke-") as temp:
                return launch(app, Path(temp), smoke=True)
        return launch(app, args.data_dir or data_directory())
    except Exception as exc:
        logging.exception("Alkalmazásindítás sikertelen")
        if not args.smoke_test:
            QMessageBox.critical(
                None, "FIAI · indítási hiba", f"Az alkalmazás nem indult el.\n{exc}"
            )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

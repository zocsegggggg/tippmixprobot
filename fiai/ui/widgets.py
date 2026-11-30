from datetime import datetime, timedelta, timezone

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHeaderView,
    QLabel,
    QTableView,
    QVBoxLayout,
    QWidget,
)

STYLE = """
QWidget {background: #0b0f14; color: #edf2f7; font-family: 'Segoe UI', 'DejaVu Sans'; font-size: 13px;}
QMainWindow, QScrollArea {border: 0;}
QWidget#sidebar {background: #101722; border-right: 1px solid #263142;}
QWidget#toolbar {background: #101722; border-bottom: 1px solid #263142;}
QLabel {background: transparent;}
QLabel#brand {font-size: 24px; font-weight: 800; color: #45df9a;}
QLabel#eyebrow {font-size: 11px; font-weight: 700; color: #91a3b7;}
QLabel#pageTitle {font-size: 30px; font-weight: 750;}
QLabel#section {font-size: 18px; font-weight: 700;}
QLabel#muted {color: #a4b2c3;}
QLabel#metric {font-size: 26px; font-weight: 750; color: #eef5fa;}
QLabel#heroTitle {font-size: 28px; font-weight: 750; color: #f2fff9;}
QLabel#heroTag {font-size: 11px; font-weight: 750; color: #57e7a9;}
QLabel#mode {color: #ffc66d; font-weight: 650;}
QFrame#panel {background: #141d29; border: 1px solid #263142; border-radius: 12px;}
QPushButton {background: #1a2635; color: #edf2f7; border: 1px solid #304255;
    border-radius: 7px; padding: 8px 13px; font-weight: 600;}
QPushButton:hover {background: #25384b;}
QPushButton:focus, QLineEdit:focus, QComboBox:focus {border: 1px solid #51d79c;}
QPushButton:disabled {color: #778597; background: #131c28;}
QPushButton#primary {background: #49d99c; color: #082519; border-color: #49d99c;}
QPushButton#primary:hover {background: #7de9ba;}
QPushButton#primary:disabled {background: #244336; color: #94aca1; border-color: #315345;}
QPushButton#nav {text-align: left; background: transparent; border-color: transparent; padding: 10px;}
QPushButton#nav:hover {background: #182738;}
QPushButton#nav:checked {background: #17352c; color: #69e6ac; border-color: #235541;}
QLineEdit, QComboBox, QPlainTextEdit, QTextEdit, QSpinBox {
    background: #101824; border: 1px solid #29394d; border-radius: 7px; padding: 8px;}
QComboBox QAbstractItemView {background: #182535; selection-background-color: #255041;}
QTableView {background: #111a25; alternate-background-color: #141f2d; border: 1px solid #263142;
    border-radius: 8px; selection-background-color: #254b42; color: #e9eff6;}
QHeaderView::section {background: #1c2a39; color: #b8c7d6; padding: 8px; border: 0; font-weight: 650;}
QStatusBar {color: #a6b5c4; border-top: 1px solid #263142;}
QToolTip {background: #182535; color: white; border: 1px solid #304255;}
"""


def label(text, style=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(style)
    return widget


def panel():
    box = QFrame()
    box.setObjectName("panel")
    layout = QVBoxLayout(box)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(9)
    return box, layout


def heading(layout, name, description=None):
    layout.addWidget(label(name, "pageTitle"))
    if description:
        text = label(description, "muted")
        text.setWordWrap(True)
        layout.addWidget(text)


def display_time(match):
    if match.kickoff:
        return match.kickoff.astimezone().strftime("%m.%d.  %H:%M")
    return f"{match.day:%m.%d.}  ·  időpont nélkül"


def upcoming(matches, *, now=None):
    now = now or datetime.now().astimezone()
    end = (now.astimezone(timezone.utc) + timedelta(hours=72)).astimezone(now.tzinfo)
    return sorted(
        (
            m
            for m in matches
            if not m.finished
            and (
                now <= m.kickoff <= end
                if m.kickoff
                else now.date() <= m.day <= end.date()
            )
        ),
        key=lambda m: (m.day, m.kickoff or datetime.max.replace(tzinfo=timezone.utc)),
    )


class TableModel(QAbstractTableModel):
    def __init__(self, headers):
        super().__init__()
        self.headers = headers
        self.rows = []

    def replace(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.headers)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if index.isValid():
            value = self.rows[index.row()][index.column()]
            if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
                return str(value)
            if role == Qt.ItemDataRole.UserRole:
                return value
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if (
            orientation == Qt.Orientation.Horizontal
            and role == Qt.ItemDataRole.DisplayRole
        ):
            return self.headers[section]
        return None


def table(headers, *, stretch=0):
    model = TableModel(headers)
    view = QTableView()
    view.setModel(model)
    view.setAlternatingRowColors(True)
    view.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
    view.setSelectionMode(QTableView.SelectionMode.SingleSelection)
    view.setShowGrid(False)
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(36)
    header = view.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    return view, model


class Pitch(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(165)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor("#152632"))
        gradient.setColorAt(1, QColor("#103a30"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(gradient)
        p.drawRoundedRect(QRectF(self.rect()), 12, 12)
        w = self.width()
        if w < 600:
            return
        pitch = QRectF(w * 0.56, 20, w * 0.40, self.height() - 40)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#397267"), 1.25))
        p.drawRect(pitch)
        cx, cy = pitch.center().x(), pitch.center().y()
        p.drawLine(int(cx), int(pitch.top()), int(cx), int(pitch.bottom()))
        p.drawEllipse(pitch.center(), 23, 23)
        p.drawRect(QRectF(pitch.left(), cy - 32, 41, 64))
        p.drawRect(QRectF(pitch.right() - 41, cy - 32, 41, 64))
        for x, y in (
            (0.22, 0.30),
            (0.32, 0.64),
            (0.48, 0.45),
            (0.62, 0.62),
            (0.76, 0.35),
        ):
            point = pitch.topLeft()
            point.setX(point.x() + x * pitch.width())
            point.setY(point.y() + y * pitch.height())
            p.setBrush(QColor("#245e50"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(point, 12, 12)
            p.setBrush(QColor("#58dfa4"))
            p.drawEllipse(point, 4, 4)

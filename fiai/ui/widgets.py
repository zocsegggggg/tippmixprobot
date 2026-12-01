from datetime import datetime, timezone

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from ..time_ranges import BUDAPEST, KickoffWindow, local_day, now_utc

from PySide6.QtWidgets import (
    QFrame,
    QHeaderView,
    QLabel,
    QTableView,
    QVBoxLayout,
)


def label(text, style=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(style)
    return widget


def panel():
    box = QFrame()
    box.setObjectName("panel")
    layout = QVBoxLayout(box)
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setSpacing(8)
    return box, layout


def heading(layout, name, description=None):
    layout.addWidget(label(name, "pageTitle"))
    if description:
        text = label(description, "muted")
        text.setWordWrap(True)
        layout.addWidget(text)


def display_time(match):
    if match.kickoff:
        return match.kickoff.astimezone(BUDAPEST).strftime("%m.%d.  %H:%M")
    return f"{match.day:%m.%d.}  ·  időpont nélkül"


def upcoming(matches, *, now=None, hours=72):
    now = now or now_utc()
    window = KickoffWindow(hours)
    end_day = window.bounds(now)[1].astimezone(BUDAPEST).date()
    return sorted(
        (
            m
            for m in matches
            if window.contains(m, now)
            or (
                not m.finished
                and m.kickoff is None
                and now.astimezone(BUDAPEST).date() <= m.day <= end_day
            )
        ),
        key=lambda m: (
            local_day(m),
            m.kickoff or datetime.max.replace(tzinfo=timezone.utc),
        ),
    )


class TableModel(QAbstractTableModel):
    def __init__(self, headers):
        super().__init__()
        self.headers = headers
        self.rows = []
        self.sort_values = {}

    def replace(self, rows, *, sort_values=None):
        self.beginResetModel()
        self.rows = rows
        self.sort_values = sort_values or {}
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
                values = self.sort_values.get(index.column())
                return values[index.row()] if values is not None else value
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
    view.verticalHeader().setDefaultSectionSize(44)
    header = view.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    header.setDefaultAlignment(
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    )
    header.setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    return view, model

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


@dataclass(frozen=True)
class Palette:
    base: str
    rail: str
    panel: str
    hover: str
    active: str
    border: str
    text: str
    muted: str
    primary: str
    primary_text: str
    primary_hover: str
    disabled: str


DARK = Palette(
    "#0a0a0a",
    "#0e0e0e",
    "#141414",
    "#1d1d1d",
    "#242424",
    "#292929",
    "#fafafa",
    "#a3a3a3",
    "#f5f5f5",
    "#111111",
    "#d9d9d9",
    "#757575",
)
LIGHT = Palette(
    "#fafafa",
    "#f5f5f5",
    "#ffffff",
    "#ebebeb",
    "#e5e5e5",
    "#dedede",
    "#171717",
    "#525252",
    "#171717",
    "#ffffff",
    "#353535",
    "#6c6c6c",
)


def stylesheet(theme="dark"):
    p = LIGHT if theme == "light" else DARK
    return f"""
    QWidget {{background: {p.base}; color: {p.text}; font-family: 'Segoe UI', 'DejaVu Sans'; font-size: 13px;}}
    QMainWindow, QScrollArea {{border: none;}}
    QWidget#sidebar {{background: {p.rail}; border-right: 1px solid {p.border};}}
    QWidget#toolbar {{background: {p.base}; border-bottom: 1px solid {p.border};}}
    QFrame#panel {{background: {p.panel}; border: 1px solid {p.border}; border-radius: 12px;}}
    QFrame#divider {{background: {p.border}; max-height: 1px; border: 0;}}
    QLabel {{background: transparent;}}
    QLabel#brand {{font-size: 19px; font-weight: 700;}}
    QLabel#pageTitle {{font-size: 26px; font-weight: 650;}}
    QLabel#section {{font-size: 16px; font-weight: 650;}}
    QLabel#metric {{font-size: 25px; font-weight: 650;}}
    QLabel#eyebrow {{font-size: 11px; font-weight: 600; color: {p.muted};}}
    QLabel#muted, QLabel#mode {{color: {p.muted};}}
    QCheckBox, QGroupBox {{background: transparent;}}
    QPushButton, QToolButton {{background: {p.panel}; color: {p.text}; border: 1px solid {p.border};
        border-radius: 8px; padding: 6px 12px; min-height: 22px; font-weight: 550;}}
    QPushButton:hover, QToolButton:hover {{background: {p.hover};}}
    QPushButton:disabled {{color: {p.disabled}; background: {p.base};}}
    QPushButton#primary {{background: {p.primary}; color: {p.primary_text}; border-color: {p.primary};}}
    QPushButton#primary:hover {{background: {p.primary_hover};}}
    QPushButton#primary:disabled {{background: {p.panel}; color: {p.disabled}; border-color: {p.border};}}
    QPushButton#nav {{text-align: left; background: transparent; border-color: transparent; padding: 7px 10px;}}
    QPushButton#nav:hover {{background: {p.hover};}}
    QPushButton#nav:checked {{background: {p.active}; border-color: {p.border};}}
    QPushButton#quiet {{background: transparent; border: 1px solid transparent;}}
    QPushButton#quiet:hover {{background: {p.hover};}}
    QPushButton:focus, QToolButton:focus, QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus,
    QDateEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{border: 1px solid {p.muted};}}
    QLineEdit, QComboBox, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QListWidget {{
        background: {p.panel}; border: 1px solid {p.border}; border-radius: 8px; padding: 6px 8px;
        min-height: 22px; selection-background-color: {p.active}; selection-color: {p.text};}}
    QComboBox::drop-down {{subcontrol-origin: padding; subcontrol-position: top right; width: 20px; border: 0;}}
    QComboBox QAbstractItemView {{background: {p.panel}; selection-background-color: {p.active};}}
    QListWidget::item {{padding: 5px 8px;}}
    QListWidget::item:selected {{background: {p.active};}}
    QTableView {{background: {p.panel}; alternate-background-color: {p.base}; border: 1px solid {p.border};
        border-radius: 8px; selection-background-color: {p.active}; selection-color: {p.text};}}
    QHeaderView::section {{background: {p.rail}; color: {p.muted}; padding: 8px;
        border: 0; border-bottom: 1px solid {p.border}; font-weight: 600; text-align: left;}}
    QTabWidget::pane {{border: 1px solid {p.border}; border-radius: 8px; top: -1px;}}
    QTabBar::tab {{color: {p.muted}; padding: 9px 14px; border-bottom: 2px solid transparent;}}
    QTabBar::tab:selected {{color: {p.text}; border-bottom-color: {p.text};}}
    QTabBar::tab:hover {{background: {p.hover};}}
    QStatusBar {{color: {p.muted}; border-top: 1px solid {p.border};}}
    QToolTip {{background: {p.panel}; color: {p.text}; border: 1px solid {p.border};}}
    QScrollBar:vertical {{background: {p.base}; width: 10px; margin: 0;}}
    QScrollBar::handle:vertical {{background: {p.border}; min-height: 28px; border-radius: 4px;}}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{height: 0;}}
    """


# Original line icons on one 24-unit grid.
ICONS = {
    "dashboard": '<path d="M3 10 12 3l9 7v10H3z M9 20v-6h6v6"/>',
    "matches": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4m8-4v4M8 15h2m4 0h2"/>',
    "slips": '<path d="M4 5h16v5a2 2 0 0 0 0 4v5H4v-5a2 2 0 0 0 0-4z M14 8v1m0 3v1m0 3v1"/>',
    "archive": '<path d="M4 9h16v11H4zM3 4h18v5H3zM10 13h4"/>',
    "chat": '<path d="M21 11a8 7 0 0 1-8 7H8l-5 3V11a9 7 0 0 1 18 0zM8 11h8"/>',
    "performance": '<path d="M3 3v18h18M8 17v-4m5 4V8m5 9V5"/>',
    "sources": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',
    "system": '<circle cx="12" cy="12" r="3"/><path d="m9 3-1 3-3 1-2 4 2 2v3l3 3 3-1 3 2 4-2v-3l3-2-1-4-3-1-1-3z"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 1 1 4 3l-1 1m0 3v.1"/>',
    "menu": '<path d="M4 6h16M4 12h16M4 18h16"/>',
}


def icon(key, theme="dark"):
    color = (LIGHT if theme == "light" else DARK).text
    xml = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{ICONS[key]}</svg>'
    )
    renderer = QSvgRenderer(xml.encode())
    pixmap = QPixmap(36, 36)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPalette, QPen
from PySide6.QtWidgets import QWidget


class CalibrationChart(QWidget):
    def __init__(self):
        super().__init__()
        self.bins = []
        self.setMinimumHeight(132)
        self.setAccessibleName("Kalibrációs diagram, becsült esély és mért gyakoriság")

    def set_bins(self, bins):
        self.bins = bins
        self.setToolTip(
            "\n".join(
                f"{p:.0%} becsült · {actual:.0%} mért · {n} megfigyelés"
                for _, n, p, actual in self.bins
            )
        )
        self.update()

    def paintEvent(self, _event):
        if not self.bins:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tone = self.palette().color(QPalette.ColorRole.WindowText)
        subdued = tone.lighter(145) if tone.value() < 128 else tone.darker(175)
        plot = QRectF(45, 10, self.width() - 70, self.height() - 34)

        def at(x, y):
            return QPointF(
                plot.left() + x * plot.width(), plot.bottom() - y * plot.height()
            )

        painter.setPen(QPen(subdued, 1))
        for fraction in (0, 0.25, 0.5, 0.75, 1):
            painter.drawLine(at(0, fraction), at(1, fraction))
        painter.setPen(QPen(subdued, 1, Qt.PenStyle.DashLine))
        painter.drawLine(at(0, 0), at(1, 1))
        painter.setPen(QPen(tone, 2))
        painter.setBrush(tone)
        for _, count, expected, actual in self.bins:
            radius = min(7, 2 + count**0.25)
            painter.drawEllipse(at(expected, actual), radius, radius)
        painter.drawText(QPointF(45, self.height() - 5), "Becsült esély  0–100%")
        painter.drawText(QPointF(0, 15), "100%")
        painter.drawText(QPointF(10, plot.bottom()), "0%")

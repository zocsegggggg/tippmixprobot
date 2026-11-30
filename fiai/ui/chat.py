from threading import Event

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..assistant import Ollama, knowledge_context
from .widgets import heading, label


class ChatPage(QWidget):
    def __init__(self, store, submit, context):
        super().__init__()
        self.store = store
        self.submit = submit
        self.context = context
        self.provider = Ollama()
        self.cancelled = Event()
        layout = QVBoxLayout(self)
        heading(layout, "AI asszisztens", "Helyi Ollama · magyar nyelvű futballelemzés")
        note = label(
            "Indítsd el helyben az Ollamát, és tölts be egy helyi modellt. "
            "Ezután kérd a modellista frissítését.",
            "muted",
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        row = QHBoxLayout()
        self.models = QComboBox()
        row.addWidget(self.models, 1)
        self.scan = QPushButton("Modellek frissítése")
        self.scan.clicked.connect(self.scan_models)
        row.addWidget(self.scan)
        layout.addLayout(row)
        self.transcript = QTextEdit()
        self.transcript.setReadOnly(True)
        layout.addWidget(self.transcript, 1)
        row = QHBoxLayout()
        self.question = QLineEdit()
        self.question.setMaxLength(4000)
        self.question.setPlaceholderText("Kérdés az elemzésről…")
        self.question.returnPressed.connect(self.send)
        row.addWidget(self.question, 1)
        self.send_button = QPushButton("Küldés")
        self.send_button.setObjectName("primary")
        self.send_button.clicked.connect(self.send)
        self.send_button.setEnabled(False)
        row.addWidget(self.send_button)
        self.stop = QPushButton("Megszakítás")
        self.stop.clicked.connect(self.cancelled.set)
        self.stop.setEnabled(False)
        row.addWidget(self.stop)
        layout.addLayout(row)
        memory = QHBoxLayout()
        self.memory = QCheckBox("Beszélgetések helyi megőrzése a válaszokhoz")
        self.memory.setChecked(store.setting("ai_memory", False))
        self.memory.toggled.connect(lambda value: store.set_setting("ai_memory", value))
        memory.addWidget(self.memory)
        self.clear = QPushButton("Memória törlése")
        self.clear.clicked.connect(self.clear_memory)
        memory.addWidget(self.clear)
        layout.addLayout(memory)
        for previous in store.messages() if self.memory.isChecked() else ():
            self.insert(f"Te: {previous['question']}\nFIAI: {previous['answer']}\n\n")

    def insert(self, text):
        self.transcript.moveCursor(QTextCursor.MoveOperation.End)
        self.transcript.insertPlainText(text)
        self.transcript.ensureCursorVisible()

    def scan_models(self):
        self.submit("Ollama modellista", self.provider.models, self.update_models)

    def update_models(self, names):
        self.models.clear()
        self.models.addItems(names)
        self.send_button.setEnabled(bool(names))
        if not names:
            self.insert("Az Ollama modellistája üres.\n")

    def clear_memory(self):
        self.store.forget()
        self.transcript.clear()

    def send(self):
        question = self.question.text().strip()
        model = self.models.currentText()
        if not question or not model or self.stop.isEnabled():
            return
        self.cancelled.clear()
        persist = self.memory.isChecked()
        past = [tuple(row) for row in self.store.messages(4)] if persist else []
        context = self.context() + "\n" + knowledge_context(question)

        def run(emit):
            answer = []
            for piece in self.provider.chat(
                model, question, context, past, self.cancelled
            ):
                emit(piece)
                answer.append(piece)
            if answer and persist and not self.cancelled.is_set():
                self.store.remember(question, "".join(answer))

        def done():
            self.insert("\n\n")
            self.stop.setEnabled(False)
            for widget in (self.clear, self.memory, self.scan, self.send_button):
                widget.setEnabled(True)

        if self.submit("Helyi AI-válasz", run, stream=self.insert, finished=done):
            self.question.clear()
            self.insert(f"Te: {question}\nFIAI: ")
            self.stop.setEnabled(True)
            for widget in (self.clear, self.memory, self.scan, self.send_button):
                widget.setEnabled(False)

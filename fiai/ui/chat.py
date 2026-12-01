from pathlib import Path
from threading import Event

from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..assistant import Ollama
from ..evidence import REPORT_SCHEMA
from .widgets import heading, label


class ChatPage(QWidget):
    def __init__(self, store, submit, context, status_changed):
        super().__init__()
        self.store = store
        self.submit = submit
        self.context = context
        self.status_changed = status_changed
        self.provider = Ollama()
        self.cancelled = Event()
        self.include_history = True
        self.last_question = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        heading(layout, "AI asszisztens", "Helyi modell, ellenőrizhető források.")
        row = QHBoxLayout()
        self.models = QComboBox()
        self.models.setAccessibleName("Helyi modell")
        self.models.setPlaceholderText("Helyi modell kiválasztása")
        row.addWidget(self.models, 1)
        self.scan = QPushButton("Modellek frissítése")
        self.scan.clicked.connect(self.scan_models)
        row.addWidget(self.scan)
        self.depth = QComboBox()
        self.depth.addItems(["Egyszerű", "Részletes", "Szakértői"])
        self.depth.setAccessibleName("Válasz részletessége")
        row.addWidget(self.depth)
        layout.addLayout(row)
        self.note = label(
            "Az AI-válaszhoz indítsd el az Ollamát. Az adatlap forrásai modell nélkül is megnyithatók.",
            "muted",
        )
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

        self.transcript = QTextEdit()
        self.transcript.setReadOnly(True)
        self.transcript.setPlaceholderText("A beszélgetés itt jelenik meg.")
        layout.addWidget(self.transcript, 1)
        examples = QHBoxLayout()
        for question in (
            "Elemezd ezt a mérkőzést.",
            "Milyen adatok hiányoznak?",
            "Mit jelentenek az esélyek?",
        ):
            button = QPushButton(question)
            button.clicked.connect(lambda _, q=question: self.question.setPlainText(q))
            examples.addWidget(button)
        examples.addStretch()
        layout.addLayout(examples)
        self.question = QPlainTextEdit()
        self.question.setPlaceholderText("Kérdezz a mérkőzésről…")
        self.question.setAccessibleName("Kérdés")
        self.question.setMaximumHeight(74)
        layout.addWidget(self.question)
        send = QShortcut(QKeySequence("Ctrl+Return"), self.question)
        send.activated.connect(self.send)
        row = QHBoxLayout()
        self.send_button = QPushButton("Küldés")
        self.send_button.setObjectName("primary")
        self.send_button.clicked.connect(self.send)
        self.send_button.setEnabled(False)
        self.stop = QPushButton("Megszakítás")
        self.stop.clicked.connect(self.cancelled.set)
        self.stop.setEnabled(False)
        self.regenerate = QPushButton("Újragenerálás")
        self.regenerate.clicked.connect(self.repeat)
        self.regenerate.setEnabled(False)
        evidence = QPushButton("Bizonyítékok")
        evidence.clicked.connect(self.show_evidence)
        self.new = QPushButton("Új beszélgetés")
        self.new.clicked.connect(self.new_conversation)
        export = QPushButton("Exportálás…")
        export.clicked.connect(self.export)
        for button in (
            self.send_button,
            self.stop,
            self.regenerate,
            evidence,
            self.new,
            export,
        ):
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)

        memory = QHBoxLayout()
        self.memory = QCheckBox("Helyi beszélgetésmemória")
        self.memory.setChecked(store.setting("ai_memory", False))
        self.memory.toggled.connect(lambda value: store.set_setting("ai_memory", value))
        memory.addWidget(self.memory)
        self.clear = QPushButton("Memória törlése")
        self.clear.clicked.connect(self.clear_memory)
        memory.addWidget(self.clear)
        memory.addStretch()
        layout.addLayout(memory)
        for previous in store.messages() if self.memory.isChecked() else ():
            self.insert(f"Te: {previous['question']}\nFIAI: {previous['answer']}\n\n")

    def insert(self, text):
        self.transcript.moveCursor(QTextCursor.MoveOperation.End)
        self.transcript.insertPlainText(text)
        self.transcript.ensureCursorVisible()

    def scan_models(self):
        self.submit(
            "Ollama modellista",
            self.provider.models,
            self.update_models,
            on_error=lambda _: self.update_models([]),
        )

    def update_models(self, names):
        self.models.clear()
        self.models.addItems(names)
        self.send_button.setEnabled(bool(names))
        self.regenerate.setEnabled(bool(names and self.last_question))
        self.status_changed(bool(names))
        self.note.setText(
            "Kiválasztott helyi modellből készül a válasz."
            if names
            else "Az Ollama nem érhető el vagy nincs helyi modell. Az adatlap forrásai továbbra is elérhetők."
        )

    def new_conversation(self):
        self.include_history = False
        self.last_question = ""
        self.transcript.clear()
        self.regenerate.setEnabled(False)

    def clear_memory(self):
        self.store.forget()
        self.new_conversation()

    def repeat(self):
        self.question.setPlainText(self.last_question)
        self.send()

    def export(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Beszélgetés exportálása", "fiai-beszelgetes.txt", "Szöveg (*.txt)"
        )
        if path:
            text = self.transcript.toPlainText()
            self.submit(
                "Beszélgetés exportálása",
                lambda: Path(path).write_text(text, encoding="utf-8"),
            )

    def show_evidence(self):
        mode, registry = self.context(self.question.toPlainText())
        self.insert(f"{mode}\n{registry.render()}\n\n")

    def send(self):
        question = self.question.toPlainText().strip()[:4000]
        model = self.models.currentText()
        if not question or not model or self.stop.isEnabled():
            return
        self.cancelled.clear()
        persist = self.memory.isChecked()
        prior = (
            [tuple(row) for row in self.store.messages(4)]
            if persist and self.include_history
            else []
        )
        mode, registry = self.context(question)
        context = registry.context(mode, self.depth.currentText())

        def run():
            raw = "".join(
                self.provider.chat(
                    model,
                    question,
                    context,
                    prior,
                    self.cancelled,
                    structured=REPORT_SCHEMA,
                )
            )
            if self.cancelled.is_set():
                return "A válaszgenerálást megszakítottad."
            try:
                selection = registry.validate(raw)
            except ValueError:
                return (
                    "A modell válaszát nem lehetett ellenőrizni. A tárolt bizonyítékok:\n\n"
                    + registry.render()
                )
            result = registry.render(selection)
            if persist:
                self.store.remember(question, result)
            return result

        def done():
            self.stop.setEnabled(False)
            for widget in (self.clear, self.memory, self.scan, self.new):
                widget.setEnabled(True)
            self.send_button.setEnabled(bool(self.models.currentText()))
            self.regenerate.setEnabled(
                bool(self.models.currentText() and self.last_question)
            )

        if self.submit(
            "Bizonyítékok értékelése",
            run,
            lambda answer: self.insert(answer + "\n\n"),
            finished=done,
            intensive=True,
            on_error=lambda error: self.insert(f"Az AI-válasz megszakadt. {error}\n\n"),
        ):
            self.last_question = question
            self.question.clear()
            self.insert(f"Te: {question}\nFIAI · {mode}\n")
            self.stop.setEnabled(True)
            for widget in (
                self.clear,
                self.memory,
                self.scan,
                self.send_button,
                self.regenerate,
                self.new,
            ):
                widget.setEnabled(False)

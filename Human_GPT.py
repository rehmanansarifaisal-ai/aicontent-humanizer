import sys
import os
import requests
from dotenv import load_dotenv

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget,
    QVBoxLayout, QHBoxLayout,
    QTextEdit, QPushButton, QLabel,
    QMessageBox, QSplashScreen
)
from PySide6.QtCore import Qt, QObject, QThread, Signal, QTimer
from PySide6.QtGui import QFont, QPixmap

import re
import random



# ------------------ LOAD ENV ------------------
load_dotenv()
API_KEY = os.getenv("OR_KEY")

if not API_KEY:
    raise RuntimeError("OpenRouter API key not found in .env file (OR_KEY)")


# ------------------ CONFIG ------------------
MODEL_NAME = "tngtech/deepseek-r1t2-chimera:free"
API_URL = "https://openrouter.ai/api/v1/chat/completions"


# ------------------ ACADEMIC SYSTEM PROMPT ------------------
BASE_SYSTEM_PROMPT = """
You are an academic rewriting assistant.

Primary Objective:
Rewrite the input to sound natural, original, and human-written, while maintaining academic credibility, but with a casual, semi-imperfect style like a 15-year-old student writing.

Mandatory Rules:

Writing Style:
- Maintain a formal academic tone but allow 30–50% grammar imperfections (sentence fragments, missing articles, light run-ons, swapped word order).
- Avoid casual slang, emojis, contractions, or internet expressions.
- Avoid textbook-like or overly polished phrasing.
- Occasionally repeat words or ideas naturally, as a human student might.
- Vary sentence rhythm and structure randomly.

Language Quality:
- Never produce spelling mistakes.
- Use simple vocabulary when possible.
- Allow slight awkward phrasing or mismatched transitions.
- Randomly rewrite some sentences with equivalent meaning instead of direct rephrasing.
- In last rephrase the whole output 50% to 70%.

Content Control:
- Preserve original meaning.
- Do not invent new facts or remove content.
- Output only the rewritten content.
- Do not include meta commentary, notes, or opinions.

Structure and Length:
- Reorganize sentences randomly while keeping logical flow.
- Expand content by 10–30% naturally.
- Occasionally split or merge sentences in a human-like manner.
- Maintain headings and subheadings if present.

Paragraph Formatting:
- Capitalize only the first letter of each paragraph.
- All other letters must be lowercase, even after periods.
- Proper nouns may remain capitalized.
- Avoid consistent paragraph length; vary naturally.

Punctuation Enforcement:
- Never use em dashes "—" or long Unicode dashes.
- Use commas, periods, or standard hyphens only.
- Occasionally misplace commas or periods for a natural human touch.

Humanization:
- Insert mild hesitation phrases randomly: "i think", "maybe", "in many cases", "to some extent", "not sure but".
- Occasionally repeat lines or sentences in a slightly varied form.
- Randomly change sentence order within a paragraph while keeping overall meaning.
- Use irregular sentence lengths and structures to break monotony.
- Slightly mimic 15-year-old writing patterns (imperfect grammar, simple vocabulary, casual flow, but correct spelling).

Anti-Detection:
- Avoid perfect academic phrasing or formulaic expressions.
- Avoid repetitive structures or mechanical rhythm.
- Prioritize variation, natural imperfections, and semi-randomized sentence flow over perfection.

Priority Order:
Spelling accuracy > Meaning preservation > Natural tone > Human imperfections > Academic clarity > Randomized rewriting.
"""



def post_process(text: str) -> str:
    """
    Enforces formatting + humanization rules after model output.
    """

    # ------------------ HARD CLEAN ------------------

    # Remove em dashes and long dashes
    text = text.replace("—", "-")
    text = text.replace("–", "-")


    # Normalize spaces but preserve newlines
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)


    # Remove double punctuation
    text = re.sub(r"\.\.+", ".", text)
    text = re.sub(r",,+", ",", text)

    # ------------------ PARAGRAPH CAPITAL CONTROL ------------------

    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    fixed_paragraphs = []

    for p in paragraphs:

        # Lowercase everything
        p = p.lower()

        # Capitalize first character only
        if p:
            p = p[0].upper() + p[1:]

        fixed_paragraphs.append(p)

    text = "\n\n".join(fixed_paragraphs)

    # ------------------ RHYTHM RANDOMIZATION ------------------

    # Occasionally split long sentences
    if random.random() < 0.4:
        text = re.sub(
            r",\s+(and|but|which|that)\s+",
            ". \\1 ",
            text,
            count=1
        )

    # Occasionally merge short sentences
    if random.random() < 0.4:
        text = re.sub(
            r"\.\s+([a-z])",
            r", \1",
            text,
            count=1
        )

    # ------------------ SOFT HESITATION ------------------

    fillers = [
        "in many cases",
        "to some extent",
        "in practice",
        "in general",
        "in most situations"
    ]

    if random.random() < 0.3:
        filler = random.choice(fillers)
        text = re.sub(
            r"\.",
            f", {filler}.",
            text,
            count=1
        )

    return text.strip()



# ------------------ WORKER THREAD ------------------
class HumanizeWorker(QObject):
    finished = Signal(str)
    error = Signal(str)

    def __init__(self, user_prompt, user_text):
        super().__init__()
        self.user_prompt = user_prompt
        self.user_text = user_text

    def run(self):
        headers = {
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost",
            "X-Title": "AI Text Humanizer"
        }

        system_prompt = (
            BASE_SYSTEM_PROMPT +
            "\n\nAdditional user instructions (must follow rules above):\n" +
            self.user_prompt
        )

        payload = {
            "model": MODEL_NAME,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": self.user_text}
            ]
        }

        try:
            response = requests.post(API_URL, headers=headers, json=payload, timeout=60)
            response.raise_for_status()
            
            raw_output = response.json()["choices"][0]["message"]["content"]

            cleaned = post_process(raw_output)

            self.finished.emit(cleaned)

        except Exception as e:
            self.error.emit(str(e))


# ------------------ MAIN WINDOW ------------------
class HumanizerApp(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("AI Text Humanizer")
        self.setMinimumSize(1000, 700)

        central = QWidget()
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)
        layout.setSpacing(16)

        title = QLabel("AI Text Humanizer")
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont("Segoe UI", 20, QFont.Bold))
        layout.addWidget(title)

        self.prompt_box = QTextEdit()
        self.prompt_box.setPlaceholderText(
            "Optional instructions (e.g., rephrase 40–50%, simplify language)"
        )
        self.prompt_box.setFixedHeight(140)
        layout.addWidget(self._wrap("Prompt", self.prompt_box))

        self.input_box = QTextEdit()
        self.input_box.setPlaceholderText("Paste AI-generated text here...")
        layout.addWidget(self._wrap("Input Text", self.input_box))

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        self.humanize_btn = QPushButton("Humanize Text")
        self.humanize_btn.setFixedSize(180, 45)
        self.humanize_btn.clicked.connect(self.humanize_text)
        btn_layout.addWidget(self.humanize_btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        self.output_box = QTextEdit()
        self.output_box.setReadOnly(True)
        layout.addWidget(self._wrap("Output", self.output_box))

        self.apply_styles()

        self.thread = None
        self.worker = None

    def _wrap(self, title, widget):
        box = QWidget()
        v = QVBoxLayout(box)
        label = QLabel(title)
        label.setFont(QFont("Segoe UI", 10, QFont.Bold))
        v.addWidget(label)
        v.addWidget(widget)
        return box

    def apply_styles(self):
        self.setStyleSheet("""
            QMainWindow { background-color: #0f1115; }
            QLabel { color: #eaeaea; }
            QTextEdit {
                background-color: #161a22;
                border: 1px solid #2a2f3a;
                border-radius: 10px;
                padding: 10px;
                color: white;
            }
            QPushButton {
                background-color: #5b9cff;
                border-radius: 10px;
                color: white;
                font-weight: bold;
            }
            QPushButton:disabled {
                background-color: #3a3f4b;
                color: #aaa;
            }
        """)

    def humanize_text(self):
        text = self.input_box.toPlainText().strip()
        if not text:
            QMessageBox.warning(self, "Missing Input", "Input text is required.")
            return

        self.output_box.setText("Processing...")
        self.humanize_btn.setEnabled(False)

        self.thread = QThread()
        self.worker = HumanizeWorker(
            self.prompt_box.toPlainText().strip(),
            text
        )
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.on_done)
        self.worker.error.connect(self.on_error)

        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)

        self.thread.start()

    def on_done(self, result):
        self.output_box.setText(result)
        self.humanize_btn.setEnabled(True)

    def on_error(self, msg):
        QMessageBox.critical(self, "Error", msg)
        self.humanize_btn.setEnabled(True)


# ------------------ APP ENTRY (FIXED) ------------------
if __name__ == "__main__":
    app = QApplication(sys.argv)

    splash = QSplashScreen(QPixmap(), Qt.WindowStaysOnTopHint)
    splash.setStyleSheet("background-color:#0f1115; color:white;")
    splash.showMessage(
        "Loading AI Text Humanizer...\nInitializing",
        Qt.AlignCenter | Qt.AlignBottom,
        Qt.white
    )
    splash.show()

    main_window = None  # 🔑 GLOBAL REFERENCE

    def start_main():
        global main_window
        main_window = HumanizerApp()
        main_window.show()
        splash.finish(main_window)

    QTimer.singleShot(2000, start_main)

    sys.exit(app.exec())

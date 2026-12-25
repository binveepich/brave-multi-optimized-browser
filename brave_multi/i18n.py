"""Interface language. The code is written in English; ui/<code>.json holds the translations.

To add a language: copy ui/vi.json, translate the values, then add its code to LANGUAGES and
its name to the list in ui/index.html.
"""
import json
import os

LANGUAGES = ("en", "vi")
UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")
_texts = {}


def use(language):
    global _texts
    if language == LANGUAGES[0]:
        _texts = {}
        return
    with open(os.path.join(UI_DIR, f"{language}.json"), encoding="utf-8") as f:
        _texts = json.load(f)


def tr(text, /, **values):
    return _texts.get(text, text).format(**values)

import ast
import json
import os
import re
import tempfile
import unittest

from brave_multi import i18n, performance
from brave_multi.store import AppError, Store

PACKAGE = os.path.dirname(i18n.__file__)
STRING = r'"((?:[^"\\]|\\.)*)"'


def read(*path):
    with open(os.path.join(PACKAGE, *path), encoding="utf-8") as f:
        return f.read()


def used_texts():
    """Every text shown to the user: tr() in Python, t() in app.js, data-* in index.html."""
    texts = set()
    for name in os.listdir(PACKAGE):
        if name.endswith(".py"):
            for node in ast.walk(ast.parse(read(name))):
                if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "tr":
                    texts.add(node.args[0].value)
    js = read("ui", "app.js")
    texts |= {json.loads(f'"{m}"') for m in re.findall(r"\bt\(" + STRING, js)}
    for table in re.findall(r"^const (?:PAGES|MODES|MOTIONS|THEMES|SIZES) = \{(.*)\};$", js, re.M):
        texts |= set(re.findall(STRING, table))
    texts.add(re.search(r'\["", ' + STRING, js)[1])  # the first browser language: same as this PC
    texts |= set(re.findall(r'data-(?:t|label|hint)="([^"]+)"', read("ui", "index.html")))
    return texts


class TranslationTest(unittest.TestCase):
    def tearDown(self):
        i18n.use("en")

    def test_every_text_is_translated_and_nothing_is_left_over(self):
        for code in i18n.LANGUAGES[1:]:
            with self.subTest(code):
                table = json.loads(read("ui", f"{code}.json"))
                self.assertEqual(used_texts() - set(table), set())
                self.assertEqual(set(table) - used_texts(), set())
                for text, translated in table.items():
                    self.assertEqual(set(re.findall(r"\{\w+\}", text)), set(re.findall(r"\{\w+\}", translated)))

    def test_every_language_can_be_chosen(self):
        page = read("ui", "index.html")
        for code in i18n.LANGUAGES:
            self.assertIn(f'<option value="{code}">', page)

    def test_choice_is_kept_and_used_for_errors(self):
        with tempfile.TemporaryDirectory() as root:
            store = Store(root)
            for code, message in (("en", "The profile name cannot be empty."), ("vi", "Tên profile không được để trống.")):
                performance.Performance(root).save({"language": code})
                i18n.use("en")
                self.assertEqual(performance.Performance(root).settings["language"], code)
                with self.assertRaisesRegex(AppError, re.escape(message)):
                    store.create([" "])


if __name__ == "__main__":
    unittest.main()

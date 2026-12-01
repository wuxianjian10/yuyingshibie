import ast
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'src' / 'LunaTranslator'

class DeliveryContractTests(unittest.TestCase):
    def test_process_icons_exist_in_shipped_font(self):
        config = json.loads((SRC / 'defaultconfig/config.json').read_text(encoding='utf-8'))
        chars = json.loads((ROOT / 'src/files/static/fonts/fontawesome4.7-webfont-charmap.json').read_text())
        for name in ('mssr_process_toggle', 'mssr_process_crosshair'):
            for key in ('icon', 'icon2'):
                icon = config['toolbutton']['buttons'][name].get(key)
                if icon:
                    self.assertIn(icon.removeprefix('fa.'), chars)

    def test_application_has_no_automatic_update_entrypoints(self):
        for file in ('LunaTranslator.py', 'gui/translatorUI.py', 'gui/setting/about.py'):
            text = (SRC / file).read_text(encoding='utf-8')
            self.assertNotIn('myutils.updater', text)
            tree = ast.parse(text)
            for node in ast.walk(tree):
                if isinstance(node, ast.Name):
                    self.assertNotIn(node.id, ('doupdate', 'versioncheckthread', 'versionchecktask'))
        updater = ast.parse((SRC / 'myutils/updater.py').read_text(encoding='utf-8'))
        self.assertFalse(any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) for node in ast.walk(updater)))

if __name__ == '__main__':
    unittest.main()

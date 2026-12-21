# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The pipelines run each store script on its own, with no PYTHONPATH: its imports have to resolve there."""
import os
import subprocess
import sys

from django.test import SimpleTestCase

ITEMSCRAPER = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), 'itemscraper')


def _sharing_the_obtainment_helpers():
    """Every script that imports store_item_obtainment."""
    names = []
    for name in sorted(os.listdir(ITEMSCRAPER)):
        if name.endswith('.py'):
            with open(os.path.join(ITEMSCRAPER, name), encoding='utf-8') as handle:
                source = handle.read()
            if 'from store_item_obtainment import' in source and "__name__ == '__main__'" in source:
                names.append(name[:-3])
    return names


class StoreScriptImportTests(SimpleTestCase):

    def test_the_monster_scripts_are_among_them(self):
        names = _sharing_the_obtainment_helpers()
        for name in ('store_monster_grades', 'store_monster_subareas'):
            self.assertIn(name, names)

    def test_each_one_imports_in_a_fresh_interpreter(self):
        environ = {key: value for key, value in os.environ.items() if key != 'PYTHONPATH'}
        for name in _sharing_the_obtainment_helpers():
            ran = subprocess.run([sys.executable, '-c', 'import %s' % name], cwd=ITEMSCRAPER,
                                 env=environ, capture_output=True, text=True, timeout=120)
            with self.subTest(script=name):
                self.assertEqual(0, ran.returncode, ran.stderr[-500:])

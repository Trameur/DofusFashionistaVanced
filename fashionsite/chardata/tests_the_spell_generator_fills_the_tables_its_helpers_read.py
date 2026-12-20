# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Launched as the updates launch it, the damage spell generator runs as the module ap_given_back imports: the Rogue bombs were read from an empty table otherwise."""
import os
import subprocess
import sys

from django.test import SimpleTestCase

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

AS_A_MODULE = """
import runpy, sys
sys.argv[1:] = ['--help']
from itemscraper import ap_given_back
ap_given_back.gd.gds.main = lambda: 'the imported one ran'
runpy.run_module('itemscraper.generate_damage_spells', run_name='__main__')
"""

AS_A_SCRIPT = """
import os, runpy, sys
sys.argv[1:] = ['--help']
sys.path.insert(0, os.path.abspath('itemscraper'))
import ap_given_back
ap_given_back.gd.gds.main = lambda: 'the imported one ran'
runpy.run_path('itemscraper/generate_damage_spells.py', run_name='__main__')
"""


class GeneratorLaunchTests(SimpleTestCase):

    def _last_words(self, code):
        paths = os.pathsep.join((ROOT, os.path.join(ROOT, 'fashionistapulp')))
        done = subprocess.run([sys.executable, '-W', 'ignore', '-c', code], cwd=ROOT, text=True,
                              capture_output=True, timeout=120, env=dict(os.environ, PYTHONPATH=paths))
        return done.stderr.strip().splitlines()[-1:]

    def test_both_launches_run_the_generator_ap_given_back_reads(self):
        for code in (AS_A_MODULE, AS_A_SCRIPT):
            with self.subTest(code=code):
                self.assertEqual(['the imported one ran'], self._last_words(code))

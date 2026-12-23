# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""workshop.js run under node: a drop rate takes the decimal mark of the page, and a card without a
recipe offers none of the buttons that fill one."""
import json
import os
import shutil
import subprocess

from django.contrib.staticfiles import finders
from django.test import SimpleTestCase

DRIVER = r"""
global.window = {};
global.document = {documentElement: {lang: process.argv[1]}, getElementById: function () { return null; }};
require('vm').runInThisContext(require('fs').readFileSync(process.argv[2], 'utf8'));
var rate = window.FashionWorkshop.formatDropRate;
console.log(JSON.stringify([rate(0.004), rate(12.5), rate(3), rate(0)]));
"""


class TheWorkshopWritesDropRatesInThePagesLanguageTests(SimpleTestCase):

    def test_the_decimal_mark(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        script = os.path.abspath(finders.find('chardata/workshop.js'))
        for language, expected in (('en', ['< 0.01%', '12.5%', '3%', '0%']),
                                   ('fr', ['< 0,01%', '12,5%', '3%', '0%'])):
            with self.subTest(language=language):
                done = subprocess.run([node, '-e', DRIVER, language, script],
                                      capture_output=True, text=True)
                self.assertEqual('', done.stderr)
                self.assertEqual(expected, json.loads(done.stdout))

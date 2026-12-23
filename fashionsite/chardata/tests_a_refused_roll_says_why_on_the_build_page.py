# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The box that says a change was not saved repeats the reason the server gave, and drops it afterwards."""
import json
import os
import re
import shutil
import subprocess

from django.test import SimpleTestCase

STUBS = r"""
var boxes = {}, overridesToSend = {}, notSavedTimer = null;
var document = {getElementById: function (id) { return boxes[id] = boxes[id] || {}; }};
function setTimeout() {} function clearTimeout() {}
SAY
function why() { return boxes['solution-not-saved-why'].textContent; }
var said = [];
sayNotSaved({responseJSON: {message: 'Strength, 171 at most.'}}); said.push(why());
sayNotSaved(); said.push(why());
sayNotSaved({status: 500}); said.push(why());
console.log(JSON.stringify(said));
"""


class ARefusedRollSaysWhyOnTheBuildPageTests(SimpleTestCase):

    def test_the_reason_is_shown_then_cleared(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        path = os.path.join(os.path.dirname(__file__), 'templates', 'chardata', 'solution.html')
        with open(path, encoding='utf-8') as handle:
            page = handle.read()
        self.assertIn('id="solution-not-saved-why"', page)
        say = re.search(r'function sayNotSaved\(.*?\n        \}', page, re.S).group(0)
        done = subprocess.run([node, '-e', STUBS.replace('SAY', say)], capture_output=True, text=True)
        self.assertEqual('', done.stderr)
        self.assertEqual(['Strength, 171 at most.', '', ''], json.loads(done.stdout))

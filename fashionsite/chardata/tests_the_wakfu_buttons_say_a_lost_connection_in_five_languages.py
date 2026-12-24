# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A vote or a comment the Wakfu pages could not send is said in the language of the page."""

import json
import os
import re
import shutil
import subprocess

import polib
from django.conf import settings
from django.test import SimpleTestCase

SCRIPT = os.path.join(settings.BASE_DIR, 'chardata', 'static', 'chardata', 'wakfu-tools.js')

HARNESS = """
var said = [], heard, answers = [
    function () { return Promise.reject(new TypeError('Failed to fetch')); },
    function () { return Promise.resolve({json: function () { throw new SyntaxError('<'); }}); },
    function () { return Promise.resolve({json: function () {
        return {success: false, error: 'Too long'}; }}); }];
var document = {addEventListener: function (name, done) { heard = done; },
    getElementById: function () { return null; }, querySelectorAll: function () { return []; }};
var window = {gettext: function (text) { return '[' + text + ']'; },
    alert: function (text) { said.push(text); }};
function FormData() { this.set = function () {}; }
var fetch = function () { return answers.shift()(); };
%s
var form = {querySelector: function () { return null; }, querySelectorAll: function () { return []; },
    getAttribute: function () { return null; },
    hasAttribute: function (name) { return name === 'data-wt-post'; }};
for (var turn = 0; turn < 3; turn += 1) { heard({target: form, preventDefault: function () {}}); }
setTimeout(function () { console.log(JSON.stringify(said.sort())); }, 50);
"""


def source():
    with open(SCRIPT, encoding='utf-8') as script:
        return script.read()


class TheWakfuButtonsSayALostConnectionTests(SimpleTestCase):
    def test_every_word_of_the_script_is_in_the_five_catalogues(self):
        asked = set(re.findall(r"gettextOr\('([^']+)'\)", source()))
        self.assertTrue(asked)
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            entries = {one.msgid: one.msgstr for one in polib.pofile(os.path.join(
                settings.BASE_DIR, 'locale', language, 'LC_MESSAGES', 'djangojs.po'))}
            for text in asked:
                self.assertIn(text, entries, language)
                self.assertEqual(language == 'en', not entries[text], language)

    def test_the_words_of_the_browser_are_not_shown(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        run = subprocess.run([node, '-e', HARNESS % source()], capture_output=True, text=True,
                             encoding='utf-8', timeout=60)
        self.assertEqual('', run.stderr)
        self.assertEqual(['Too long', '[Error]', '[Error]'], json.loads(run.stdout))

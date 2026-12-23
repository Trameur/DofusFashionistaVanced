# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A form sent without a connection stays on its page, with a note, instead of being replaced by the browser's error."""
import json
import os
import shutil
import subprocess
import tempfile

from bs4 import BeautifulSoup
from django.test import SimpleTestCase, TestCase

HERE = os.path.dirname(os.path.abspath(__file__))

_BROWSER = r"""
var listeners = {}, note = {hidden: true};
var navigator = {onLine: true};
var document = {
    getElementById: function() { return note; },
    addEventListener: function(name, run) { listeners[name] = run; }
};
var window = {addEventListener: document.addEventListener};
function send(method) {
    var stopped = {default_: false, others: false};
    listeners.submit({target: {getAttribute: function() { return method; }},
                      preventDefault: function() { stopped.default_ = true; },
                      stopImmediatePropagation: function() { stopped.others = true; }});
    return [stopped.default_, stopped.others, note.hidden];
}
"""


class OfflineFormTests(SimpleTestCase):

    def run_script(self, body):
        node = shutil.which('node')
        if not node:
            self.skipTest('node is not installed')
        with open(os.path.join(HERE, 'static', 'chardata', 'offline_form.js'), encoding='utf-8') as script:
            source = _BROWSER + script.read() + body
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'page.js')
            with open(path, 'w', encoding='utf-8') as page:
                page.write(source)
            return json.loads(subprocess.run([node, path], capture_output=True, check=True, timeout=60).stdout)

    def test_only_a_post_without_a_connection_is_held(self):
        online, held, search, plain, back = self.run_script("""
            var online = send('post');
            navigator.onLine = false;
            var search = send('get'), plain = send(null), held = send('POST');
            navigator.onLine = true;
            listeners.online();
            console.log(JSON.stringify([online, held, search, plain, send('post')]));
        """)
        self.assertEqual([False, False, True], online)
        self.assertEqual([True, True, False], held)
        self.assertEqual([[False, False, True]] * 3, [search, plain, back])


class OfflineNoteTests(TestCase):

    def test_the_note_waits_hidden_on_the_page_in_each_language(self):
        texts = set()
        for prefix in ('', '/fr', '/es', '/de', '/pt'):
            page = BeautifulSoup(self.client.get(prefix + '/import/text/').content, 'html.parser')
            note = page.find(id='form-not-sent')
            self.assertTrue(note.has_attr('hidden'))
            texts.add(note.get_text(strip=True))
        self.assertEqual(5, len(texts))

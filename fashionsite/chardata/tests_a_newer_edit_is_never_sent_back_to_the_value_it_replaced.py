# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On the build page, "Try again" sends the last value typed for a stat, whatever the order the answers come in."""
import json
import re
import shutil
import subprocess

from django.template.loader import get_template
from django.test import SimpleTestCase

PAGE = """
var requests = [], box = {hidden: true}, retry = {hidden: true}, click = null, apiBase = '';
var document = {getElementById: function(id) { return id === 'solution-not-saved' ? box : retry; }};
var leave = null, left = [], window = {addEventListener: function(name, run) { leave = run; }};
function fetch(url, sent) {
    if (sent.keepalive) left.push(sent.body.get('value'));
    return {catch: function() {}};
}
function $() { return {on: function(name, target, run) { click = run; }}; }
$.extend = Object.assign;
$.post = function(url, posted) {
    var request = {value: posted.value, yes: [], no: []};
    requests.push(request);
    var chain = {done: function(run) { request.yes.push(run); return chain; },
                 fail: function(run) { request.no.push(run); return chain; }};
    return chain;
};
function answer(index, saved) {
    requests[index][saved ? 'yes' : 'no'].forEach(function(run) { run('ok'); });
}
function askSheet() {}
function fadeFigures() {}
function type(value) { saveOverride({item_id: 1, stat_id: 2, value: value}); }
"""


class LastValueTests(SimpleTestCase):

    def _run(self, steps):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        source = get_template('chardata/solution.html').template.source
        block = re.search(r'var overridesToSend = \{\};.*?(?=\n\s*var link = )', source, re.S).group(0)
        program = PAGE + block + steps + """
            clearTimeout(notSavedTimer);
            console.log(JSON.stringify([requests.map(function(request) { return request.value; }), box.hidden]));"""
        done = subprocess.run([node, '-e', program], capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        return json.loads(done.stdout)

    def test_an_older_failure_starts_the_waiting_save_and_only_its_success_counts(self):
        self.assertEqual([[50, 60], True], self._run("type(50); type(60); answer(0, false); answer(1, true); click();"))

    def test_an_older_failure_before_a_newer_answer_keeps_nothing_to_send(self):
        self.assertEqual([[50, 60], True], self._run("type(50); type(60); answer(0, false); click(); answer(1, true);"))

    def test_a_newer_failure_is_sent_again(self):
        self.assertEqual([[50, 60, 60], True], self._run(
            "type(50); type(60); answer(0, true); answer(1, false); click(); answer(2, true);"))

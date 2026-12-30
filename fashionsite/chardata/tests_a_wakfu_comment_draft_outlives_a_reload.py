# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A comment being written on a Wakfu build is still there after another form reloads the page."""
import json
import os
import shutil
import subprocess

from django.conf import settings
from django.test import SimpleTestCase

SCRIPT = os.path.join(settings.BASE_DIR, 'chardata', 'static', 'chardata', 'wakfu-tools.js')

HARNESS = """
var kept = {}, reloads = 0;
function visit(own) {
    var heard, box = {value: ''};
    var window = {location: {pathname: '/wakfu/s/a/b/', reload: function () { reloads += 1; }},
        sessionStorage: {getItem: function (k) { return k in kept ? kept[k] : null; },
            setItem: function (k, v) { kept[k] = v; }, removeItem: function (k) { delete kept[k]; }}};
    var document = {addEventListener: function (name, done) { heard = heard || done; },
        getElementById: function () { return null; }, querySelectorAll: function () { return []; },
        querySelector: function () { return box; }};
    var FormData = function () { this.set = function () {}; };
    var fetch = function () { return Promise.resolve({json: function () { return {success: true}; }}); };
    (function () { %s })();
    return {box: box, send: function () {
        heard({preventDefault: function () {}, target: {
            querySelector: function () { return null; }, querySelectorAll: function () { return []; },
            getAttribute: function () { return null; }, contains: function () { return own; },
            hasAttribute: function (name) { return name === 'data-wt-post'; }}});
    }};
}
var other = visit(false), said = [];
other.box.value = 'half written';
other.send();
setTimeout(function () {
    var posted = visit(true);
    said.push(posted.box.value);
    posted.send();
    setTimeout(function () {
        said.push(visit(true).box.value);
        console.log(JSON.stringify([said, reloads]));
    }, 30);
}, 30);
"""


class AWakfuCommentDraftOutlivesAReload(SimpleTestCase):

    def test_the_draft_is_back_after_another_form_and_gone_once_posted(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        with open(SCRIPT, encoding='utf-8') as script:
            program = HARNESS.replace('%s', script.read(), 1)
        run = subprocess.run([node, '-e', program], capture_output=True, text=True,
                             encoding='utf-8', timeout=60)
        self.assertEqual('', run.stderr)
        self.assertEqual([['half written', ''], 2], json.loads(run.stdout))

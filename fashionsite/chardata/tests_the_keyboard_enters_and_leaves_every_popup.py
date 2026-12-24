# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The keyboard enters a popup, stays in it, leaves on Escape, and reaches the level dots of a spell."""

import json
import os
import re
import shutil
import subprocess

from django.test import SimpleTestCase

HERE = os.path.dirname(__file__)

PAGE = r"""
var ran = [], boxes = {}, watchers = [];
function element(name) {
    return {name: name, tabIndex: 0, attrs: {}, handlers: {}, style: {}, isConnected: true, shown: true,
            setAttribute: function(k, v) { this.attrs[k] = v; },
            addEventListener: function(type, f) { this.handlers[type] = f; },
            getClientRects: function() { return this.shown ? [1] : []; },
            focus: function() { document.activeElement = this; },
            click: function() { ran.push('close'); }};
}
var body = element('body'), opener = element('opener'), first = element('first'), last = element('last');
var closer = element('closer'), box = element('box');
box.shown = false;
box.querySelectorAll = function() { return [first, last]; };
box.querySelector = function() { return null; };
box.contains = function(el) { return el === box || el === first || el === last; };
var document = {body: body, activeElement: opener, documentElement: {},
                addEventListener: function() {}, getElementById: function() { return null; }};
var MutationObserver = function(f) { watchers.push(f); this.observe = function() {}; };
function show(on) { box.shown = on; watchers.forEach(function(f) { f(); }); }
function press(key, shift) {
    var kept = true;
    box.handlers.keydown({key: key, shiftKey: !!shift, preventDefault: function() { kept = false; },
                          stopPropagation: function() {}});
    return document.activeElement.name + (kept ? '' : ' moved');
}
"""


def _read(*parts):
    with open(os.path.join(HERE, *parts), encoding='utf-8') as handle:
        return handle.read()


class PopupKeyboardTests(SimpleTestCase):

    def _run(self, script):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        done = subprocess.run(
            ['node', '-e', PAGE + _read('static', 'chardata', 'blanket.js') + script],
            capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        return json.loads(done.stdout)

    def test_the_focus_goes_in_turns_inside_and_comes_back(self):
        self.assertEqual(
            ['box', 'last moved', 'first moved', 'last moved', 'opener'],
            self._run("""
                keepKeyboardIn(box, closer);
                show(true);
                var seen = [document.activeElement.name, press('Tab', true), press('Tab')];
                seen.push(press('Tab', true));
                show(false);
                seen.push(document.activeElement.name);
                console.log(JSON.stringify(seen));"""))

    def test_escape_uses_the_closing_button(self):
        self.assertEqual(['close'], self._run("""
            keepKeyboardIn(box, closer);
            show(true);
            press('Escape');
            console.log(JSON.stringify(ran));"""))

    def test_a_focus_the_reader_moved_elsewhere_is_left_there(self):
        self.assertEqual('last', self._run("""
            keepKeyboardIn(box, closer);
            show(true);
            box.contains = function() { return false; };
            last.focus();
            show(false);
            console.log(JSON.stringify(document.activeElement.name));"""))


class NamesAndRingsTests(SimpleTestCase):

    def test_the_level_dots_are_a_named_radio_group_moved_with_the_arrows(self):
        source = _read('templates', 'chardata', 'spells.html')
        dots = re.search(r'function createDots\(spell\) \{.*?return dotSection;', source, re.S).group(0)
        self.assertIn('role="radiogroup"', dots)
        self.assertIn("role: 'radio'", dots)
        self.assertIn("'aria-label': dotWord", dots)
        self.assertIn('ArrowRight: 1', dots)

    def test_the_builds_and_the_shared_link_carry_a_name(self):
        self.assertRegex(_read('templates', 'chardata', 'load_projects.html'),
                         r'<input type="checkbox"[^>]* aria-label="[^"]*\bwrapped_char\.char\.name\b')
        self.assertRegex(_read('templates', 'chardata', 'solution.html'),
                         r'id="link_sharing_url_text" aria-label=')

    def test_the_enhanced_ring_beats_the_shadow_of_the_buttons(self):
        self.assertRegex(_read('static', 'chardata', 'responsive.css'),
                         r'html\.fm-enhanced\.fm-enhanced :is\(a, button[^{]*:focus-visible '
                         r'\{ box-shadow: var\(--fm-ring\) !important; \}')

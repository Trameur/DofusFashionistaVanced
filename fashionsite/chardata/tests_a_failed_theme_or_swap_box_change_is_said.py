# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A theme or a swap list box that could not be saved says so, and the page keeps one theme."""

import json
import os
import re
import shutil
import subprocess

from django.test import SimpleTestCase

HERE = os.path.dirname(__file__)


def _read(*parts):
    with open(os.path.join(HERE, *parts), encoding='utf-8') as handle:
        return handle.read()


def _function(source, name):
    return re.search(r'^( *)function %s\(.*?^\1\}' % name, source, re.S | re.M).group(0)


class FailedChangeTests(SimpleTestCase):

    def _node(self, script):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        done = subprocess.run(['node', '-e', script], capture_output=True, text=True,
                              encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        return json.loads(done.stdout)

    def _worn_after(self, worn, asked, fails):
        source = _read('templates', 'chardata', 'base.html')
        choose = re.sub(r"'\{\{.*?\}\}'", "'said'", _function(source, 'chooseTheme'))
        return self._node("""
            var names = new Set([%s]), said = [], onFail;
            var document = {documentElement: {classList: {
                contains: function(n) { return names.has(n); },
                add: function(n) { names.add(n); },
                remove: function() { [].forEach.call(arguments, function(n) { names.delete(n); }); }}}};
            var fmAutoTheme = function() { return 'lighttheme'; };
            var alert = function(text) { said.push(text); };
            var $ = {post: function() { return {fail: function(f) { onFail = f; }}; }};
            %s
            %s
            chooseTheme(%s);
            if (%s) { onFail(); }
            console.log(JSON.stringify([Array.from(names), said]));""" % (
                json.dumps(worn), _function(source, 'fmApplyThemeClass'), choose,
                json.dumps(asked), json.dumps(fails)))

    def test_a_failed_theme_change_puts_the_worn_theme_back(self):
        self.assertEqual([['fm-dark'], ['said']], self._worn_after('fm-dark', 'lighttheme', True))
        self.assertEqual([['fm-light'], ['said']], self._worn_after('fm-light', 'darktheme', True))

    def test_a_theme_change_that_works_is_silent(self):
        self.assertEqual([['fm-light'], []], self._worn_after('fm-dark', 'auto', False))

    def test_a_swap_box_that_fails_to_save_shows_an_alert_and_a_kept_one_does_not(self):
        save = _function(_read('static', 'chardata', 'solution_popup.js'), 'savePopupSwapFlag')
        for fails, expected in ((True, ['The changes could not be saved. Try again.']), (False, [])):
            self.assertEqual(expected, self._node("""
                var shown = [], html = '', popupSwapAccount = {url: '/settings/swap/'};
                var gettext = function(text) { return text; };
                var setTimeout = function() {};
                var $ = function(made) {
                    html = made;
                    var box = {remove: function() {}, text: function(t) { box.t = t; return box; },
                               appendTo: function() { if (/role="alert"/.test(html)) { shown.push(box.t); } return box; }};
                    return box;
                };
                $.ajax = function() { return {fail: function(f) { if (%s) { f(); } }}; };
                %s
                savePopupSwapFlag('swap_dracorunes', true);
                console.log(JSON.stringify(shown));""" % (json.dumps(fails), save)))

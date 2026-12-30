# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A save of the build details refused because the session has ended says so, any other failure asks to try again."""
from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class SessionEndedTests(SimpleTestCase):

    _node = scripts.FailedChangeTests._node

    def said_after(self, status, body):
        source = scripts._read('static', 'chardata', 'setup.js')
        start = source.rindex('setupPreviewLoop({', 0, source.index('problem.refused'))
        panel = source[start:source.index('});', source.index('$unsaved.text(', start)) + 3]
        return self._node("""
            var said = null, pendingSave = {}, failedQuery, held, url = '';
            var window = {setTimeout: function() {}, fetch: function() {
                return Promise.resolve({ok: false, status: %d, json: function() { return %s; }});
            }};
            function gettext(text) { return text; }
            function query() {}
            function ask() {}
            function releaseSave() {}
            var $unsaved = {text: function(text) { said = text; return this; }, prop: function() {}};
            function setupPreviewLoop(env) { return env; }
            var env = """ % (status, body) + panel + """
            env.load('a=1').catch(env.failed).then(function() { console.log(JSON.stringify(said)); });
        """)

    def test_the_reason_of_the_server_is_shown_when_the_reader_has_to_log_in(self):
        self.assertEqual('log in', self.said_after(403, "Promise.resolve({login: true, message: 'log in'})"))

    def test_another_failure_asks_to_try_again(self):
        self.assertEqual('The changes could not be saved. Try again.',
                         self.said_after(502, "Promise.reject(new Error('not json'))"))

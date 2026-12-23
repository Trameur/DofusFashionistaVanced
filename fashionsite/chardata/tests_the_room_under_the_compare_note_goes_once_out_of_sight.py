# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The room compare_turns.js keeps under its note, so that nothing moves when the answer comes, goes once no part of it is on screen, and what is on screen stays where it is."""
import json
import os
import shutil
import subprocess

from django.test import SimpleTestCase

SCRIPT = os.path.join(os.path.dirname(__file__), 'static', 'chardata', 'compare_turns.js')

PAGE = """
var scrolled = 0, listeners = [], timers = [], text = 60;
var note = {style: {paddingBottom: ''}, textContent: 'long', querySelector: function () { return null; }};
var room = function () { return parseFloat(note.style.paddingBottom) || 0; };
var below = {getBoundingClientRect: function () { return {top: 500 + text + room() - scrolled}; }};
var place = {nextElementSibling: below, insertAdjacentHTML: function () { text = 20; },
             getAttribute: function () { return 'x'; },
             querySelector: function (s) { return s === '.compare-fight-note' ? note : {}; }};
global.document = {querySelector: function () { return place; }, querySelectorAll: function () { return []; },
                   documentElement: {style: {}}};
global.window = {innerHeight: 800, scrollBy: function (by) { scrolled += by.top; },
                 addEventListener: function (_name, heard) { listeners.push(heard); },
                 removeEventListener: function (_name, heard) {
                     listeners = listeners.filter(function (one) { return one !== heard; }); }};
global.requestAnimationFrame = function (run) { run(); };
global.setTimeout = function (run) { timers.push(run); };
global.clearTimeout = function () { timers = []; };
global.fetch = function () { return Promise.resolve({ok: true, status: 200, json: function () {
    return Promise.resolve({rows: '<tr></tr>', note: '', best_note: ''}); }}); };
var seen = function () { return [room(), below.getBoundingClientRect().top]; };
var scrollTo = function (y) {
    scrolled = y;
    var before = below.getBoundingClientRect().top;
    listeners.slice().forEach(function (heard) { heard(); });
    timers.splice(0).forEach(function (run) { run(); });
    return [room(), below.getBoundingClientRect().top - before, listeners.length];
};
"""


class TheRoomUnderTheNoteTests(SimpleTestCase):

    def _run(self, *places):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        with open(SCRIPT, encoding='utf-8') as handle:
            script = handle.read()
        done = subprocess.run(['node', '-e', PAGE + script + """
            setImmediate(function () {
                console.log(JSON.stringify([seen()].concat(%s.map(scrollTo))));
            });""" % json.dumps(places)], capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        return json.loads(done.stdout)

    def test_the_answer_keeps_the_room_and_moves_nothing(self):
        self.assertEqual([[40, 560]], self._run())

    def test_a_room_partly_on_screen_stays(self):
        self.assertEqual([40, 0, 1], self._run(530)[1])

    def test_a_room_scrolled_past_goes_and_what_is_on_screen_stays(self):
        self.assertEqual([0, 0, 0], self._run(700)[1])

    def test_a_room_under_the_screen_goes(self):
        gone, _moved, listening = self._run(-400)[1]
        self.assertEqual((0, 0), (gone, listening))

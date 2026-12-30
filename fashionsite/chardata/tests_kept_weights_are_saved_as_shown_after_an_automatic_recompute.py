# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Edits kept after an automatic recompute are saved as shown: the save no longer asks for the preset again."""
from django.test import SimpleTestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script

PAGE = """
    var held, heldQuery, answered = 'saved', savedQuery = 'saved', now = 'saved', previews = {};
    var recompute = false, recomputeSnapshot = null, weightSnapshot = 'stored', followed = [], moved = '';
    var presetRows = {}, appliedRows = null, $block = {find: () => ({each() {}})}, $changes = null;
    var $ = {extend: Object.assign, trim: text => text.trim()}, shown = {str: {weight: 10}, agi: {weight: 60}};
    var api = {applyState(state) { shown = setupStateRows(state, shown); }};
    function query() { return now; }
    function setupBlockRows() { return JSON.parse(JSON.stringify(shown)); }
    function setupBlockMaximums() { return []; }
    function setupWriteLive() {}
    function ask() {}
    function edited() {}
    function choicesMoved() { return true; }
    function sameAsShown(state) { return JSON.stringify(state.weights) === JSON.stringify(
        {str: shown.str.weight, agi: shown.agi.weight}); }
    function offer(key, weights) {
        now = heldQuery = key;
        held = previews[key] = {weights: weights, minimums: {}};
    }
    function posted(baseline) {
        return setupBlockPost({baseline: baseline, current: shown, preset: appliedRows, followed: [],
                               weightSnapshot: recompute ? recomputeSnapshot : weightSnapshot,
                               recompute: sendsRecompute(now), maximumsBefore: [], maximumsNow: []});
    }
    var stored = setupBlockRows();
    offer('one more element', {str: 40, agi: 20});
    recomputeNow();
"""


class KeptWeightsTests(SimpleTestCase):

    def run_page(self, steps):
        source = _read('static', 'chardata', 'setup.js')
        functions = [_function(source, name) for name in ('keepEdits', 'recomputeNow', 'sendsRecompute')]
        return run_script(self, '\n'.join([PAGE] + functions + [steps]))

    def test_the_kept_weights_are_posted_as_shown(self):
        post = self.run_page("""
            shown.str.weight = 250;
            offer('two more elements', {str: 30, agi: 60});
            keepEdits();
            return posted(stored);
        """)
        self.assertFalse(post['reapply'])
        self.assertEqual({'weight_str': '250', 'weight_agi': '20'},
                         {name: str(value) for name, value in post['fields']})

    def test_the_automatic_recompute_alone_still_asks_for_the_preset(self):
        post = self.run_page("return posted(stored);")
        self.assertTrue(post['reapply'])
        self.assertEqual([['reapply_if_weights', 'stored']], post['fields'])

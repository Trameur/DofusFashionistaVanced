# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On /setup/ a typed minimum stays when the level or a box changes the preset, asks no question, and the message gives the minimums that moved."""
import io

from django.test import SimpleTestCase

from chardata.tests_the_setup_page_draws_the_live_weights_panel import SCRIPT
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script

EDITS = """
    var edits = {ap: {weight: false, min: true, aggregate: false, now: {weight: '100', min: '12'}},
                 mp: {weight: true, min: true, aggregate: false, now: {weight: '7', min: ''}},
                 vit: {weight: true, min: false, aggregate: false, now: {weight: '9', min: ''}}};
"""


class ATypedMinimumStaysTests(SimpleTestCase):

    def test_only_the_typed_minimums_are_kept_from_the_edits(self):
        self.assertEqual([['min_ap', '12'], ['min_mp', '']], run_script(
            self, EDITS + 'return setupTouchedFields(setupMinimumEdits(edits));'))

    def test_the_kept_minimum_comes_back_and_the_weight_does_not(self):
        self.assertEqual([{'min': '12'}, {'min': ''}, {}], run_script(self, EDITS + """
            var kept = setupMinimumEdits(edits);
            return [setupRestoredValues(kept.ap, '12'), setupRestoredValues(kept.mp, '6'),
                    setupRestoredValues(kept.vit, undefined)];"""))

    def test_a_typed_minimum_alone_is_not_an_edit_the_question_asks_about(self):
        self.assertEqual([0, 2], run_script(self, EDITS + """
            var minimum = {ap: edits.ap};
            return [setupWeightFields(setupTouchedFields(minimum)).length,
                    setupWeightFields(setupTouchedFields(edits)).length];"""))

    def test_the_page_script_uses_them(self):
        source = io.open(SCRIPT, encoding='utf-8').read()
        self.assertIn('keep ? currentEdits() : setupMinimumEdits(currentEdits())', source)
        self.assertIn('edited: function() { return setupWeightFields(setupTouchedFields(currentEdits())).length; }',
                      source)
        self.assertIn("setupWriteLive($changes, $.trim(summary + ' ' + setupMovedMinimums(moved)))", source)

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The question about keeping the edits is asked only when the next choice would replace a weight the player set."""
from django.test import SimpleTestCase

from chardata.tests_a_save_left_without_an_answer_is_corrected_by_the_next_save import run_page


class KeepQuestionTests(SimpleTestCase):

    def asked(self, steps):
        return run_page(self, steps + "await page.wait(); return page.asked();")

    def test_undoing_the_choice_whose_edits_were_kept_asks_nothing(self):
        self.assertFalse(self.asked("""
            page.open(stateOf(['str'], {str: 250}, 'first'));
            page.tick('int');
            await page.wait();
            page.keep();
            page.tick('int');
        """))

    def test_a_choice_after_going_back_to_the_preset_values_asks_nothing(self):
        self.assertFalse(self.asked("""
            page.open(stateOf(['str'], {str: 250}, 'first'));
            page.type('str', 40);
            page.tick('int');
        """))

    def test_a_choice_over_an_edited_weight_asks(self):
        self.assertTrue(self.asked("""
            page.open(stateOf(['str'], {str: 250}, 'first'));
            page.tick('int');
        """))

    def test_undoing_the_choice_after_one_more_edit_asks(self):
        self.assertTrue(self.asked("""
            page.open(stateOf(['str'], {str: 250}, 'first'));
            page.tick('int');
            await page.wait();
            page.keep();
            page.type('agi', 77);
            page.tick('int');
        """))

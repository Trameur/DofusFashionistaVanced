# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A click on Save that waits for a preview is not forgotten when the answer of the previous save arrives first."""
from django.test import SimpleTestCase

from chardata.tests_a_save_left_without_an_answer_is_corrected_by_the_next_save import run_page


class WaitingSaveTests(SimpleTestCase):

    def test_the_waiting_save_is_sent_once_the_previous_one_is_answered(self):
        sent = run_page(self, """
            page.open(stateOf(['str'], {str: 250}, 'first'));
            page.type('hp', 5);
            page.save();
            page.tick('int');
            await page.wait();
            page.keep();
            page.tick('int');
            page.type('agi', 99);
            page.save();
            var before = page.sent.length;
            page.answered(stateOf(['str'], {str: 250, hp: 5}, 'second'));
            await page.wait();
            return [before, page.sent.slice(1)];
        """)
        self.assertEqual([1, '99'], [sent[0], sent[1][0].get('weight_agi')] if sent[1] else sent)

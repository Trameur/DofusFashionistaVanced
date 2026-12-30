# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A save waits for the minimums of the choices on the page when the preview that showed them was for other choices."""
from django.test import SimpleTestCase

from chardata.tests_a_save_left_without_an_answer_is_corrected_by_the_next_save import run_page


class LostPreviewTests(SimpleTestCase):

    def test_the_minimum_is_the_one_of_the_choices_when_the_save_leaves(self):
        shown = run_page(self, """
            page.open(stateOf(['str'], {str: 250}, 'first'));
            page.tick('int');
            await page.wait();
            var during = page.minimums.hp;
            page.tick('int');
            await page.wait(true);
            page.type('agi', 9);
            var refused = page.save();
            await page.wait();
            return [during, refused, page.sent.length, page.minimums.hp];
        """)
        self.assertEqual(['1200', None, 1, '1100'], shown)

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Weights recomputed while a save is on its way are asked for against what that save stored."""
from django.test import SimpleTestCase

from chardata.tests_a_save_left_without_an_answer_is_corrected_by_the_next_save import run_page


class RecomputeDuringASaveTests(SimpleTestCase):

    START = """
        page.open(stateOf(['str'], {}, 'first'));
        page.type('int', 30);
        page.save();
        page.type('int', 1);
        page.tick('agi');
        await page.wait();
    """

    def test_the_answer_of_the_save_becomes_what_the_recompute_expects(self):
        shown, sent = run_page(self, self.START + """
            page.answered(stateOf(['str'], {int: 30}, 'second'));
            await page.wait();
            return [page.weights, page.save()];
        """)
        self.assertEqual({'str': '30', 'int': '1', 'agi': '30', 'hp': '1'}, shown)
        self.assertEqual(['reapply', 'second'], [sent.get('reapply'), sent.get('reapply_if_weights')])

    def test_without_an_answer_the_recompute_expects_nothing(self):
        sent = run_page(self, self.START + "return page.save();")
        self.assertEqual('reapply', sent.get('reapply'))
        self.assertNotIn('reapply_if_weights', sent)

    def test_a_recompute_whose_own_save_got_no_answer_expects_nothing_either(self):
        sent = run_page(self, self.START + "page.save(); return page.save();")
        self.assertEqual('reapply', sent.get('reapply'))
        self.assertNotIn('reapply_if_weights', sent)

    def test_a_recompute_with_no_save_on_its_way_expects_the_weights_the_page_opened_on(self):
        sent = run_page(self, """
            page.open(stateOf(['str'], {}, 'first'));
            page.tick('agi');
            await page.wait();
            return page.save();
        """)
        self.assertEqual(['reapply', 'first'], [sent.get('reapply'), sent.get('reapply_if_weights')])

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Once the page has shown recomputed weights, keeping them posts each one, also those equal to the stored ones."""
from django.test import SimpleTestCase

from chardata.tests_a_save_left_without_an_answer_is_corrected_by_the_next_save import run_page


class KeptAfterARecomputeTests(SimpleTestCase):

    def test_every_shown_weight_is_posted(self):
        shown, sent = run_page(self, """
            page.open(stateOf(['str'], {}, 'first'));
            page.tick('int');
            await page.wait();
            page.type('str', 40);
            page.tick('agi');
            await page.wait();
            page.keep();
            return [page.weights, page.save()];
        """)
        self.assertNotIn('reapply', sent)
        self.assertEqual({'weight_' + key: value for key, value in shown.items()},
                         {name: value for name, value in sent.items() if name.startswith('weight_')})

    def test_edits_kept_without_a_recompute_post_only_the_edits(self):
        sent = run_page(self, """
            page.open(stateOf(['str'], {}, 'first'));
            page.type('str', 250);
            page.tick('int');
            await page.wait();
            page.keep();
            return page.save();
        """)
        self.assertEqual({'weight_str': '250'},
                         {name: value for name, value in sent.items() if name.startswith('weight_')})

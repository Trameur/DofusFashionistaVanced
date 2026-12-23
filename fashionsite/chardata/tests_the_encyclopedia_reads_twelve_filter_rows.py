# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The encyclopedia list reads at most twelve stat rows and twelve order rows, however they are written."""

from urllib.parse import urlencode

from django.test import TestCase

ROWS = 12


class TheEncyclopediaFilterRowsTests(TestCase):

    def _context(self, pairs):
        response = self.client.get('/encyclopedia/?' + urlencode(pairs))
        self.assertEqual(200, response.status_code)
        return response.context

    def test_stat_rows_stop_at_the_ceiling_in_both_spellings(self):
        for pairs in ([('stat_key', 'vit')] * 40 + [('stat_min', '1')] * 40,
                      [('stat%d' % n, 'vit') for n in range(1, 41)]
                      + [('stat%d_min' % n, '1') for n in range(1, 41)]):
            with self.subTest(first=pairs[0][0]):
                context = self._context(pairs)
                self.assertEqual(ROWS, len(context['selected_stat_filters']))
                self.assertEqual(ROWS, len(context['selected_stat_rows']))

    def test_order_rows_stop_at_the_ceiling(self):
        context = self._context([('order_key', 'vit')] * 40)
        self.assertEqual(ROWS, len(context['selected_order_rows']))

    def test_a_few_rows_are_all_kept(self):
        context = self._context([('stat_key', 'vit'), ('stat_min', '100'),
                                 ('stat_key', 'ap'), ('stat_min', '1')])
        self.assertEqual([('vit', 100), ('ap', 1)], context['selected_stat_filters'])

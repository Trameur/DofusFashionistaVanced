"""The Wakfu gallery links no level page, and its encyclopedia reads twelve filter rows at most."""
from unittest import mock
from urllib.parse import urlencode

from chardata import shared_builds_view
from chardata.encyclopedia_filters import MAX_ORDER_ROWS, MAX_STAT_ROWS
from chardata.wakfu_solution_for_tests import ResultPageCase

COUNTS = {'Iop': (30, {(100, 149): 12, (200, 200): 18})}


class TheWakfuGalleryAndFiltersKeepToTheirOwnPages(ResultPageCase):
    def test_a_class_with_many_builds_links_no_level_page(self):
        self.char.link_shared = True
        self.char.save()
        with mock.patch.object(shared_builds_view, '_class_level_counts', return_value=COUNTS):
            self.assertTrue(shared_builds_view.level_range_counts('dofus3', 'Iop'))
            self.assertEqual([], shared_builds_view.indexable_level_pages('wakfu'))
            page = self.client.get('/wakfu/sharedbuilds/iop/')
        self.assertEqual(200, page.status_code)
        self.assertNotContains(page, '/level-')

    def test_the_encyclopedia_stops_at_the_ceilings(self):
        rows = [('stat_key', 'hp')] * 40 + [('stat_min', '1')] * 40 + [('order_key', 'hp')] * 40
        numbered = [('stat%d' % n, 'hp') for n in range(1, 41)]
        context = self.client.get('/wakfu/encyclopedia/?' + urlencode(rows)).context
        self.assertEqual(MAX_ORDER_ROWS, len(context['selected_order_rows']))
        for query in (rows, numbered):
            context = self.client.get('/wakfu/encyclopedia/?' + urlencode(query)).context
            self.assertEqual(MAX_STAT_ROWS, len(context['selected_stat_rows']))

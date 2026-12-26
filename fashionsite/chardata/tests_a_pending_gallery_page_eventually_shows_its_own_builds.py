from contextlib import nullcontext
from unittest.mock import patch

from chardata.solver_slots import SolverRefused
from chardata.tests_the_gallery_filters_share_their_checks import NONE_YET, _Gallery


class DistantGalleryPageTests(_Gallery):

    seconds = 0.125

    def test_page_nine_waits_for_its_builds_and_keeps_its_filters_in_navigation(self):
        filters = 'hide_invalid=1&order_by=created&min_level=100'
        with patch('chardata.shared_builds_view.SHARED_BUILDS_PAGE_SIZE', 12):
            with patch('chardata.gallery_filters.gallery_turn', side_effect=nullcontext):
                self.ask('?' + filters + '&page=9')
            with patch('chardata.gallery_filters.gallery_turn', side_effect=SolverRefused('busy')):
                pending = self.ask('?' + filters + '&page=9')
                self.assertEqual(9, pending.context['page_obj'].number)
                self.assertEqual([], self.names(pending))
                self.assertContains(pending, NONE_YET)
                query = filters.replace('&', '&amp;')
                self.assertContains(pending, 'href="?%s&amp;page=1"' % query)
                self.assertContains(pending, 'href="?%s&amp;page=2"' % query)
                previous = self.ask('?' + filters + '&page=2')
                self.assertEqual(self.valid[12:14], self.names(previous))

            with patch('chardata.gallery_filters.gallery_turn', side_effect=nullcontext):
                for _ in range(7):
                    ready = self.ask('?' + filters + '&page=9')
            self.assertTrue(ready.context['complete'])
            self.assertEqual(9, ready.context['page_obj'].number)
            self.assertEqual(self.valid[96:108], self.names(ready))
            self.assertNotContains(ready, 'being prepared')
            beyond = self.ask('?' + filters + '&page=10')
            self.assertEqual(9, beyond.context['page_obj'].number)
            self.assertEqual(self.valid[96:108], self.names(beyond))

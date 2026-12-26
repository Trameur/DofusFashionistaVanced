from contextlib import nullcontext
from unittest.mock import patch

from chardata.solver_slots import SolverRefused
from chardata.tests_the_gallery_filters_share_their_checks import NONE_YET, _Gallery


class UncheckedGalleryPageTests(_Gallery):

    seconds = 0.125

    def test_the_busy_gallery_leaves_the_requested_page_empty_until_it_has_its_own_builds(self):
        with patch('chardata.gallery_filters.gallery_turn', side_effect=nullcontext):
            first = self.ask('?hide_invalid=1')
        self.assertEqual(16, len(self.checked))
        self.assertEqual(self.valid[:14], self.names(first))

        with patch('chardata.gallery_filters.gallery_turn', side_effect=SolverRefused('busy')):
            second = self.ask('?hide_invalid=1&page=2')
        self.assertEqual([], self.checked)
        self.assertEqual(2, second.context['page_obj'].number)
        self.assertEqual([], self.names(second))
        self.assertEqual([], second.context['builds'])
        self.assertContains(second, NONE_YET)
        self.assertNotContains(second, 'No shared builds found')
        self.assertEqual('private, no-store', second['Cache-Control'])
        self.assertContains(second, 'page=1"')
        with patch('chardata.gallery_filters.gallery_turn', side_effect=SolverRefused('busy')):
            far = self.ask('?hide_invalid=1&page=9')
        self.assertEqual(9, far.context['page_obj'].number)
        self.assertEqual([], self.names(far))
        self.assertContains(far, NONE_YET)

        with patch('chardata.gallery_filters.gallery_turn', side_effect=nullcontext):
            ready = self.ask('?hide_invalid=1&page=2')
        names = self.names(ready)
        self.assertTrue(names)
        self.assertEqual(self.valid[24:24 + len(names)], names)

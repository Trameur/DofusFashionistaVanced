# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)

from unittest import mock

from django.test import SimpleTestCase, override_settings

from chardata import text_build_view
from chardata.models import Char
from chardata.tests_an_exported_build_comes_back_the_same import _worn
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import ALL_SITES, _ImportPage
from chardata.text_build_import import read_items

ONE = 'One - Cra lvl 200 - Dofus 3\nRing: Gelano'
TWO = 'Two - Iop lvl 200 - Dofus 3'
LINK = 'https://roxxsolver.com/?build=AQEfJgIABDbvBwNUd28'
FIRST = 'Coiffe du Bouftou\nCape Bouffante\nAmulette du Bouftou\nPoints: Strength 300'
SECOND = 'Coiffe du Prespic\nCape du Prespic\nAmulette du Tofu\nPoints: Strength 50\nScrolls: all 0'


@override_settings(BUILD_SITES_ENABLED=ALL_SITES)
class TheFirstBuildKeepsItsOwnLinksTests(_ImportPage):

    def test_a_link_after_the_second_header_is_never_opened(self):
        text = ONE + '\n\n' + TWO + '\n' + LINK
        with mock.patch.object(text_build_view, 'read_build', side_effect=AssertionError):
            preview = self._post({'text': text})
            self.assertTrue(preview.context['second_build'])
            self.assertIsNone(preview.context['link'])
            self.assertEqual(302, self._post({'text': text, 'confirm': '1'}).status_code)
        char = Char.objects.get()
        self.assertEqual(('One', 'Cra'), (char.name, char.char_class))
        self.assertEqual(read_items('Gelano', 'dofus3', 'en')['item_ids'], _worn(char))

    def test_a_link_before_the_second_header_still_supplies_gear(self):
        preview = self._post({'text': ONE + '\n' + LINK + '\n\n' + TWO})
        self.assertEqual('Two', preview.context['link']['name'])
        self.assertTrue(preview.context['second_build'])

    def test_a_link_in_a_repeated_block_is_also_left_out(self):
        with mock.patch.object(text_build_view, 'read_build', side_effect=AssertionError):
            preview = self._post({'text': FIRST + '\n\n' + LINK + '\n' + SECOND})
        self.assertTrue(preview.context['second_build'])


class ABlankBlockKeepsTheFirstSheetTests(SimpleTestCase):

    def test_repeated_slots_restore_points_and_unspecified_scrolls(self):
        read = read_items(FIRST + '\n\n' + SECOND, 'dofus3', 'fr')
        self.assertTrue(read['second_build'])
        self.assertEqual(FIRST.splitlines()[:3], [piece['name'] for piece in read['matched']])
        self.assertEqual(({'Strength': 300}, {}), (read['base_points'], read['base_scrolled']))

    def test_an_exo_above_the_second_blocks_first_piece_is_left_out(self):
        text = FIRST + '\nExos: AP 1\n\nExos: AP 0 / MP 1\n' + SECOND
        self.assertEqual({'ap_exo': 1}, read_items(text, 'dofus3', 'fr')['exo_options'])

    def test_a_new_block_of_the_same_build_keeps_its_choices(self):
        read = read_items(FIRST + '\n\nGelano\nScrolls: all 0', 'dofus3', 'fr')
        self.assertFalse(read['second_build'])
        self.assertEqual({'Strength': 300}, read['base_points'])
        self.assertEqual(0, read['base_scrolled']['Strength'])

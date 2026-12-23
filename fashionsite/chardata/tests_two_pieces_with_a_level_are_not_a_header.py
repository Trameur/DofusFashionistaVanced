"""Pieces joined by a dash with a level are pieces, and a header under a titled build starts another build."""
from django.test import SimpleTestCase

from chardata.text_build_import import read_items
from fashionistapulp.structure import get_current_game_version, set_current_game_version


class WhatTakesTheHeadersPlaceTests(SimpleTestCase):

    def setUp(self):
        previous = get_current_game_version()
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, previous)

    def read(self, *lines):
        read = read_items('\n'.join(lines), 'dofus3', 'en')
        return [piece['name'] for piece in read['matched']], read['char_class'], read['char_level'], read['second_build']

    def test_two_pieces_and_a_level_are_two_pieces(self):
        for line in ('Gobball Headgear - Gelano lvl 60', 'Gobball Headgear lvl 20 - Gelano lvl 60',
                     'Gobbal Headgaer - Gelano lvl 60'):
            with self.subTest(line=line):
                self.assertEqual((['Gobball Headgear', 'Gelano'], None, None, False), self.read(line))

    def test_a_level_before_a_dash_is_not_a_count_that_joins_the_next_piece(self):
        self.assertEqual(['Gobball Headgear', 'Gelano', 'Turquoise Dofus'],
                         self.read('Gobball Headgear lvl 20 - Gelano, Turquoise Dofus')[0])

    def test_a_header_whose_class_the_site_does_not_know_is_still_a_header(self):
        self.assertEqual((['Gelano'], 'Bard', 200, False), self.read('My build - Bard lvl 200', 'Gelano'))

    def test_a_header_after_the_pieces_of_a_titled_build_is_another_build(self):
        self.assertEqual((['Gelano'], 'Sacrier', 200, True),
                         self.read('Sacrier earth 200', 'Gelano', 'My Cra - Cra lvl 100', 'Gobball Headgear'))

    def test_a_header_right_under_the_title_is_the_header_of_the_build(self):
        self.assertEqual((['Gelano'], 'Cra', 100, False),
                         self.read('Sacrier earth 200', 'My build - Cra lvl 100', 'Gelano'))

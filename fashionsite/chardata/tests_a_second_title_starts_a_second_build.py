# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A second title under a pasted build starts another build, and a header the reader doubts is shown as unread."""
from django.test import SimpleTestCase

from chardata.text_build_import import read_items
from fashionistapulp.structure import get_current_game_version, set_current_game_version

FIRST = ['Gobball Headgear', 'Gelano', 'Gobball Belt', 'Gobball Cape']


class ASecondTitleStartsASecondBuildTests(SimpleTestCase):

    def setUp(self):
        previous = get_current_game_version()
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, previous)

    def read(self, *lines):
        return read_items('\n'.join(lines), 'dofus3', 'en')

    def names(self, read):
        return [piece['name'] for piece in read['matched']]

    def test_the_first_build_alone_is_read(self):
        for second in (['Prespwig', 'Prespic Cloak'], ['Ring of Satisfaction', 'Gobball Headgear'],
                       ['Turquoise Dofus', 'Gobball Cape'], ['Prespwig, Prespic Cloak']):
            with self.subTest(second=second):
                read = self.read('Sacrier earth 200', *FIRST, 'Cra fire 100', *second, 'Points: Agility 200')
                self.assertEqual((FIRST, 'Sacrier', 200, True, [], {}), (
                    self.names(read), read['char_class'], read['char_level'], read['second_build'],
                    read['ignored'], read['base_points']))
                self.assertEqual(len(FIRST), len(read['item_ids']))

    def test_the_points_of_the_first_build_are_kept(self):
        read = self.read('Sacrier earth 200', *FIRST, 'Points: Strength 300', 'Cra fire 100', 'Points: Agility 200',
                         'Prespwig')
        self.assertEqual({'Strength': 300}, read['base_points'])

    def test_a_title_in_one_build_splits_nothing(self):
        read = self.read('Sacrier earth 200', *FIRST, 'Sacrier pvp', 'Turquoise Dofus', 'Ring of Satisfaction')
        self.assertEqual((FIRST + ['Turquoise Dofus', 'Ring of Satisfaction'], False, ['Sacrier pvp']),
                         (self.names(read), read['second_build'], read['ignored']))

    def test_a_piece_both_builds_wear_under_a_colon_heading_counts_too(self):
        read = self.read('Stuff earth:', *FIRST, 'Stuff fire:', FIRST[0], 'Turquoise Dofus')
        self.assertEqual((FIRST, True), (self.names(read), read['second_build']))

    def test_a_title_under_one_or_two_lines_is_the_title_of_the_build(self):
        read = self.read('Gobball Headgear', 'Sacrier earth 200', 'Prespwig', 'Gelano')
        self.assertEqual((['Gobball Headgear', 'Prespwig', 'Gelano'], False),
                         (self.names(read), read['second_build']))


class ALineIsNeverLostInSilenceTests(SimpleTestCase):

    def setUp(self):
        previous = get_current_game_version()
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, previous)

    def test_an_item_named_like_a_class_with_its_level_is_a_piece(self):
        read = read_items('Gobball Headgear lvl 20 - Gelano lvl 60 - Pandawa lvl 7', 'dofus3', 'en')
        self.assertEqual((['Gobball Headgear', 'Gelano', 'Pandawa'], None, []), (
            [piece['name'] for piece in read['matched']], read['char_class'], read['ignored']))

    def test_pieces_in_front_of_a_header_are_shown_as_unread(self):
        line = 'Gobball Headgear lvl 20 - Gobball Amulet lvl 20 - Pandawa lvl 60'
        read = read_items(line, 'dofus3', 'en')
        self.assertEqual(('Pandawa', 60, [line]), (read['char_class'], read['char_level'], read['ignored']))

    def test_a_header_of_the_site_is_not(self):
        for line in ('My build - Cra lvl 200', 'Gelano - Cra lvl 200 - Dofus 3'):
            with self.subTest(line=line):
                read = read_items(line, 'dofus3', 'en')
                self.assertEqual(('Cra', 200, []), (read['char_class'], read['char_level'], read['ignored']))

    def test_a_level_the_game_does_not_have_is_shown_and_not_kept(self):
        for level in ('0', '201', '999'):
            with self.subTest(level=level):
                line = 'My build - Cra lvl %s' % level
                read = read_items(line, 'dofus3', 'en')
                self.assertEqual(('Cra', None, [line]), (read['char_class'], read['char_level'], read['ignored']))

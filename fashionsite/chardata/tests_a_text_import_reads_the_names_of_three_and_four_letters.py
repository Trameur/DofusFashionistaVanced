# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A line that is only a short piece name is read; the same word inside a longer line names nothing."""

from django.test import SimpleTestCase

from chardata.text_build_import import read_items
from fashionistapulp.structure import get_structure, set_current_game_version

RAGS = 2386


class ShortNamesTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def names(self, text, version, language='en'):
        read = read_items(text, version, language)
        return [piece['name'] for piece in read['matched']], read['ignored']

    def test_the_line_alone_is_the_piece(self):
        for version in ('dofus3', 'beta', 'touch', 'touchbeta', 'retro', 'retrobeta'):
            with self.subTest(version=version):
                self.assertEqual((['Gobball Headgear', 'Rags', 'Axel'], []),
                                 self.names('Gobball Headgear\nRags\nAxel', version))

    def test_a_slot_word_and_a_level_around_it_change_nothing(self):
        level = get_structure('beta').get_item_by_ankama_id(RAGS).level
        self.assertEqual((['Rags'], []), self.names('Cloak: Rags (Lvl %d)' % level, 'beta'))

    def test_the_word_in_a_longer_line_names_nothing(self):
        found, _ignored = self.names('my old Rags look nice', 'beta')
        self.assertEqual([], found)

    def test_two_letters_are_never_a_piece(self):
        self.assertEqual(([], ['x', 'AP']), self.names('x\nAP', 'beta'))

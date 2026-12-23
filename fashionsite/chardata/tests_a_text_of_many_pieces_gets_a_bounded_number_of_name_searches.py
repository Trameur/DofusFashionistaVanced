"""A pasted text costs a bounded number of loose name searches, and one long piece costs no more than a name."""
from unittest import mock

from django.test import SimpleTestCase

from chardata import text_build_import
from chardata.text_build_import import MAX_LOOSE_NAME_SEARCHES, read_items
from chardata.text_build_loose_names import Noms
from fashionistapulp.structure import (get_current_game_version, get_structure,
                                       set_current_game_version)


class ALooseNameSearchIsBounded(SimpleTestCase):

    def setUp(self):
        previous = get_current_game_version()
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, previous)

    def test_the_pieces_past_the_ceiling_are_reported_without_a_search(self):
        pieces = ['ring qzx%s' % chr(97 + i % 26) * 2 + str(i) for i in range(MAX_LOOSE_NAME_SEARCHES + 30)]
        text = '\n'.join(', '.join(pieces[i:i + 20]) for i in range(0, len(pieces), 20))
        with mock.patch.object(Noms, 'item', return_value=None) as spy:
            read = read_items(text, 'dofus3', 'en')
        self.assertEqual(MAX_LOOSE_NAME_SEARCHES, spy.call_count)
        self.assertEqual(text.splitlines(), read['ignored'])

    def test_an_exact_name_after_them_is_still_read(self):
        with mock.patch.object(text_build_import, 'MAX_LOOSE_NAME_SEARCHES', 3):
            read = read_items('ring qzxa, ring qzxb, ring qzxc, ring qzxd, Gobball Headgear', 'dofus3', 'en')
        self.assertEqual(['Gobball Headgear'], [m['name'] for m in read['matched']])

    def test_a_piece_far_longer_than_any_name_is_compared_with_none(self):
        names = text_build_import._noms_laches(get_structure('dofus3'), 'dofus3')
        line = 'sombrero reina ladrones ' + 'de la los ' * 40
        with mock.patch.object(Noms, '_couvre', side_effect=AssertionError('compared')):
            self.assertIsNone(names.item(line))

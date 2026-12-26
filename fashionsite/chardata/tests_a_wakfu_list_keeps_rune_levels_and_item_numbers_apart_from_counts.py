from django.test import TestCase

from chardata import wakfu_text_build
from fashionistapulp.structure import get_structure


class TheNumbersInAWakfuListTests(TestCase):

    def test_a_level_or_a_comma_keeps_the_number_with_the_preceding_rune(self):
        shards = get_structure('wakfu').shards
        for between in ('level 2,', 'level 2', '2,'):
            with self.subTest(between=between):
                text = 'Iop 110 fire\nGobball Amulet\nRunes: Lock %s Melee Mastery 1' % between
                draft = wakfu_text_build.read(text)
                read = [(shards[ident].names['en'], tier)
                        for _colour, ident, tier in draft.pieces[0].runes]
                self.assertEqual([('Lock', 2), ('Melee Mastery', 1)], read)
                self.assertEqual([], draft.left)

    def test_a_number_in_front_of_an_item_leaves_the_character_level_free(self):
        for marker in ('1.', '2)'):
            with self.subTest(marker=marker):
                draft = wakfu_text_build.read('%s Gobball Amulet\nIop level 110 fire' % marker)
                self.assertEqual(110, draft.level)
                self.assertEqual(1, len(draft.pieces))
                self.assertEqual([], draft.left)

from django.test import TestCase

from chardata import fashionista_build
from chardata.tests_a_pasted_build_with_notes_after_a_bar_is_read_whole import _exos, _rune
from chardata.text_build_import import read_items


class ThePieceThatHoldsTheExoTests(TestCase):

    def test_a_slot_label_does_not_give_the_ring_roll_to_the_hat(self):
        read = read_items('Coiffe du Bouftou\nAnneau : Gelano +1 PM', 'dofus3', 'fr')
        self.assertEqual(['Coiffe du Bouftou', 'Gelano'], [piece['name'] for piece in read['matched']])
        self.assertEqual({'Gelano': {'mp': 1}}, _exos(read, 'dofus3'))

    def test_a_transcendence_rune_on_an_exo_is_reported_as_unread(self):
        rune = 'TRA +4 Water Damage'
        read = read_items('Gobball Headgear | Exo MP | ' + rune, 'dofus3', 'en')
        self.assertEqual({'Gobball Headgear': {'mp': 1}}, _exos(read, 'dofus3'))
        self.assertEqual([], read['transcendences'])
        self.assertEqual([rune], read['ignored'])
        plain = read_items('Gobball Headgear | ' + rune, 'dofus3', 'en')
        self.assertEqual(1, len(plain['transcendences']))

    def test_only_a_roll_the_json_import_keeps_can_block_the_rune(self):
        rune = _rune('dofus3', 'waterdam', 4)
        for key, warning in (('range', 'rune_not_on_piece'), ('unlisted', 'unknown_stat')):
            with self.subTest(key=key):
                item = {'id': 2469, 'stats': [{'key': key, 'value': 1}], 'transcendence': rune}
                read = fashionista_build.check({'format': fashionista_build.FORMAT, 'version': 1,
                                                'game': 'dofus3', 'items': [item]})
                self.assertEqual([warning], [issue['code'] for issue in read.warnings])
                self.assertEqual(key == 'unlisted', bool(read.build['transcendences']))

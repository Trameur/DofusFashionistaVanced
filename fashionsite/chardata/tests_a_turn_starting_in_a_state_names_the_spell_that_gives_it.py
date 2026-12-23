# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A best turn starting in a state its first cast needs, a mask already worn or a drink already taken, names the spell that gives it."""
from unittest import mock

from django.test import SimpleTestCase
from django.utils import translation

from chardata import spells_view
from chardata.spell_combo import castable_spells
from chardata.tests_a_turn_spends_the_ap_its_casts_surely_give import STATS

MODERN = ('dofus3', 'beta', 'dofus2')
PSYCHOPATH_MASK, INTREPID_MASK, FURIA, CARNAVALO = 13388, 13386, 13394, 18651
WORN = {'en': 'counted with Psychopath Mask already cast', 'fr': 'compté avec Masque du Psychopathe déjà lancé'}


class TheStateATurnStartsInTests(SimpleTestCase):

    def _notes(self, version, order, language='fr', buff_state=None):
        spells = castable_spells('Masqueraider', 200, version)
        names = {spell.spell_id: spell.name for spell in spells}
        char = mock.Mock(char_class='Masqueraider', level=200)
        solution = mock.Mock(item_list=[])
        solution.get_stats_total.return_value = dict(STATS, ap=12, mp=6)
        with mock.patch('chardata.spell_combo.best_turn',
                        return_value=(100.0, [(names[spell_id], 50.0) for spell_id in order])), \
                mock.patch.object(spells_view, 'worn_spell_modifiers', return_value={}), \
                mock.patch.object(spells_view, '_weapon_castable', return_value=None), \
                translation.override(language):
            casts = spells_view._best_combo(char, solution, version, buff_state=buff_state,
                                            note_without_buffs=False)['casts']
        return [cast['note'] for cast in casts]

    def test_the_first_cast_in_need_of_a_mask_says_it_is_already_worn(self):
        for version in MODERN:
            for language, words in WORN.items():
                with self.subTest(version=version, language=language):
                    first, second = self._notes(version, (FURIA, FURIA), language)
                    self.assertIn(words, first)
                    self.assertNotIn(words, second)

    def test_a_turn_that_puts_the_mask_on_says_nothing(self):
        for version in MODERN:
            with self.subTest(version=version):
                self.assertFalse([note for note in self._notes(version, (PSYCHOPATH_MASK, FURIA)) if WORN['fr'] in note])

    def test_a_mask_ticked_in_the_buffs_says_nothing(self):
        name = next(spell.name for spell in castable_spells('Masqueraider', 200, 'dofus3')
                    if spell.spell_id == PSYCHOPATH_MASK)
        self.assertFalse([note for note in self._notes('dofus3', (FURIA,), buff_state={name: 'n1'}) if WORN['fr'] in note])

    def test_a_carnavalo_counted_under_the_mask_says_it_and_one_after_another_mask_does_not(self):
        for version in MODERN:
            with self.subTest(version=version):
                self.assertIn(WORN['fr'], self._notes(version, (CARNAVALO,))[0])
                self.assertNotIn(WORN['fr'], self._notes(version, (INTREPID_MASK, CARNAVALO))[1])

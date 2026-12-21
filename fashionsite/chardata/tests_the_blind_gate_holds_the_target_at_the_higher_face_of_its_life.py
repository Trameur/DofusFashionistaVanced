# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The blind gate prices a placed hit with a face per share of the target's life on the face the turn reads: a target at that share or more."""
from unittest import mock

from django.test import SimpleTestCase

from chardata import weight_tuning as tuning
from chardata.spell_combo import Castable
from fashionistapulp.dofus_constants import EARTH, Effects, Spell

VERSION = 'dofus3'
LEVEL = 200
AT_LEAST = 'Trap damage - Target with 50% of its HP or more'
UNDER = 'Trap damage - Target with less than 50% of its HP'


def _hit():
    return Spell('Hit', [1], Effects([['30-30']], None, [EARTH]), casting={'ap': [3]}, spell_id=1)


def _trap(rows, labels):
    return Spell('Trap', [1], Effects([[row] for row in rows], None, [EARTH] * len(rows)),
                 aggregates=[(label, [index]) for index, label in enumerate(labels)], casting={'ap': [3]},
                 spell_id=2, conditional=dict.fromkeys(range(len(rows)), 'trap'))


def _share(trap):
    reference = {'Cls': [{'id': 1, 'name': {'en': 'Hit'}, 'description': {'en': 'Inflicts Earth damage.'}}]}
    hit = _hit()
    with mock.patch('chardata.spell_reference.get_spell_reference', return_value=reference), \
            mock.patch('chardata.spell_buffs.get_damage_spells_for_version', return_value={'Cls': [hit, trap]}), \
            mock.patch('chardata.spell_combo.castable_spells', return_value=[Castable(hit, 0, False)]):
        return tuning.visible_damage_share('Cls', LEVEL, VERSION)


class TheFaceOfTheTargetsLifeTests(SimpleTestCase):

    def test_a_trap_with_both_faces_is_priced_at_the_face_of_a_target_at_half_its_life_or_more(self):
        both = _share(_trap(['31-35', '49-54'], [AT_LEAST, UNDER]))
        self.assertAlmostEqual(_share(_trap(['31-35'], [AT_LEAST])), both)
        self.assertGreater(both, _share(_trap(['49-54'], [UNDER])))

    def test_a_face_under_a_share_of_life_with_no_face_at_that_share_or_more_still_waits(self):
        self.assertAlmostEqual(_share(_trap(['49-54'], ['Trap damage'])), _share(_trap(['49-54'], [UNDER])))

    def test_faces_on_another_share_of_life_do_not_hide_each_other(self):
        other = 'Trap damage - Target with 25% of its HP or more'
        self.assertAlmostEqual(_share(_trap(['49-54'], [UNDER])),
                               _share(_trap(['31-35', '49-54'], [other, UNDER])))

    def test_lethal_trap_carries_both_faces_of_the_targets_life_in_the_game_data(self):
        from chardata.spell_buffs import get_damage_spells_for_version
        lethal_trap = next(spell for spell in get_damage_spells_for_version(VERSION)['Sram'] if spell.spell_id == 12921)
        self.assertEqual([AT_LEAST, UNDER], [label for label, _indices in lethal_trap.get_effects_digest().aggregates])

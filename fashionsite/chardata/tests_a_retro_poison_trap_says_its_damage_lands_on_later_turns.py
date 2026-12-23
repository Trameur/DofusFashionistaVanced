# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Retro Poisoned Trap says an enemy must set it off and its damage lands on later turns, as the duration of its poison row says; the other traps hit at once."""
from django.test import SimpleTestCase
from django.utils import translation

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spells_view import _CONDITIONAL_LABELS
from chardata.tests import itemscraper_module

VERSIONS = ('retro', 'retrobeta')
POISONED_TRAP, TRICKY_TRAP = 71, 65
CHILD = 900
EARTH_HIT = 97


def _placing(duration):
    row = ['0d0+7', True, '', 0, duration, None, None, 7, EARTH_HIT]
    child = [None] * 19 + [[], [row]]
    parent = [None, None, 1] + [0] * 12 + [0, 1, 1, 3, [], [[True, '', 0, 0, 9, 1, CHILD, 400]]]
    return {'n': 'Trap', 'l1': parent}, {str(CHILD): {'n': 'Child', 'l1': child}}


class ThePoisonTrapTests(SimpleTestCase):

    def test_a_trap_whose_hit_has_a_duration_lands_on_later_turns(self):
        reader = itemscraper_module('get_spells_retro')
        for duration, waits in ((0, 'trap'), (3, 'trap_then_later_turn')):
            with self.subTest(duration=duration):
                parent, spells = _placing(duration)
                self.assertEqual({0: waits}, reader.decode_spell(parent, 1, spells)['conditional'])

    def test_only_the_poisoned_trap_waits_for_later_turns(self):
        for version in VERSIONS:
            traps = {spell.spell_id: spell for spell in get_damage_spells_for_version(version)['Sram']
                     if spell.conditional}
            with self.subTest(version=version):
                self.assertEqual({0: 'trap_then_later_turn'}, traps[POISONED_TRAP].conditional)
                self.assertEqual({0: 'trap'}, traps[TRICKY_TRAP].conditional)
                self.assertEqual({POISONED_TRAP}, {spell_id for spell_id, spell in traps.items()
                                                   if 'trap_then_later_turn' in spell.conditional.values()})

    def test_its_label_names_the_trap_and_the_later_turn(self):
        with translation.override('en'):
            self.assertEqual('only when an enemy sets off the trap, then on a later turn',
                             str(_CONDITIONAL_LABELS['trap_then_later_turn']))

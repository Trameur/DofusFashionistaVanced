# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Retro Pandawa turn casts Picole or Lait de Bambou between a spell asking for the drunk state and one refusing it."""
from django.test import SimpleTestCase

from chardata.spell_combo import best_turn, castable_spells

VERSIONS = ('retro', 'retrobeta')
DRUNK = 1
PICOLE, LAIT_DE_BAMBOU = 686, 699

_STATS = dict.fromkeys(
    ('str', 'int', 'cha', 'agi', 'pow', 'dam', 'cridam', 'heals', 'perspedam', 'perweadam', 'permedam',
     'perrandam', 'earthdam', 'firedam', 'waterdam', 'airdam', 'neutdam', 'ch', 'final', 'negfinal',
     'pshdam'), 0)


def _held_after(casts, by_name, held):
    """The states at the end of these casts from held, None when one of them cannot be made."""
    for name in casts:
        spell = by_name[name]
        if not spell.needs_states <= held or spell.forbids_states & held:
            return None
        held = (held - spell.takes_states) | spell.gives_states
    return held


class ARetroPandawaTurnTests(SimpleTestCase):

    def test_picole_puts_the_drunk_state_on_and_lait_de_bambou_takes_it_off(self):
        for version in VERSIONS:
            spells = {spell.spell_id: spell for spell in castable_spells('Pandawa', 200, version)}
            with self.subTest(version=version):
                self.assertEqual({DRUNK}, spells[PICOLE].gives_states)
                self.assertEqual({DRUNK}, spells[LAIT_DE_BAMBOU].takes_states)

    def test_every_turn_can_be_cast_from_one_starting_state(self):
        for version in VERSIONS:
            spells = castable_spells('Pandawa', 200, version)
            by_name = {spell.name: spell for spell in spells}
            for stat in ('str', 'int', 'cha', 'agi'):
                for ap in (6, 8, 10, 12):
                    turn = best_turn(dict(_STATS, **{stat: 600}), spells, ap, game_version=version)[1]
                    casts = [name for name, _damage in turn]
                    with self.subTest(version=version, stat=stat, ap=ap, casts=casts):
                        self.assertTrue(casts)
                        self.assertTrue(any(_held_after(casts, by_name, held) is not None
                                            for held in (frozenset(), frozenset({DRUNK}))))

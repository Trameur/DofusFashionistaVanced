# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Effects 91 to 95 hit and heal the caster of a share of it; a card says so in every version."""
from django.test import SimpleTestCase

from chardata.defense_turn import defense_rows
from chardata.spell_buffs import get_damage_spells_for_version

VERSIONS = ('touch', 'touchbeta', 'retro', 'retrobeta')
# One hit in a random element, taught to every class, so no class has it among its defence rows
TREACHEROUS_BOOMERANG = 364
# Their steal waits, and the defence rows file it under what it waits for
STEAL_UNDER_A_CONDITION = {'retro': {198, 412}, 'retrobeta': {198, 412}}
# Touch: a trap's hit, the three hits the Iop's Vitality turns into steals, and what Toxines takes at each poison
STEAL_UNDER_A_CONDITION.update({version: {62, 7339, 8117, 8125, 8139} for version in ('touch', 'touchbeta')})


def _stealing(version):
    return {spell.spell_id for spells in get_damage_spells_for_version(version).values() for spell in spells
            if any(spell.effects.steals or ())}


class ATouchOrRetroLifeStealIsNamedOnItsCardTests(SimpleTestCase):

    def test_the_cards_that_steal_are_the_ones_the_defence_rows_say(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                apart = {}
                for entries in defense_rows(version).values():
                    for entry in entries:
                        for rows in entry['rows'][-1].values():
                            apart.setdefault(entry['spell_id'], set()).update(
                                row.get('apart') for row in rows.get('normal') or [] if row['kind'] == 'steal')
                plain = {spell_id for spell_id, waits in apart.items() if 'steal' in waits}
                held = STEAL_UNDER_A_CONDITION[version]
                self.assertTrue(plain)
                self.assertTrue(all(apart[spell_id] & {'condition', 'state', 'trigger'} for spell_id in held))
                self.assertEqual(plain | held, _stealing(version) - {TREACHEROUS_BOOMERANG})

    def test_a_hit_that_steals_only_from_a_target_in_a_state_is_not_named_one(self):
        """Décalage Horaire: effect 96, and 91 in its place on a target in state 580."""
        self.assertNotIn(7367, _stealing('touch'))

    def test_a_row_only_summons_take_does_not_hide_the_steal(self):
        """Désinvocation: effect 94, and one more hit of effect 99 on summons."""
        self.assertIn(46, _stealing('touch'))

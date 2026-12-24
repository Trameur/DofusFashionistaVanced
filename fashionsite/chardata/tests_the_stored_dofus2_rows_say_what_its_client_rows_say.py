# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Four stored Dofus 2 readings hold what the 2.73.3.14 spell levels say: two pushes, a drunk hit, a wearing shield and the masks a mask takes off."""
from django.test import SimpleTestCase

from chardata.defense_turn import defense_rows
from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import castable_spells
from chardata.spell_reference import push_info

LIGHTNING_FIST, SERMON, ALCOHOLIC_BREATH = 14576, 14613, 12784
PANDAWAS_HAND, ELEMENTAL_SHIELD = 24039, 13682
INTREPID, PSYCHOPATH, COWARDLY = 98, 99, 100
MASKS = (13386, 13387, 13388, 13406, 13409, 13414)
TAKEN_OFF = {(-INTREPID, 13386), (-INTREPID, 13409), (-PSYCHOPATH, 13388), (-COWARDLY, 13406)}


def _defence(char_class, spell_id):
    entry, = [entry for entry in defense_rows('dofus2')[char_class] if entry['spell_id'] == spell_id]
    return entry


class TheStoredDofus2RowsTests(SimpleTestCase):

    def test_a_push_is_two_cells_without_a_portal_and_drunk_or_sober(self):
        for spell_id, ranks in ((LIGHTNING_FIST, 3), (SERMON, 1), (ALCOHOLIC_BREATH, 1)):
            for rank in range(ranks):
                with self.subTest(spell_id=spell_id, rank=rank):
                    self.assertEqual({'cells': 2, 'damaging': True}, push_info('dofus2', spell_id, rank))

    def test_the_five_small_hits_of_pandawas_hand_ask_for_the_drunk_state(self):
        hand, = [spell for spell in get_damage_spells_for_version('dofus2')['Pandawa']
                 if spell.spell_id == PANDAWAS_HAND]
        self.assertEqual([[4, 5, 6, 7, 8]], [rows for label, rows in hand.aggregates if label == 'State 498'])
        self.assertEqual([], [rows for label, rows in hand.aggregates if not label and min(rows) > 3])
        cast, = [spell for spell in castable_spells('Pandawa', 200, 'dofus2') if spell.spell_id == PANDAWAS_HAND]
        self.assertEqual({50}, {hit.min_dam for hits in cast.plain_alternatives for hit in hits})

    def test_the_elemental_shield_loses_each_element_to_its_own_hits_five_times(self):
        rows = _defence('Huppermage', ELEMENTAL_SHIELD)['rows']
        self.assertEqual(3, len(rows))
        for rank, points in enumerate((4, 4, 5)):
            for side in ('self', 'enemy'):
                worn = [row for row in rows[rank][side]['normal'] if row['kind'] == 'resist_percent_lost']
                with self.subTest(rank=rank, side=side):
                    self.assertEqual({(element, element, 5, points) for element in ('air', 'earth', 'water', 'fire', 'neut')},
                                     {(row.get('against'), row.get('worn_by'), row.get('stack'), row['min'])
                                      for row in worn})
                    self.assertEqual(5, len(worn))

    def test_every_mask_takes_off_the_boosts_of_the_masks_of_the_other_states(self):
        for spell_id in MASKS:
            taken = {(mine[0], arg) for part in _defence('Masqueraider', spell_id)['parts']
                     for mine, _theirs, op, arg in part if op == 'strip'}
            with self.subTest(spell_id=spell_id):
                self.assertEqual(TAKEN_OFF, taken)

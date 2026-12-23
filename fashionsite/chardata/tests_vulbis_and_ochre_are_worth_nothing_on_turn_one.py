# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The effect tables count Vulbis Dofus and Ochre Dofus from turn 2, and leave Cocoa Dofus and Rykke Errel's Bravery as they were."""
from django.test import SimpleTestCase

from fashionistapulp.item_effects import load_effect_table, versions_with_effect_table

GAINS = {'6980': {'final': 10, 'lock': 20}, '7754': {'ap': 1, 'dodge': 20}}
COCOA, RYKKE = '20987', '20361'


class VulbisAndOchreAreWorthNothingOnTurnOneTests(SimpleTestCase):

    def _entries(self, ids):
        return [(version, load_effect_table(version), load_effect_table(version)['items'][item_id])
                for version in versions_with_effect_table() for item_id in ids]

    def test_each_gain_is_spread_over_the_turns_after_the_first(self):
        for version, table, entry in self._entries(GAINS):
            turns = table['horizon_turns']
            self.assertEqual(0.5, entry['scenario']['parameters']['p_unattacked_later'])
            expected = {stat: gain * 0.5 * (turns - 1) / turns
                        for stat, gain in GAINS[str(entry['ankama_id'])].items()}
            with self.subTest(version=version, item=entry['name']['en']):
                self.assertEqual(expected, entry['equivalents'])
                for group in entry['equivalents_by_elements'].values():
                    self.assertEqual(expected, {stat: group[stat] for stat in group if stat != 'sets'})

    def test_the_entry_says_it_starts_on_turn_two(self):
        for version, _table, entry in self._entries(GAINS):
            with self.subTest(version=version, item=entry['name']['en']):
                self.assertIn('from_turn_2', entry['scenario']['when'])
                self.assertNotIn('p_unattacked_turn1', entry['scenario']['parameters'])

    def test_cocoa_and_rykke_still_read_an_unattacked_first_turn(self):
        for version, _table, entry in self._entries((COCOA, RYKKE)):
            with self.subTest(version=version, item=entry['name']['en']):
                self.assertEqual(1.0, entry['scenario']['parameters']['p_unattacked_turn1'])

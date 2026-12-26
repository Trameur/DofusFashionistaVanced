from contextlib import ExitStack
from unittest import mock

from django.test import TestCase
from django.utils.translation import override

from chardata import spell_combo, spells_view
from chardata.targets import custom_target
from chardata.tests_a_caster_state_lends_the_casts_made_after_it_is_put import _cast
from chardata.tests_a_dofus3_critical_resistance_counts_only_on_a_critical_row import _token
from chardata.tests_a_duel_reads_the_same_function_both_ways import fake_build, turn_patches
from fashionistapulp.structure import set_current_game_version


def _share(percent):
    return {'of': 'caster_hp', 'element': 'NEUTRAL', 'percent': [str(percent)],
            'text': [{'en': '%d%% HP' % percent}]}


class CriticalShareTests(TestCase):

    def setUp(self):
        set_current_game_version('beta')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.target = custom_target('beta', _token(0, 0, 100, 0))
        self.spell = _cast('Pulse', 4)
        spell_combo.add_hp_share_hits(self.spell, {'normal': [_share(20)], 'critical': [_share(25)]}, 0)

    def test_the_turn_and_the_single_cast_use_the_rows_of_their_critical_odds(self):
        for rate, bonus, expected, raw, notes in (
                (20, 80, 900, 1000, ['25% HP (Critical hit)']),
                (20, 30, 850, 900, ['20% HP', '25% HP (Critical hit)']),
                (0, 0, 800, 800, ['20% HP'])):
            self.spell.crit_rate = rate
            char, solution = fake_build('beta', 1, 'Pulse build', 'Test', {'ap': 4, 'hp': 4000, 'ch': bonus})
            char.options = b''
            with self.subTest(bonus=bonus), override('en'), ExitStack() as stack:
                for patch in turn_patches():
                    stack.enter_context(patch)
                stack.enter_context(mock.patch.object(spell_combo, 'castable_spells', return_value=[self.spell]))
                combo = spells_view._best_combo(char, solution, 'beta', target=self.target,
                                                 note_without_buffs=False, per_spell=True)
                self.assertEqual(expected, combo['total'])
                self.assertEqual(raw, combo['raw_total'])
                self.assertEqual(expected, combo['per_spell']['Pulse']['on_target'])
                self.assertEqual(notes, combo['casts'][0]['hp_notes'])

    def test_a_share_priced_row_by_row_loses_critical_resistance_only_on_a_critical(self):
        row = self.spell.crit_alternatives[0][0]
        for critical, expected in ((True, 900), (False, 1000)):
            with self.subTest(critical=critical):
                self.assertEqual(expected, spell_combo._row_worth(
                    row, {'hp': 4000}, critical, True, 1.0, self.target))

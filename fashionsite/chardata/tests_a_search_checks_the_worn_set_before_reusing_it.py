import pickle
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import TestCase

from chardata import last_swaps
from fashionistapulp.model import SOLVER_RULES_REVISION


class WornSetReuseTests(TestCase):

    def test_standard_and_max_reject_a_worn_set_with_a_new_unmet_condition(self):
        char = SimpleNamespace(game_version='dofus3', weapon_forge='', char_name='Mallow')
        model_input = SimpleNamespace(cache_key=lambda: 'same request', stat_overrides={})
        first = SimpleNamespace(item_per_slot={'hat': 1}, stats={'str': 10}, data_version='example')
        worn = SimpleNamespace(
            item_per_slot={'hat': 2, 'ring1': 3, 'ring2': None}, stats={'str': 20},
            swapped=True, settings_key='same settings', data_version='example',
            swapped_for=last_swaps._input_key(char, model_input), rules=SOLVER_RULES_REVISION)
        char.minimal_solution = pickle.dumps(worn)
        stock = {item_id: SimpleNamespace(id=item_id, removed=False) for item_id in (2, 3)}
        structure = SimpleNamespace(get_item_by_id=stock.get)
        with patch.object(last_swaps, 'get_structure', return_value=structure, create=True), \
                patch.object(last_swaps, '_solution_of'), \
                patch.object(last_swaps, '_read', return_value=object()), \
                patch.object(last_swaps, '_better', return_value=True), \
                patch.object(last_swaps, '_worth_more', return_value=True), \
                patch.object(last_swaps, 'borrow_model', return_value=Mock()), \
                patch.object(last_swaps, 'return_model'), \
                patch.object(last_swaps, 'get_min_stats_digested_by_key', return_value={}), \
                patch.object(last_swaps, '_next', return_value=None):
            def kept(steps):
                return last_swaps.improve(
                    char, model_input, first.stats, first, last_swaps.time.monotonic() + 60,
                    settings='same settings', steps=steps)[1]

            self.assertEqual(worn.item_per_slot, kept(0).item_per_slot)
            stock[3].names = ('Aster',)
            for steps in (0, last_swaps.STEPS):
                with self.subTest(steps=steps):
                    self.assertIs(first, kept(steps))
            del stock[3]
            self.assertIs(first, kept(0))

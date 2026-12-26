import json
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase

from chardata import wakfu_build_file as files
from chardata import wakfu_deck, wakfu_enchant, wakfu_search, wakfu_spells_data
from chardata.solution import set_minimal_solution
from chardata.tests_wakfu_solve_obeys_every_rule_on_invented_items import (
    ALPHA, BETA_BREED, HELM_A, LEVEL, InventedItemsCase)
from chardata.wakfu_invented_sublimations import block, use_block
from chardata.wakfu_solution import WakfuSolution
from chardata.wakfu_solution_for_tests import make_char


class DeckLevelTests(InventedItemsCase, TestCase):
    def test_only_a_restored_set_of_the_same_class_opens_its_extra_slot(self):
        rules = use_block(self, block())
        rules.ACTIVE_SLOT_LEVELS = (1, 50)
        char = make_char(get_user_model().objects.create_user('reader'), level=40,
                         class_id=ALPHA, preset='mule', elements=(), runes='none',
                         sublimations='none', passives='none', aptitudes='none')
        set_minimal_solution(char, WakfuSolution(
            level=LEVEL, class_id=ALPHA, preset='mule', item_per_slot={'HEAD': HELM_A}))
        deck = wakfu_deck.Deck((74, 71), ())
        wakfu_deck.store(char, deck)
        role = files.wakfu_value.Role((), 'distance', shares={'mule': 1})
        with mock.patch.object(files.wakfu_presets, 'role', return_value=role), \
                mock.patch.object(files.wakfu_solution, 'current_data_version', return_value='1.0'), \
                mock.patch.object(files, 'get_structure', return_value=self.structure), \
                mock.patch.object(wakfu_enchant, 'get_structure', return_value=self.structure), \
                mock.patch.object(wakfu_search, 'key_now', return_value=None), \
                mock.patch.object(files, '_turn', return_value=(None, None)), \
                mock.patch.object(wakfu_spells_data, 'index', return_value=None), \
                mock.patch.object(wakfu_spells_data, 'active_unlocks', return_value={71: 1, 74: 1}):
            payload = files.export_build(char)
            restored = files.read(json.dumps(payload))
            self.assertIsNotNone(restored.solution, restored.warnings)
            self.assertEqual((40, LEVEL), (restored.level, restored.solution.level))
            self.assertEqual(deck, restored.deck)
            self.assertNotIn('deck', restored.warnings)
            for change in ({'class_id': BETA_BREED}, {'worn': {}}):
                with self.subTest(change=change):
                    other = dict(payload, set={**payload['set'], **change})
                    reading = files.read(json.dumps(other))
                    self.assertEqual((74,), reading.deck.actives)
                    self.assertIn('deck', reading.warnings)

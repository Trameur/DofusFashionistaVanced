from unittest import mock

from chardata.tests_wakfu_solve_obeys_every_rule_on_invented_items import (
    ALPHA, CRIT_HELM, LEVEL, InventedItemsCase)
from chardata.wakfu_invented_sublimations import block, use_block
from fashionistapulp import wakfu_closest, wakfu_presets, wakfu_value


class AMinimumBelowTheBaseTests(InventedItemsCase):
    def test_a_locked_penalty_can_leave_a_negative_total(self):
        use_block(self, block())
        role = wakfu_value.Role((), 'distance', shares={'mule': 1})
        with mock.patch.object(wakfu_presets, 'role', return_value=role):
            reached, reason = wakfu_closest.nearest_minimums(
                self.structure, level=LEVEL, class_id=ALPHA, preset='mule', elements=(),
                locked=((CRIT_HELM, 'HEAD'),), minimums={'ferocity': 0}, seconds=20,
                aptitudes=None, runes='none', sublimations='none', passives='none')
        self.assertIsNone(reason)
        self.assertEqual({'ferocity': -3}, reached)

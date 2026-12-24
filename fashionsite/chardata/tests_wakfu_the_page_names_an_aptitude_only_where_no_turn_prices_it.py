"""The result page names an aptitude as not compared only where no turn of the role prices it."""
import os
import types

from django.test import SimpleTestCase

from chardata import wakfu_guide_tables, wakfu_solution
from fashionistapulp import wakfu_presets, wakfu_solve
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.structure import get_structure

ENIRIPSA = 7
LEVEL = 245
ARMOR_GIVEN, HEALS_PERFORMED, INDIRECT = 6, 38, 39


class ThePageNamesAnAptitudeOnlyWhereNoTurnPricesItTests(SimpleTestCase):
    def setUp(self):
        if not os.path.exists(get_items_db_path('wakfu')):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.structure = get_structure('wakfu')

    def left_out(self, preset):
        role = wakfu_presets.role(ENIRIPSA, preset, ('fire',), LEVEL)
        model = wakfu_solve.preset_turns(self.structure, LEVEL, ENIRIPSA, role)[0]
        return wakfu_solution._left_out(self.structure, LEVEL, None, types.SimpleNamespace(
            turn=None, turn_model=model, runes={}, sublimation_mode=None, passive_mode=None,
            aptitude_mode='solve', aptitudes={HEALS_PERFORMED: 10, INDIRECT: 5}))

    def test_a_heal_build_does_not_name_the_heals_performed(self):
        self.assertEqual([INDIRECT], self.left_out('heal')['aptitudes'])

    def test_a_damage_build_names_the_heals_performed(self):
        self.assertEqual([HEALS_PERFORMED, INDIRECT],
                         self.left_out('damage_mixed_single')['aptitudes'])

    def test_a_result_without_a_turn_prices_none(self):
        self.assertEqual(set(), wakfu_solve.priced_aptitudes(None))

    def test_the_guide_names_no_aptitude_a_role_prices(self):
        named = wakfu_guide_tables.unweighed_aptitudes()
        self.assertIn(INDIRECT, named)
        self.assertFalse({ARMOR_GIVEN, HEALS_PERFORMED} & set(named))

"""The best turn a page shows for a Wakfu set is the turn the search valued it by."""
import collections
import os

from django.test import SimpleTestCase

from fashionistapulp import wakfu_presets, wakfu_solve, wakfu_turn
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.structure import get_structure

LEVEL = 245
#: 17 is no class of the client
CLASSES = tuple(range(1, 17)) + (18, 19, 20)
TOTALS = collections.Counter({
    'ap': 13, 'mp': 6, 'wp': 8, 'range': 3, 'hp': 9000, 'ferocity': 60, 'dmg_in_percent': 1500,
    'dmg_fire_percent': 900, 'dmg_water_percent': 900, 'dmg_earth_percent': 900,
    'dmg_air_percent': 900, 'melee_dmg': 700, 'ranged_dmg': 500, 'berserk_dmg': 400,
    'final_dmg_in_percent': 30})
ELEMENTS = ('fire', 'water', 'earth', 'air')


class EveryWakfuPageShowsTheTurnTheSearchValues(SimpleTestCase):

    def setUp(self):
        if not os.path.exists(get_items_db_path('wakfu')):
            self.skipTest('no Wakfu database built; run update_data_wakfu.py')
        self.structure = get_structure('wakfu')

    def turns(self, class_id, preset, **changes):
        role = wakfu_presets.role(class_id, preset, ELEMENTS, LEVEL)._replace(**changes)
        turns, _names, spells, mechanics = wakfu_solve.preset_turns(
            self.structure, LEVEL, class_id, role)
        return turns, wakfu_solve.preset_class_turn(spells, turns, TOTALS, mechanics)

    def test_the_damage_shown_is_the_damage_the_search_values_for_every_class(self):
        for class_id in CLASSES:
            for preset in ('damage_melee_single', 'damage_distance_area'):
                for berserk in (False, True):
                    with self.subTest(class_id=class_id, preset=preset, berserk=berserk):
                        turns, shown = self.turns(class_id, preset, berserk=berserk)
                        self.assertEqual(turns.models['damage'].damage(TOTALS), shown.damage)

    def test_a_mixed_reach_shows_the_better_of_its_two_turns(self):
        for class_id in CLASSES:
            with self.subTest(class_id=class_id):
                turns, shown = self.turns(class_id, 'damage_mixed_single')
                self.assertEqual(max(turns.models[reach].damage(TOTALS)
                                     for reach in ('melee', 'distance')), shown.damage)

    def test_the_casts_are_those_the_client_allows_unless_others_are_given(self):
        turns, shown = self.turns(8, 'damage_melee_single')
        spells = tuple(turns.models['damage'].spells.values())
        allowed = wakfu_turn.game_limits(LEVEL)['limits']
        self.assertTrue(shown.casts)
        for ident, count in collections.Counter(shown.casts).items():
            if allowed.get(ident):
                self.assertLessEqual(count, allowed[ident])
        once = wakfu_turn.set_turn(spells, turns.role, TOTALS, LEVEL,
                                   limits={spell.id: 1 for spell in spells})
        self.assertEqual({1}, set(collections.Counter(once.casts).values()))

    def test_a_role_without_a_damage_share_has_no_turn(self):
        self.assertIsNone(self.turns(8, 'mule')[1])

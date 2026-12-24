import sys
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'itemscraper'))

import generate_wakfu_special_items as generator  # noqa: E402
from fashionistapulp import wakfu_sublimations, wakfu_turn  # noqa: E402

try:
    from fashionistapulp import wakfu_special_items as block
except ImportError:
    block = None

ROUND = [[], [], [], [], [], [1003], []]
HERD_PROTECTOR = 7005
TOP = 245
# Its two action points come on every other turn, the second one the first time
LEFT_OUT = {('state', 4570)}
# (passive, stat, value at level 245) as the client's own text gives them
FIXED = ((7005, 'final_dmg_in_percent', -20), (6992, 'final_dmg_in_percent', 25),
         (6992, 'armor_given_percent', -100), (4795, 'hp', 735),
         (8677, 'final_heal_in_percent', 25))
SHARES = ((7005, 'hp', 300), (5051, 'hp', 800), (5453, 'hp', 800), (7217, 'hp', 400),
          (6277, 'hp', 400))
LOST = ((5192, 'tackle'), (7993, 'tackle'), (7957, 'dodge'), (8273, 'dodge'))


class AStartOfFightBonusIsCountedWhereverItSitsTests(TestCase):
    def test_a_fixed_stat_of_the_first_round_is_read_for_every_stat(self):
        analysis = generator.analyse([])
        for key in ('FINAL_DMG_IN_PERCENT', 'TACKLE', 'HP', 'AP'):
            with self.subTest(key=key):
                self.assertEqual('A', generator.keyed_family(
                    key, {generator.ROUND_START}, analysis, False)[0])

    def test_no_plain_start_of_fight_stat_is_left_out_but_the_listed_ones(self):
        if block is None:
            self.skipTest('no wakfu_special_items.py')
        folder = generator.CLIENT_DIR / block.CLIENT_VERSION
        if not (folder / 'tables.json').exists():
            self.skipTest('the decoded client is not here')
        inputs = generator.load_inputs(generator.CLIENT_DIR, generator.RAW_DIR)
        leaves = generator.build(inputs)[3]
        found = {source for source, all_of_it in leaves.items() for leaf in all_of_it
                 if leaf.key and leaf.family not in 'ABCIJ'
                 and set(leaf.triggers) <= generator.FIGHT_START
                 and not any(text.strip() for text in leaf.criteria)}
        self.assertEqual(LEFT_OUT, found)

    def test_the_passives_hold_the_values_the_client_writes(self):
        if block is None:
            self.skipTest('no wakfu_special_items.py')
        for passive, key, value in FIXED:
            with self.subTest(passive=passive, key=key):
                lines = block.PASSIVES[passive]['lines']
                self.assertEqual([value], [p0 + p1 * TOP for _family, name, p0, p1, _guards
                                           in lines if name == key])
        for passive, key, value in SHARES:
            with self.subTest(passive=passive, key=key):
                self.assertEqual([value], [p0 + p1 * TOP for _family, name, p0, p1, _guards
                                           in block.PASSIVES[passive]['shares'] if name == key])
        for passive, key in LOST:
            with self.subTest(passive=passive, key=key):
                self.assertIn((key, key, -1), [tuple(one[:2]) + (one[4],) for one
                                               in block.PASSIVES[passive]['conversions']])

    def test_the_malus_reaches_the_figures_of_the_page(self):
        if block is None:
            self.skipTest('no wakfu_special_items.py')
        lines, reports = wakfu_sublimations.fight_lines(
            [(wakfu_sublimations.PASSIVE, HERD_PROTECTOR)], {}, TOP, 1)
        self.assertEqual({'final_dmg_in_percent': -20, 'hp': 735}, dict(lines))
        self.assertEqual([(wakfu_sublimations.PASSIVE, HERD_PROTECTOR)], list(reports))


class ALaterHitIsAddedToTheHitTests(TestCase):
    def modes(self, text):
        return [clause[5] for clause in wakfu_turn.read_clauses(text, None)]

    def test_a_hit_on_a_later_event_a_bounce_or_a_collision_replaces_nothing(self):
        self.assertEqual(['hit', 'adds'], self.modes(
            'Dommage : 105 Quand le Crâ consomme 15 de Précision : - Dommage : 13 (directs)'))
        self.assertEqual(['hit', 'adds'], self.modes(
            'Dommage : 97 Rebondit sur un ennemi - Rebond : Dommage : 180'))

    def test_a_stronger_version_of_the_hit_still_replaces_it(self):
        self.assertEqual(['hit', 'instead'], self.modes(
            'Dommage : 294 Tir précis : Dommage : 351 - Consomme 105 de Précision'))

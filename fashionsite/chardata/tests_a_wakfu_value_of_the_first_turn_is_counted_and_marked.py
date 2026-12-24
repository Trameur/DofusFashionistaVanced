import html
import sys
import unittest
from pathlib import Path

from django.test import SimpleTestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))

import generate_wakfu_special_items as generator  # noqa: E402
from chardata.tests_every_live_wakfu_state_line_has_a_family import (  # noqa: E402
    ACTIONS, CHARACTERISTICS, effect)
from chardata import wakfu_solution_page  # noqa: E402
from chardata.solution import set_minimal_solution  # noqa: E402
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution  # noqa: E402
from fashionistapulp.structure import get_structure  # noqa: E402

try:
    from fashionistapulp import wakfu_special_items as live
except ImportError:
    live = None

ROUND, TURN, TURN_END = [1003], [1001], [1002]
ODD, EVEN = ('(GetFightCurrentTableTurn() %% 2) == %d' % rest for rest in (1, 0))
FIRE, WATER = 122, 123
# Penalties behind a test the fight settles (the weapon of the hit, the spell cast
# or an earlier action), or that belong to another passive of the deck
LEFT_OUT = {
    ('state', 1348, 'ap'), ('state', 6817, 'final_dmg_in_percent'),
    ('state', 6818, 'final_dmg_in_percent'), ('state', 8379, 'final_dmg_in_percent'),
    ('state', 8379, 'final_heal_in_percent'), ('state', 8379, 'armor_given_percent'),
    ('passive', 5353, 'final_dmg_in_percent'),
    ('passive', 7184, 'final_dmg_in_percent'), ('passive', 7185, 'final_dmg_in_percent'),
    ('passive', 7203, 'ferocity')}


def on(verbs=(), ends=()):
    """The seven arrays of an effect that comes with `verbs` and goes with `ends`."""
    found = [[] for _ in range(7)]
    found[generator.TRIGGER_LETTERS.index('V')] = list(verbs)
    found[generator.TRIGGER_LETTERS.index('S')] = list(ends)
    return found


def told(*effects):
    """The entry of a state whose one effect is the first of `effects`, the others under it."""
    texts = {'texts': {'state_names': {'en': {}}, 'state_descriptions': {'en': {}},
                       'spell_names': {'en': {}}, 'effect_texts': {'en': {}},
                       'action_texts': {'en': dict(
                           ACTIONS, **{str(WATER): '[#charac DMG_WATER_PERCENT] [#1]%',
                                       '31': '[#charac AP] [#1]'})}}}
    client = {'effects': list(effects), 'spells': [],
              'states': [{'id': 1, 'bcw': '', 'effect_ids': [effects[0]['id']], 'max_level': 0}],
              'groups': [{'id': effects[0]['id'], 'effect_ids': [one['id'] for one in effects[1:]]}]}
    return generator.Tables(client, texts, {'characteristics': dict(
        CHARACTERISTICS, DMG_WATER_PERCENT=22, AP=1)}).entry([effects[0]['id']], {1})[0]


class TheMomentsOfTheFirstTurnTests(SimpleTestCase):
    def test_a_turn_test_counts_when_it_holds_on_the_first_turn(self):
        for criterion, lines in ((ODD, [('A', 'dmg_fire_percent', -25, 0, ())]), (EVEN, [])):
            with self.subTest(criterion=criterion):
                entry = told(effect(10, 330, triggers=on(ROUND)),
                             effect(11, FIRE, [-25, 0], criterion, on(ends=[1004])))
                self.assertEqual((lines, bool(lines)), (entry['lines'], entry['first_turn']))
                self.assertEqual(not lines, any(
                    generator.ANOTHER_TURN in why for *_rest, why in entry['uncounted']))

    def test_what_the_first_round_gives_for_good_is_not_marked(self):
        entry = told(effect(10, 330, [], 'GetFightCurrentTableTurn() == 1', on(ROUND)),
                     effect(11, FIRE, [5, 0]))
        self.assertEqual(([('A', 'dmg_fire_percent', 5, 0, ())], False),
                         (entry['lines'], entry['first_turn']))

    def test_what_each_of_the_turns_of_the_bearer_gives_is_counted_and_not_marked(self):
        entry = told(effect(10, 330, triggers=on(TURN)), effect(11, FIRE, [5, 0]))
        self.assertEqual(([('A', 'dmg_fire_percent', 5, 0, ())], False),
                         (entry['lines'], entry['first_turn']))

    def test_action_points_of_a_turn_stay_left_out(self):
        entry = told(effect(10, 330, triggers=on(TURN)), effect(11, 31, [1, 0]))
        self.assertEqual(([], 'H'), (entry['lines'], entry['family']))

    def test_what_comes_at_the_end_of_a_turn_is_left_out(self):
        entry = told(effect(10, 330, triggers=on(TURN_END)), effect(11, FIRE, [-5, 0]))
        self.assertEqual([], entry['lines'])

    def test_a_penalty_met_at_full_life_or_up_close_is_counted_and_a_bonus_is_not(self):
        for test in ('GetTotalHpInPercent("target") >= 80',
                     'GetDistanceBetweenCasterAndTarget() < 7'):
            with self.subTest(test=test):
                entry = told(effect(10, 330, [], test, on(TURN)),
                             effect(11, FIRE, [-5, 0]), effect(12, WATER, [15, 0]))
                self.assertEqual([('A', 'dmg_fire_percent', -5, 0, ())], entry['lines'])
                self.assertEqual(1, len(entry['uncounted']))


class TheLiveBlockTellsTheFirstTurnTests(SimpleTestCase):
    def setUp(self):
        if live is None:
            self.skipTest('no wakfu_special_items.py; run '
                          'itemscraper/generate_wakfu_special_items.py')

    def worth(self, ident, entries=None):
        entry = (entries or live.STATES)[ident]
        return {key: (p0, p1) for _family, key, p0, p1, _guards in entry['lines']}, entry

    def test_each_value_that_changes_with_the_round_is_the_one_of_the_first(self):
        for ident, lines in (
                (7254, {'final_dmg_in_percent': (-25, 0), 'final_heal_in_percent': (25, 0),
                        'armor_given_percent': (25, 0)}),
                (6030, {'willpower': (0, -10)}), (5252, {'final_dmg_in_percent': (25, 0)}),
                (5450, {'final_dmg_in_percent': (2, 0)}), (6014, {'block': (0, 1.5)}),
                (6039, {'ferocity': (0, 1)}), (5986, {'block': (0, 5)})):
            with self.subTest(state=ident):
                found, entry = self.worth(ident)
                self.assertEqual((lines, True), (found, entry['first_turn']))
        for ident, lines in ((764, {'final_dmg_in_percent': (-20, 0)}),
                             (5353, {'willpower': (20, 0)})):
            with self.subTest(passive=ident):
                found, entry = self.worth(ident, live.PASSIVES)
                self.assertEqual((lines, True), (found, entry['first_turn']))

    def test_the_penalties_a_turn_meets_as_a_rule_are_counted(self):
        for ident, key, value in ((7071, 'res_in_percent', -50), (7072, 'res_in_percent', -40),
                                  (7073, 'res_in_percent', -50),
                                  (7874, 'final_dmg_in_percent', -15),
                                  (7870, 'final_dmg_in_percent', -10)):
            with self.subTest(state=ident):
                found, entry = self.worth(ident)
                self.assertEqual({key: (value, 0)}, found)
                self.assertTrue(entry['uncounted'])

    def test_no_penalty_of_the_first_turn_is_left_out_but_the_ones_an_event_settles(self):
        folder = generator.CLIENT_DIR / live.CLIENT_VERSION
        if not (folder / 'tables.json').exists():
            self.skipTest('the decoded client the block was generated from is not here')
        allowed = generator.FIGHT_START | {generator.TURN_START} | generator.AFTER_THE_TURN
        leaves = generator.build(generator.load_inputs(generator.CLIENT_DIR,
                                                       generator.RAW_DIR))[3]
        self.assertEqual(LEFT_OUT, {
            source + (leaf.key,) for source, found in leaves.items() for leaf in found
            if leaf.key and leaf.family not in 'ABC' and generator.is_penalty(leaf)
            and set(leaf.triggers) <= allowed
            and generator.ANOTHER_TURN not in (leaf.reason or '')})


@unittest.skipIf(live is None, 'the block of the special items is not built')
class ThePageNamesWhatItCountsForTheFirstTurnTests(ResultPageCase):
    LUNATIC, FIRST_TURN_PASSIVE, INFLEXIBILITY = 7254, 764, 5445

    def test_the_result_page_marks_and_names_a_value_of_the_first_turn(self):
        solution = make_solution(
            self.char, passives=(self.FIRST_TURN_PASSIVE,),
            states=((('state', self.LUNATIC), 1, 1, 1), (('state', self.INFLEXIBILITY), 1, 1, 1)))
        set_minimal_solution(self.char, solution)
        page = wakfu_solution_page.build(get_structure('wakfu'), solution, 'en')
        marked = {one['name']: one['first_turn'] for one in page['states'] + page['passives']}
        self.assertEqual([True, True, False], [
            marked[entry['name']] for entry in (
                live.STATES[self.LUNATIC], live.PASSIVES[self.FIRST_TURN_PASSIVE],
                live.STATES[self.INFLEXIBILITY])])
        self.assertEqual({name for name, first in marked.items() if first},
                         set(page['left_out']['first_turn']))
        text = html.unescape(self.text())
        self.assertEqual(2, text.count('Counted for the first turn'))
        self.assertIn('counted as on the first turn only:', text)

    def test_a_set_without_such_a_value_says_nothing_of_it(self):
        self.assertNotIn('ounted for the first turn', self.text())
        self.assertNotIn('counted as on the first turn only', self.text())

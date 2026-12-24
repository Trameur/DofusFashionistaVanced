import collections
import sys
from pathlib import Path

from django.test import SimpleTestCase

from fashionistapulp import wakfu_sublimations
from chardata.wakfu_invented_sublimation_model import (
    ALPHA, LEVEL, SublimationModelCase, block, state, use_block)

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))

import wakfu_fight_criteria  # noqa: E402

try:
    from fashionistapulp import wakfu_special_items as live
except ImportError:
    live = None

SUM, ANY = wakfu_sublimations.SUM, wakfu_sublimations.ANY
STATE_LEVEL, SUBLIMATION = wakfu_sublimations.STATE_LEVEL, wakfu_sublimations.SUBLIMATION
OTHER = ALPHA + 1
BREEDS = {'IOP': ALPHA, 'CRA': OTHER}


def over(key, bound):
    return (SUM, ((key, 1),), '>', bound)


def one_of(*alternatives):
    return (ANY, None, '', tuple(alternatives))


def passive(lines=(), conditions=(), conversions=(), shares=()):
    return {'name': 'Passive', 'breed': ALPHA, 'unlock': 1, 'family': 'B', 'lines': list(lines),
            'shares': list(shares), 'conditions': list(conditions),
            'conversions': list(conversions), 'uncounted': []}


class TheCriterionReaderTests(SimpleTestCase):
    def read(self, text):
        return wakfu_fight_criteria.alternatives(text, BREEDS)

    def test_an_or_gives_one_alternative_a_side(self):
        found = self.read('GetCharacMax("WP", "caster") >= 8 or (IsBreed("caster", "CRA") and '
                          'GetCharac("AP") <= 3)')
        self.assertEqual([((SUM, (('ap', 1),), '<=', 3), ('IsBreed', None, '==', OTHER)),
                          ((SUM, (('wp', 1),), '>=', 8),)], found)

    def test_a_sum_of_stats_is_compared_with_another_stat_and_with_the_level(self):
        self.assertEqual(
            [((SUM, (('ap', 1), ('mp', 1), ('wp', -1)), '>', 0),)],
            self.read('(GetCharac("AP") + GetCharac("MP")) > GetCharac("WP", "caster")'))
        self.assertEqual(
            [((SUM, ((wakfu_sublimations.LEVEL_TERM, 1), ('dodge', -1)), '>', 0),)],
            self.read('GetCharac("DODGE", "caster") < GetLevel("caster")'))

    def test_a_remainder_is_written_out_number_by_number(self):
        found = self.read('(GetCharac("AP", "caster") % 2) == 1')
        self.assertEqual(set(range(1, wakfu_fight_criteria.MOST_POINTS + 1, 2)),
                         {together[0][3] for together in found})

    def test_a_criterion_that_asks_the_fight_is_left_alone(self):
        for text in ('GetCharac("AP") > 1 and HasState(1)', 'GetCharacInPct("HP") > 50',
                     'GetCharac("ARMOR", "triggeringTarget") > 0', 'not (GetCharac("AP") > 1)',
                     'GetCharac("AP") > 1 or IsBreed("caster", "NOBODY")'):
            with self.subTest(text=text):
                self.assertIsNone(self.read(text))

    def test_three_equal_stats_are_one_alternative_however_they_are_paired(self):
        def equal(*pairs):
            return '(%s)' % ' and '.join(
                'GetCharac("%s") == GetCharac("%s")' % pair for pair in pairs)
        a, b, c, d = 'AP', 'MP', 'WP', 'DODGE'
        found = self.read(' or '.join(
            (equal((a, b), (b, c)), equal((c, a), (a, b)), equal((b, c), (c, d)))))
        self.assertEqual(2, len(found))
        self.assertIn(((SUM, (('ap', 1), ('mp', -1)), '==', 0),
                       (SUM, (('ap', 1), ('wp', -1)), '==', 0)), found)

    def test_and_and_or_with_no_bracket_keep_the_reading_that_implies_the_other(self):
        a, b, c = ('GetCharac("%s") > 1' % key for key in ('AP', 'MP', 'WP'))
        self.assertEqual(self.read('(%s) and (%s or %s)' % (a, b, c)),
                         self.read('%s and %s or %s and %s' % (a, b, c, a)))

    def test_a_turn_number_is_answered_for_the_turn_asked(self):
        for text, turn, answer in (
                ('(GetFightCurrentTableTurn() % 2) == 1', 1, 'True'),
                ('(GetFightCurrentTableTurn() % 2) == 0', 1, 'False'),
                ('(GetFightCurrentTableTurn() % 2) == 0', 2, 'True'),
                ('GetFightCurrentTableTurn() <= 10', 1, 'True'),
                ('GetFightCurrentTableTurn() > 1', 1, 'False')):
            with self.subTest(text=text, turn=turn):
                self.assertEqual(answer, wakfu_fight_criteria.at_turn(text, turn))


class ThePageReadsEachAlternativeTests(SimpleTestCase):
    def lines(self, condition, totals, class_id=ALPHA, level=LEVEL):
        use_block(self, block(passives={
            1: passive(lines=[('B', 'ferocity', -20, 0, (0,))], conditions=[condition])}))
        return wakfu_sublimations.fight_lines(
            [(wakfu_sublimations.PASSIVE, 1)], totals, level, class_id)[0]

    def test_a_penalty_holds_as_soon_as_one_alternative_does(self):
        condition = one_of((over('ap', 9),), (over('mp', 5), over('wp', 5)))
        for totals, lost in (({}, False), ({'ap': 10}, True), ({'mp': 6}, False),
                             ({'mp': 6, 'wp': 6}, True), ({'ap': 10, 'mp': 6, 'wp': 6}, True)):
            with self.subTest(totals=totals):
                self.assertEqual({'ferocity': -20} if lost else {},
                                 self.lines(condition, totals))

    def test_the_level_and_the_class_are_read_too(self):
        below = (SUM, ((wakfu_sublimations.LEVEL_TERM, 1), ('dodge', -1)), '>', 0)
        self.assertEqual({'ferocity': -20}, self.lines(below, {'dodge': 99}, level=100))
        self.assertEqual({}, self.lines(below, {'dodge': 100}, level=100))
        classes = one_of((over('ap', 9),), (('IsBreed', None, '==', OTHER),))
        self.assertEqual({}, self.lines(classes, {}))
        self.assertEqual({'ferocity': -20}, self.lines(classes, {}, class_id=OTHER))


class TheSolverPaysThePenaltyThePageShowsTests(SublimationModelCase):
    def solve(self, weights, *alternatives, lines=(), **parts):
        self.invent(passives={1: passive(
            lines=[('A', 'ferocity', 30, 0, ()), ('B', 'ferocity', -20, 0, (0,)), *lines],
            conditions=[one_of(*alternatives)], **parts)})
        build, worn = self.sublimate(weights, sublimations=None, passives='solve')
        self.assert_objective_is_read_back(build, worn)
        self.assertEqual([], self.rules_broken(worn))
        return build, worn, worn.totals['ferocity'] - worn.sheet_totals['ferocity']

    def test_it_is_paid_when_either_alternative_holds(self):
        for key in ('melee_dmg', 'critical_bonus'):
            with self.subTest(key=key):
                _build, worn, gain = self.solve(
                    {'ferocity': 1, key: 100}, (over('melee_dmg', 0),),
                    (over('critical_bonus', 0),), lines=[('A', key, 1, 0, ())])
                self.assertEqual([1], worn.passives)
                self.assertEqual(10 if worn.sheet_totals[key] > 0 else 30, gain)

    def test_it_is_not_paid_when_none_holds(self):
        _build, worn, gain = self.solve(
            {'ferocity': 1}, (over('melee_dmg', 10 ** 6),), (over('critical_bonus', 10 ** 6),))
        self.assertEqual(([1], 30), (worn.passives, gain))

    def test_an_alternative_for_another_class_is_dropped_and_one_for_this_class_settles_it(self):
        far = (over('melee_dmg', 10 ** 6),)
        for breed, gain in ((OTHER, 30), (ALPHA, 10)):
            with self.subTest(breed=breed):
                self.assertEqual(gain, self.solve(
                    {'ferocity': 1}, far, (('IsBreed', None, '==', breed),))[2])

    def test_a_shape_the_solver_does_not_read_is_left_out_with_a_note(self):
        self.invent(passives={1: passive(
            lines=[('A', 'ferocity', 30, 0, ()), ('B', 'ferocity', 5, 0, (0, 1))],
            conditions=[one_of((over('ap', 1), over('mp', 1)), (over('wp', 1),)),
                        one_of((over('ap', 2), over('mp', 2)), (over('wp', 2),))])})
        build, worn = self.sublimate({'ferocity': 1}, sublimations=None, passives='solve')
        self.assertEqual([1], worn.passives)
        self.assertEqual(1, len([note for note in build.notes if 'not read' in note]))


class ALineOfSomeLevelsOfAStateTests(SublimationModelCase):
    LINES = [('B', 'ferocity', 3, 0, (0,)), ('B', 'ferocity', 50, 0, (1,))]
    CONDITIONS = [(STATE_LEVEL, None, '==', 1), (STATE_LEVEL, None, '>=', 2)]

    def test_the_page_reads_the_line_of_the_level_counted(self):
        use_block(self, block(states={1: state(self.LINES, self.CONDITIONS, cap=2)},
                              sublimations={10: (1, 1, 'normal', ())}))
        for times, value in ((1, 3), (2, 50), (3, 50)):
            with self.subTest(times=times):
                self.assertEqual({'ferocity': value}, wakfu_sublimations.fight_lines(
                    [(SUBLIMATION, 10)] * times, {}, LEVEL, ALPHA)[0])

    def test_the_solver_stacks_it_to_the_level_that_pays(self):
        self.invent({1: state(self.LINES, self.CONDITIONS, cap=2)}, {10: (1, 1, 'normal', ())})
        build, worn = self.sublimate({'ferocity': 1})
        self.assertEqual(50, worn.totals['ferocity'] - worn.sheet_totals['ferocity'])
        self.assert_objective_is_read_back(build, worn)

    def test_the_most_a_state_adds_is_its_best_level_and_not_the_sum_of_all(self):
        use_block(self, block(states={1: state(self.LINES, self.CONDITIONS, cap=2)},
                              sublimations={10: (1, 1, 'normal', ())}))
        self.assertEqual(50, wakfu_sublimations.most_added('ferocity'))


class TheLiveBlockTests(SimpleTestCase):
    def setUp(self):
        if live is None:
            self.skipTest('no wakfu_special_items.py; run '
                          'itemscraper/generate_wakfu_special_items.py')

    def fight(self, name, totals, times=1, level=245, class_id=1, passive=False):
        if passive:
            choices = [(wakfu_sublimations.PASSIVE, next(
                ident for ident, entry in live.PASSIVES.items() if entry['name'] == name))]
        else:
            item = min(item for item, row in live.SUBLIMATIONS.items()
                       if live.STATES[row[0]]['name'] == name and row[1] == 1)
            choices = [(SUBLIMATION, item)] * times
        return wakfu_sublimations.fight_lines(
            choices, collections.Counter(totals), level, class_id)[0]

    def test_the_two_penalties_of_an_element_above_another_mastery_are_paid(self):
        for element in ('fire', 'water', 'earth', 'air'):
            key = 'dmg_%s_percent' % element
            with self.subTest(element=element):
                self.assertEqual({'final_dmg_in_percent': -20},
                                 self.fight('Anatomy', {key: 101, 'backstab_bonus': 100}))
                self.assertEqual({}, self.fight('Anatomy', {key: 100, 'backstab_bonus': 100}))
                self.assertEqual({'final_dmg_in_percent': -15, 'final_heal_in_percent': 30},
                                 self.fight('Abnegation', {'dmg_in_percent': 60, key: 41,
                                                           'heal_in_percent': 100}))
                self.assertEqual({}, self.fight('Abnegation', {'dmg_in_percent': 60, key: 40,
                                                               'heal_in_percent': 100}))

    def test_odd_action_points_and_three_equal_masteries_are_read(self):
        self.assertTrue(self.fight('Herculean Strength', {'ap': 13}))
        self.assertEqual({}, self.fight('Herculean Strength', {'ap': 12}))
        three = {'dmg_fire_percent': 5, 'dmg_water_percent': 5, 'dmg_air_percent': 5}
        self.assertTrue(self.fight('Elementalism', three))
        self.assertEqual({}, self.fight('Elementalism', dict(three, dmg_air_percent=6)))
        pairs = {'dmg_fire_percent': 5, 'dmg_water_percent': 5}
        self.assertEqual({}, self.fight('Elementalism', pairs))

    def test_eight_wakfu_points_open_the_pact(self):
        self.assertEqual({'willpower': 10, 'block': 15}, self.fight('Wakfu Pact', {'wp': 8}))
        self.assertEqual({}, self.fight('Wakfu Pact', {'wp': 7}))

    def test_featherweight_pays_twice_its_level_a_movement_point_after_four_up_to_24(self):
        for level in (1, 2, 3, 4):
            for points in range(3, 13):
                with self.subTest(level=level, points=points):
                    worth = min(24, max(0, 2 * level * (points - 4)))
                    self.assertEqual({'final_dmg_in_percent': worth} if worth else {},
                                     self.fight('Featherweight', {'mp': points}, level))

    def test_topology_turns_the_dodge_into_armor_at_the_rate_of_its_level(self):
        for level in (1, 2, 3):
            with self.subTest(level=level):
                self.assertEqual({'dodge': -300, 'armor': 300 * level},
                                 self.fight('Topology', {'dodge': 300}, level))

    def test_the_block_becomes_armor_given_up_to_a_hundred(self):
        self.assertEqual({'block': -40, 'armor_given_percent': 40},
                         self.fight('Pacifist Pact', {'block': 40}, passive=True))
        self.assertEqual({}, self.fight('Pacifist Pact', {'block': 101}, passive=True))

    def test_the_earth_resistance_goes_to_the_three_others(self):
        item, level = next(
            (item, level) for item, rows in sorted(live.GEAR_STATES.items())
            for state_id, level in rows
            if live.STATES[state_id]['name'] == 'Terrestrial Transfer' and level == 10)
        lines = wakfu_sublimations.fight_lines(
            [(wakfu_sublimations.GEAR, item)],
            {'res_earth_percent': 300, 'res_in_percent': 200}, 245, 1)[0]
        self.assertEqual({'res_fire_percent': 50, 'res_water_percent': 50,
                          'res_air_percent': 50, 'res_earth_percent': -150}, lines)

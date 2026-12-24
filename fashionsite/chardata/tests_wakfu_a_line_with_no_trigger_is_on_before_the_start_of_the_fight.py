import unittest

from django.test import SimpleTestCase

from fashionistapulp import wakfu_sublimations
from fashionistapulp.wakfu_model import OUT_OF_COMBAT_CAPS
from chardata.wakfu_invented_sublimation_model import (
    ALPHA, LEVEL, SublimationModelCase, block, state, use_block)

try:
    from fashionistapulp import wakfu_special_items as live
except ImportError:
    live = None

SUBLIMATION, PASSIVE = wakfu_sublimations.SUBLIMATION, wakfu_sublimations.PASSIVE
HEAVY = dict(state(lines=[('A', 'mp', -1, 0, ()), ('A', 'hp', 10, 0, ())], cap=1), placed=(0,))
AT_THE_START = state(lines=[('A', 'mp', -1, 0, ())], cap=1)
ONE_MP = [('GetCharac', 'mp', '>=', 5)]
PER_MP = state(lines=[('B', 'ferocity', 30, 0, (0,))], conditions=ONE_MP, cap=1)
MOVED = state(conversions=[('mp', 'ferocity', 2, 0, 1, ())], cap=1)


def passive(found):
    return dict(found, breed=ALPHA, unlock=1)


class ALineWithNoTriggerIsReadByTheStartOfTheFightTests(SimpleTestCase):
    def lines(self, *states, mp=5):
        use_block(self, block(
            states=dict(enumerate(states, 1)),
            sublimations={at * 10: (at, 1, 'normal', ()) for at in range(1, len(states) + 1)}))
        choices = [(SUBLIMATION, at * 10) for at in range(1, len(states) + 1)]
        return wakfu_sublimations.fight_lines(choices, {'mp': mp}, LEVEL, ALPHA)[0]

    def test_a_malus_with_no_trigger_closes_the_condition(self):
        self.assertEqual({'mp': -1, 'hp': 10}, self.lines(HEAVY, PER_MP))
        self.assertEqual({'mp': -1, 'hp': 10}, self.lines(PER_MP, HEAVY))

    def test_one_more_on_the_sheet_opens_it_again(self):
        self.assertEqual(30, self.lines(HEAVY, PER_MP, mp=6)['ferocity'])

    def test_a_malus_of_the_same_moment_is_not_read(self):
        self.assertEqual(30, self.lines(AT_THE_START, PER_MP)['ferocity'])

    def test_a_conversion_moves_what_the_malus_leaves(self):
        self.assertEqual(10, self.lines(MOVED)['ferocity'])
        self.assertEqual(8, self.lines(HEAVY, MOVED)['ferocity'])

    def test_a_passive_is_read_the_same_way(self):
        use_block(self, block(passives={1: passive(HEAVY), 2: passive(PER_MP)}))
        lines, _reports = wakfu_sublimations.fight_lines(
            [(PASSIVE, 1), (PASSIVE, 2)], {'mp': 5}, LEVEL, ALPHA)
        self.assertNotIn('ferocity', lines)


class TheSearchReadsTheSameTotalsTests(SublimationModelCase):
    # The pieces and the class reach the most wakfu points the sheet may hold
    MOST = OUT_OF_COMBAT_CAPS['WP']
    PER_WP = state(lines=[('B', 'ferocity', 30, 0, (0,))],
                   conditions=[('GetCharac', 'wp', '>=', MOST)])
    MOVED = state(conversions=[('wp', 'ferocity', 5, 0, 1, ())])

    def solve(self, weights, reader):
        self.invent(passives={
            1: passive(dict(state(lines=[('A', 'wp', -1, 0, ()),
                                         ('A', 'critical_bonus', 10, 0, ())]), placed=(0,))),
            2: passive(reader)})
        return self.sublimate(weights, sublimations=None, passives='solve')

    def test_the_malus_and_the_condition_it_closes_are_not_taken_together(self):
        build, worn = self.solve({'critical_bonus': 1, 'ferocity': 1}, self.PER_WP)
        self.assertEqual([2], worn.passives)
        self.assert_objective_is_read_back(build, worn)
        build, worn = self.solve({'critical_bonus': 4, 'ferocity': 1}, self.PER_WP)
        self.assertEqual(0, worn.totals['ferocity'] - worn.sheet_totals['ferocity'])
        self.assert_objective_is_read_back(build, worn)

    def test_a_conversion_is_worth_what_the_malus_leaves(self):
        build, worn = self.solve({'critical_bonus': 1, 'ferocity': 1}, self.MOVED)
        self.assertEqual([1, 2], sorted(worn.passives))
        self.assertEqual(5 * (self.MOST - 1), worn.totals['ferocity'] - worn.sheet_totals['ferocity'])
        self.assertEqual([], self.rules_broken(worn))
        self.assert_objective_is_read_back(build, worn)


@unittest.skipIf(live is None, 'the special items block is not written')
class TheLiveBlockSaysWhichLinesHaveNoTriggerTests(SimpleTestCase):
    HEAVY_ARMOR, FEATHERWEIGHT = 7077, 7088

    def share(self, mp, *states):
        """The damage dealt Featherweight adds at its highest level with the states worn."""
        items = {}
        for ident, (at, level, _kind, _pattern) in live.SUBLIMATIONS.items():
            if at in states and level > items.get(at, (0, 0))[0]:
                items[at] = (level, ident)
        choices = [(SUBLIMATION, ident) for _level, ident in items.values()]
        _lines, reports = wakfu_sublimations.fight_lines(choices, {'mp': mp}, 245, 8)
        return reports[self.FEATHERWEIGHT].lines.get('final_dmg_in_percent', 0)

    def test_heavy_armor_takes_its_movement_point_before_featherweight_reads_it(self):
        self.assertLess(self.share(5, self.HEAVY_ARMOR, self.FEATHERWEIGHT),
                        self.share(5, self.FEATHERWEIGHT))
        self.assertEqual(self.share(5, self.FEATHERWEIGHT),
                         self.share(6, self.HEAVY_ARMOR, self.FEATHERWEIGHT))

    def test_a_placed_line_is_a_line_under_no_condition(self):
        for entry in list(live.STATES.values()) + list(live.PASSIVES.values()):
            for at in entry['placed']:
                self.assertEqual((), tuple(entry['lines'][at][4]), entry['name'])

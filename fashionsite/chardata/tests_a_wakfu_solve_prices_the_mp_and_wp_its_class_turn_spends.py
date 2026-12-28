import collections
import math
import types

from django.test import SimpleTestCase

from chardata.tests_wakfu_solve_obeys_every_rule_on_invented_items import HELMET, item
from chardata.tests_wakfu_turn_counts_rows_under_the_roles_conditions import InventedSpells
from chardata.wakfu_invented_sublimation_model import (
    ALPHA, LEVEL, SublimationModelCase, block, state, use_block)
from fashionistapulp import wakfu_turn, wakfu_value

REACH_HELM, STEP_HELM, WISE_HELM, FAR_HELM = 1701, 1702, 1703, 1704
OWN = (REACH_HELM, STEP_HELM, WISE_HELM, FAR_HELM)


def turn_of(**needs):
    """A turn worth 100 damage, half as much again for each {stat: total} a set reaches."""
    return types.SimpleNamespace(damage=lambda totals: 100 * 1.5 ** sum(
        totals[key] >= at for key, at in needs.items()))


class TheStepsOfATurnTests(SimpleTestCase):
    def setUp(self):
        use_block(self, block())
        self.role = wakfu_value.DamageDealer(('fire',), 'distance', defense=0)

    def steps(self, turn, **totals):
        return wakfu_value.step_options(self.role, 200, collections.Counter(totals), turn)

    def test_each_total_the_turn_needs_is_priced_at_what_it_adds(self):
        gain = 100 * math.log(1.5)
        for totals in ({'mp': 3, 'wp': 6}, {'mp': 8, 'wp': 9}, {}):
            with self.subTest(**totals):
                found = self.steps(turn_of(mp=5, wp=7), **totals)['resource_steps']
                self.assertEqual({'mp': [5], 'wp': [7]},
                                 {key: [at for at, _worth in rows] for key, rows in found.items()})
                for (_at, worth), in found.values():
                    self.assertAlmostEqual(gain, worth)

    def test_a_turn_that_spends_neither_gives_no_step(self):
        self.assertEqual({}, self.steps(turn_of(), mp=3, wp=6))
        self.assertEqual({}, self.steps(None, mp=3, wp=6))


class ASolveOnATurnThatSpendsMpTests(SublimationModelCase):
    @classmethod
    def catalogue(cls):
        return super().catalogue() + [
            item(REACH_HELM, HELMET, 'Reach Helm', ranged_dmg=1),
            item(STEP_HELM, HELMET, 'Step Helm', mp=1),
            item(WISE_HELM, HELMET, 'Wise Helm', wp=-1, ranged_dmg=2),
            item(FAR_HELM, HELMET, 'Far Helm', ranged_dmg=5)]

    def setUp(self):
        super().setUp()
        self.invent({1: state(lines=[('A', 'mp', 1, 0, ())])}, None, {REACH_HELM: [(1, 1)]})
        self.others = [one['id'] for one in self.catalogue() if one['id'] not in OWN]

    def worth_of(self, steps, helm):
        build, worn = self.sublimate({'ranged_dmg': 1}, sublimations='none',
                                     forbidden=self.others, locked=((helm, None),),
                                     resource_steps=steps)
        self.assert_objective_is_read_back(build, worn)
        return round(build.problem.objective_value)

    def test_a_set_gets_the_worth_of_every_step_its_total_reaches(self):
        steps = {'mp': ((2, 50), (4, 10), (5, 20)), 'wp': ((6, 7),)}
        for helm, worth in ((REACH_HELM, 1 + 10 + 7), (STEP_HELM, 10 + 7), (WISE_HELM, 2)):
            with self.subTest(helm=helm):
                self.assertEqual(worth, self.worth_of(steps, helm))

    def test_a_step_every_set_or_no_set_reaches_takes_no_column(self):
        build, _worn = self.sublimate({'ranged_dmg': 1}, sublimations='none',
                                      forbidden=self.others,
                                      resource_steps={'mp': ((3, 5), (4, 10), (9, 20))})
        self.assertEqual(['rs_mp_4'], self.columns(build, 'rs_'))

    def test_the_solve_wears_the_mp_a_spell_costs(self):
        spells = InventedSpells()
        self.addCleanup(spells.remove)
        two = [one for one in spells.book().spells(spells.CLASS, 200) if one.id in (1, 7)]
        role = wakfu_value.DamageDealer(('fire',), 'distance', defense=0)
        turn = wakfu_turn.TurnModel(two, role)
        for modes in ({}, {'sublimations': 'optimistic', 'passives': 'none'}):
            with self.subTest(**modes):
                result = wakfu_value._solve(self.structure, LEVEL, role,
                                            self.others + [REACH_HELM], 5, True, turn,
                                            class_id=ALPHA, **modes)
                self.assertEqual({STEP_HELM}, result.best.ids)
                self.assertEqual(4, result.best.totals['mp'])

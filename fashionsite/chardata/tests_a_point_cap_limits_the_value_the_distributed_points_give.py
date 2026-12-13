# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A maximum from points bounds the characteristic value the distributed points give, scrolls apart, and keys the remembered solve."""

from django.test import SimpleTestCase

from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.model import Model, ModelInput
from fashionistapulp.structure import set_current_game_version

OPTIONS = {'ap_exo': False, 'mp_exo': False, 'range_exo': False, 'dofus': True,
           'trophies': True, 'dragoturkey': True, 'seemyool': True, 'rhineetle': True,
           'prysmaradite': False, 'shields': True}
LEVEL = 200
POINTS = 5 * (LEVEL - 1)


class _NoGear:

    def __init__(self, found):
        self._found = found

    def __getattr__(self, name):
        return getattr(self._found, name)

    def get_available_or_items(self):
        return {}


class PointsOnlyModel(Model):
    """A model offering no piece, so only the characteristic points move the stats."""

    def create_structure(self):
        super().create_structure()
        self.structure = _NoGear(self.structure)
        self.items_list = []
        self.sets_list = []


def model_input(weights, point_caps=None, scrolled=None, minimums=None, char_class='Iop'):
    base = {name: 0 for name, _key in STATS_NAMES}
    base.update(scrolled or {})
    base.update({'AP': 7, 'MP': 3, 'Summon': 1, 'Prospecting': 100, 'Pods': 1000})
    extra = {} if point_caps is None else {'point_caps': point_caps}
    return ModelInput(LEVEL, base, dict(minimums or {}), {}, [], dict(weights), dict(OPTIONS),
                      char_class, POINTS, [], {}, **extra)


class _Solving(SimpleTestCase):

    version = 'dofus3'

    def setUp(self):
        set_current_game_version(self.version)
        self.addCleanup(set_current_game_version, 'dofus3')

    def solve(self, solve_input, status='Optimal'):
        model = PointsOnlyModel()
        model.setup(solve_input)
        model.run()
        self.assertEqual(status, model.get_solved_status())
        return model.get_stats() if status == 'Optimal' else None


class ACapBoundsTheDistributedValueTests(_Solving):

    def test_without_a_cap_the_points_go_past_the_cap_the_next_test_sets(self):
        self.assertGreater(self.solve(model_input({'agi': 1}))['agi'], 300)

    def test_the_cap_stops_agility_at_its_value(self):
        self.assertEqual(300, self.solve(model_input({'agi': 1}, {'agi': 300}))['agi'])

    def test_the_points_the_cap_saves_go_to_another_weighted_stat(self):
        free = self.solve(model_input({'agi': 1, 'vit': 0.01}))
        capped = self.solve(model_input({'agi': 1, 'vit': 0.01}, {'agi': 300}))
        self.assertEqual(300, capped['agi'])
        self.assertGreater(capped['vit'], free['vit'])

    def test_a_cap_of_zero_gives_the_stat_nothing(self):
        self.assertEqual(0, self.solve(model_input({'agi': 1}, {'agi': 0}))['agi'])

    def test_a_cap_below_a_minimum_the_points_alone_must_reach_is_infeasible(self):
        self.solve(model_input({'agi': 1}, {'agi': 100}, minimums={'Agility': 200}), 'Infeasible')


class NoCapChangesNothingTests(_Solving):

    def test_empty_caps_give_the_same_points_as_no_caps(self):
        weights = {'agi': 1, 'str': 0.5, 'vit': 0.1}
        self.assertEqual(self.solve(model_input(weights)), self.solve(model_input(weights, {})))

    def test_a_pooled_model_forgets_the_cap_of_its_previous_solve(self):
        model = PointsOnlyModel()
        model.setup(model_input({'agi': 1}, {'agi': 300}))
        model.run()
        self.assertEqual(300, model.get_stats()['agi'])
        model.setup(model_input({'agi': 1}))
        model.run()
        self.assertGreater(model.get_stats()['agi'], 300)


class ARetroCapCountsThePointsAboveTheScrollsTests(_Solving):

    version = 'retro'

    def test_the_cap_counts_the_value_from_points_alone(self):
        stats = self.solve(model_input({'agi': 1}, {'agi': 120}, scrolled={'Agility': 50}))
        self.assertEqual(120, stats['agi'])

    def test_without_a_cap_retro_still_spends_past_it(self):
        self.assertGreater(self.solve(model_input({'agi': 1}, scrolled={'Agility': 50}))['agi'], 120)


class TheCapKeysTheRememberedSolveTests(SimpleTestCase):

    def test_two_inputs_differing_by_a_cap_do_not_share_a_key(self):
        one = model_input({'agi': 1}, {'agi': 300})
        other = model_input({'agi': 1}, {'agi': 200})
        none = model_input({'agi': 1})
        self.assertEqual(3, len({one.cache_key(), other.cache_key(), none.cache_key()}))
        self.assertEqual(3, len({hash(one), hash(other), hash(none)}))

    def test_no_cap_keeps_the_key_an_older_input_had(self):
        older = model_input({'agi': 1})
        del older.point_caps
        for empty in ({}, None):
            self.assertEqual(older.cache_key(), model_input({'agi': 1}, empty).cache_key())
            self.assertEqual(hash(older), hash(model_input({'agi': 1}, empty)))

    def test_the_same_caps_give_the_same_key(self):
        self.assertEqual(model_input({'agi': 1}, {'agi': 300, 'vit': 10}).cache_key(),
                         model_input({'agi': 1}, {'vit': 10, 'agi': 300}).cache_key())

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A range hinge pays the turn a spell unlocks once the set reaches its range, so the solver buys that range only when the turn pays more than the stats it costs."""
from types import SimpleNamespace

from django.test import SimpleTestCase

from chardata.dracorune_fixtures import BetaModelTestCase, SmallModel, build_input, piece, stat_value
from chardata.range_hinges import hinges_on, lowest_range, range_bounds, range_thresholds
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.model import MAXIMUM_ABSOLUTE, Model, ModelInput
from fashionistapulp.structure import set_current_game_version

STRENGTH = 100
WITH_RANGE = 60
RANGE = 4
MIDDLE_STRENGTH = 80
MIDDLE_RANGE = 2
SLOPE = 1.0
KEY_WITHOUT_HINGES = 716856835884310526
OPTIONS = {'ap_exo': False, 'mp_exo': False, 'range_exo': False, 'dofus': True, 'trophies': True,
           'dragoturkey': True, 'seemyool': True, 'rhineetle': True, 'prysmaradite': False,
           'shields': True}


class _Reader(object):
    """A turn that is worth base below the range unlock and base + gain from it, SLOPE per point of the played characteristics."""

    def __init__(self, total, unlock, gain, base=1000.0):
        self.total = total
        self.unlock = unlock
        self.gain = gain
        self.base = base

    def full(self, worn=None, deltas=None):
        turn = self.base + (self.gain if self.total >= self.unlock else 0)
        return turn + SLOPE * sum((deltas or {}).values())


def _hinges(gain, unlock=RANGE, current=0, weights=None):
    return hinges_on(lambda total: _Reader(total, unlock, gain), None, {'range': current},
                     weights or {'str': 1}, [unlock])


class TheSolverBuysTheRangeTheTurnPaysForTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.strong = piece('Amulet', {'str': STRENGTH}, 0)
        self.far = piece('Amulet', {'str': WITH_RANGE, 'range': RANGE}, 1)

    def solved(self, hinges=(), minimums=None, pieces=None):
        model = SmallModel(pieces or [self.strong, self.far])
        model_input = build_input({'str': 1}, minimums=minimums)
        if hinges:
            model_input.range_hinges = tuple(hinges)
        result = self.solve(model, model_input)
        return result.item_per_slot['amulet'], round(stat_value(model, 'range')), model

    def test_without_hinges_the_strength_wins(self):
        amulet, reached, model = self.solved()
        self.assertEqual(self.strong.id, amulet)
        self.assertEqual(0, reached)
        self.assertFalse([variable.name for variable in model.problem.pulp_lp.variables()
                          if variable.name.startswith('rangehinge')])

    def test_four_range_is_bought_when_the_unlocked_spell_pays_more_than_the_strength_it_costs(self):
        hinges = _hinges(gain=50)
        self.assertEqual(((RANGE, 50.0),), hinges)
        amulet, reached, _model = self.solved(hinges)
        self.assertEqual(self.far.id, amulet)
        self.assertEqual(RANGE, reached)

    def test_four_range_is_not_bought_when_the_unlocked_spell_pays_less(self):
        hinges = _hinges(gain=30)
        self.assertEqual(((RANGE, 30.0),), hinges)
        amulet, reached, _model = self.solved(hinges)
        self.assertEqual(self.strong.id, amulet)
        self.assertEqual(0, reached)

    def test_a_hinge_out_of_the_sets_reach_is_not_bought(self):
        amulet, _reached, _model = self.solved(((RANGE + 1, 1000.0),))
        self.assertEqual(self.strong.id, amulet)

    def test_a_hinge_never_lowers_a_range_floor(self):
        middle = piece('Amulet', {'str': MIDDLE_STRENGTH, 'range': MIDDLE_RANGE}, 2)
        for hinges, worn, total in (((), middle, MIDDLE_RANGE),
                                    (((RANGE, 30.0),), self.far, RANGE),
                                    (((RANGE, 10.0),), middle, MIDDLE_RANGE),
                                    (((1, 1000.0),), middle, MIDDLE_RANGE)):
            with self.subTest(hinges=hinges):
                amulet, reached, _model = self.solved(hinges, {'Range': MIDDLE_RANGE},
                                                      [self.strong, middle, self.far])
                self.assertEqual(worn.id, amulet)
                self.assertEqual(total, reached)

    def test_a_costing_hinge_is_refused(self):
        with self.assertRaises(ValueError):
            self.solved(((RANGE, -1.0),))


class AHingeAtZeroOrBelowPricesTheCellALowerRangeLosesTests(BetaModelTestCase):

    def setUp(self):
        super().setUp()
        self.shortening = piece('Amulet', {'str': STRENGTH, 'range': -1}, 0)
        self.plain = piece('Amulet', {'str': WITH_RANGE}, 1)

    def solved(self, hinges):
        model = SmallModel([self.shortening, self.plain])
        model_input = build_input({'str': 1})
        model_input.range_hinges = tuple(hinges)
        result = self.solve(model, model_input)
        reached = {variable.name: round(variable.varValue) for variable in model.problem.pulp_lp.variables()
                   if variable.name.startswith('rangehinge')}
        return result.item_per_slot['amulet'], round(stat_value(model, 'range')), reached

    def test_a_hinge_at_zero_keeps_the_range_when_it_pays_more_than_the_strength(self):
        amulet, reached, columns = self.solved(((0, 50.0),))
        self.assertEqual((self.plain.id, 0, {'rangehinge_0': 1}), (amulet, reached, columns))

    def test_a_hinge_at_zero_lets_the_range_go_when_it_pays_less(self):
        amulet, reached, columns = self.solved(((0, 30.0),))
        self.assertEqual((self.shortening.id, -1, {'rangehinge_0': 0}), (amulet, reached, columns))

    def test_a_hinge_the_lowest_range_reaches_is_always_earned(self):
        amulet, reached, columns = self.solved(((-1, 30.0), (0, 30.0)))
        self.assertEqual((self.shortening.id, -1, {'rangehinge_0': 1, 'rangehinge_1': 0}),
                         (amulet, reached, columns))


class TheModelForgetsTheRangeHingesOfItsLastSetupTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')

    def input(self, hinges=None):
        base = {name: 0 for name, _key in STATS_NAMES}
        base.update({'AP': 7, 'MP': 3, 'Summon': 1, 'Prospecting': 100, 'Pods': 1000})
        return ModelInput(200, base, {}, {}, [], {'ch': 100}, dict(OPTIONS), 'Iop', 995, [], {},
                          range_hinges=hinges)

    def shape(self, model):
        lp = model.problem.pulp_lp
        return {'rows': len(lp.constraints), 'columns': len(lp.variables()),
                'hinge_rows': sorted(name for name in lp.constraints if name.startswith('range_hinge_')),
                'hinge_columns': sorted(variable.name for variable in lp.variables()
                                        if variable.name.startswith('rangehinge_')),
                'hinge_vars': sorted(name for name in model.problem.pulp_vars
                                     if name.startswith('rangehinge_'))}

    def test_each_setup_has_the_rows_and_columns_of_its_own_hinges_only(self):
        model = Model()
        model.setup(self.input())
        plain = self.shape(model)
        self.assertEqual([], plain['hinge_rows'] + plain['hinge_columns'] + plain['hinge_vars'])
        model.setup(self.input(((2, 5.5), (4, 3.0))))
        two = self.shape(model)
        self.assertEqual(['range_hinge_0', 'range_hinge_1'], two['hinge_rows'])
        self.assertEqual(['rangehinge_0', 'rangehinge_1'], two['hinge_columns'])
        self.assertEqual(['rangehinge_0', 'rangehinge_1'], two['hinge_vars'])
        self.assertEqual((plain['rows'] + 2, plain['columns'] + 2), (two['rows'], two['columns']))
        model.setup(self.input())
        self.assertEqual(plain, self.shape(model))

    def test_no_range_hinge_keeps_the_keys_of_before(self):
        old = self.input()
        del old.range_hinges
        for plain in (self.input(), self.input(()), self.input(None), old):
            with self.subTest(hinges=getattr(plain, 'range_hinges', 'absent')):
                self.assertEqual(KEY_WITHOUT_HINGES, plain.cache_key())
                self.assertEqual(hash(self.input()), hash(plain))

    def test_range_hinges_change_the_keys(self):
        hinged = self.input(((4, 5.5),))
        self.assertNotEqual(KEY_WITHOUT_HINGES, hinged.cache_key())
        self.assertNotEqual(hash(self.input()), hash(hinged))
        for other in (((4, 6.5),), ((3, 5.5),), ((4, 5.5), (5, 1.0))):
            with self.subTest(other=other):
                self.assertNotEqual(hinged.cache_key(), self.input(other).cache_key())


class TheHingesArePricedLikeTheWeaponTermsTests(SimpleTestCase):

    def test_the_gain_is_priced_per_point_of_the_played_characteristics_at_their_weight(self):
        self.assertEqual(((RANGE, 300.0),), _hinges(gain=30, weights={'str': 10}))
        self.assertEqual(((RANGE, 300.0),), _hinges(gain=30, weights={'str': 10, 'agi': 10}))

    def test_each_step_pays_only_what_it_adds(self):
        def reader(total):
            return _Reader(total, 0, 0, base={0: 1000.0, 1: 1000.0, 2: 1300.0, 3: 1300.0}.get(total, 1500.0))
        self.assertEqual(((2, 300.0), (4, 200.0)),
                         hinges_on(reader, None, {'range': 0}, {'str': 1}, [2, 3, 4]))

    def test_a_set_whose_turn_counts_nothing_at_its_range_still_prices_the_hinge(self):
        class Empty(_Reader):
            def full(self, worn=None, deltas=None):
                return 0.0 if self.total < self.unlock else _Reader.full(self, worn, deltas)
        self.assertEqual(((RANGE, 1050.0),),
                         hinges_on(lambda total: Empty(total, RANGE, 50), None, {'range': 0},
                                   {'str': 1}, [RANGE]))

    def test_a_set_already_past_the_range_keeps_the_hinge(self):
        self.assertEqual(((RANGE, 50.0),), _hinges(gain=50, current=6))

    def test_no_played_characteristic_or_no_slope_gives_no_hinge(self):
        self.assertEqual((), _hinges(gain=50, weights={'vit': 1}))
        flat = hinges_on(lambda total: SimpleNamespace(full=lambda worn=None, deltas=None: 1000.0),
                         None, {'range': 0}, {'str': 1}, [RANGE])
        self.assertEqual((), flat)
        self.assertEqual((), hinges_on(lambda total: _Reader(total, RANGE, 50), None, {'range': 0},
                                       {'str': 1}, []))


class TheThresholdsStayWithinWhatTheGearCanGiveTests(SimpleTestCase):

    def spell(self, reach, modifiable=True, damage=True):
        return SimpleNamespace(reach=reach, modifiable_range=modifiable, is_spell=False if damage else True)

    def bounds(self, minimum=None, maximum=None, temporix=False, distance=2):
        return range_bounds('dofus3', SimpleNamespace(
            minimum_stats={} if minimum is None else {'Range': minimum},
            maximum_stats={} if maximum is None else {'Range': (maximum, MAXIMUM_ABSOLUTE)},
            options={'temporix': temporix}), distance)

    def test_a_threshold_is_the_range_one_more_spell_needs(self):
        spells = [self.spell(6), self.spell(8), self.spell(9), self.spell(6, modifiable=False),
                  self.spell(12), self.spell(3)]
        self.assertEqual([1, 2, 4], range_thresholds(spells, 10, *self.bounds()))

    def test_the_bounds_follow_the_cap_the_floor_and_the_players_maximum(self):
        self.assertEqual((1, 6), self.bounds())
        self.assertEqual((4, 6), self.bounds(minimum=3))
        self.assertEqual((1, 6), self.bounds(minimum=0))
        self.assertEqual((1, 4), self.bounds(maximum=4))
        self.assertEqual((1, None), self.bounds(temporix=True))

    def test_a_threshold_at_or_under_the_floor_is_left_to_the_floor(self):
        spells = [self.spell(6), self.spell(8), self.spell(9)]
        self.assertEqual([4], range_thresholds(spells, 10, *self.bounds(minimum=2)))
        self.assertEqual([], range_thresholds(spells, 10, *self.bounds(maximum=0)))

    def test_past_two_cells_the_thresholds_go_down_to_what_the_gear_can_lose(self):
        lowest = lowest_range('dofus3')
        self.assertLess(lowest, 0)
        self.assertEqual((lowest + 1, 6), self.bounds(distance=3))
        self.assertEqual((4, 6), self.bounds(minimum=3, distance=3))
        self.assertEqual((1, 6), self.bounds(minimum=0, distance=3))
        spells = [self.spell(7), self.spell(9), self.spell(6)]
        self.assertEqual([-2, 0, 1], range_thresholds(spells, 7, *self.bounds(distance=7)))
        self.assertEqual([1], range_thresholds(spells, 7, *self.bounds(minimum=0, distance=7)))

    def test_a_spell_whose_shortest_range_reaches_the_distance_gives_no_threshold(self):
        kept = self.spell(9)
        kept.min_reach = 7
        self.assertEqual([], range_thresholds([kept], 7, *self.bounds(distance=7)))
        kept.min_reach = 6
        self.assertEqual([-2], range_thresholds([kept], 7, *self.bounds(distance=7)))

    def test_the_gear_lowest_range_counts_each_slot_and_set_once(self):
        from fashionistapulp.dofus_constants import TYPE_NAME_TO_SLOT_NUMBER
        from fashionistapulp.structure import get_structure
        structure = get_structure('dofus3')
        range_id = structure.get_stat_by_key('range').id
        pieces = [sum(value for line_id, value in item.stats if line_id == range_id)
                  for item in structure.get_available_items_list()]
        sets = [min([0] + [value for _count, line_id, value in item_set.bonus if line_id == range_id])
                for item_set in structure.get_sets_list()]
        slots = sum(TYPE_NAME_TO_SLOT_NUMBER.values())
        self.assertLessEqual(min(pieces) * slots + sum(sets), lowest_range('dofus3'))
        self.assertGreaterEqual(min(pieces) + min(sets), lowest_range('dofus3'))
        self.assertLessEqual(lowest_range('dofus3'), lowest_range('dofus3', 1))

    def test_a_spell_that_deals_no_damage_gives_no_threshold(self):
        bare = SimpleNamespace(reach=6, modifiable_range=True, is_spell=True)
        self.assertEqual([], range_thresholds([bare], 10, 1, 6))

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The hits, crit and range of two compared sets are priced at the lowest price of the turn either set reads, a lone set at its own."""
import pickle
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from chardata import own_value
from chardata.crit_curve import CritReading, read_curve
from chardata.own_value import own_values
from chardata.range_hinges import hinges_on
from chardata.tests_the_build_score_counts_the_hits_of_the_worn_weapon import (
    CHAOTIC_SCYTHE, GALLOWS_OF_EPHEDRYA, _minimal)
from chardata.tests_the_set_worth_more_on_its_own_readings_is_returned import WEIGHTS, _input
from chardata.weapon_terms import terms_on_stats, turn_per_point
from fashionistapulp.modelresult import model_result_from_minimal
from fashionistapulp.structure import set_current_game_version

READERS = ('weapon_hit_terms', 'crit_hinges', 'range_hinges')


class TwoSetsShareAPriceTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.char = SimpleNamespace(id=1, game_version='dofus3', char_class='Iop', level=200, options=pickle.dumps({}),
                                    aspects=pickle.dumps({'str'}), stats_weight=pickle.dumps(dict(WEIGHTS)))
        self.sets = [_minimal(GALLOWS_OF_EPHEDRYA, 995), _minimal(CHAOTIC_SCYTHE, 100)]
        solution = mock.patch('chardata.solution.get_solution_from_minimal',
                              side_effect=lambda char, minimal, refresh_base_stats=True:
                              model_result_from_minimal(minimal))
        solution.start()
        self.addCleanup(solution.stop)

    def priced_at(self, sets, per_points=None, game_version='dofus3'):
        """The turn per point each reader is given for each set, the sets reading per_points of their own."""
        self.char.game_version = game_version
        given = {name: [] for name in READERS}

        def reader(name, empty):
            return mock.patch('chardata.own_value.%s' % name, side_effect=lambda *args, per_point=None, **rest:
                              given[name].append(per_point) or empty)

        with reader('weapon_hit_terms', {}), reader('crit_hinges', CritReading(None, (), None)), \
                reader('range_hinges', ()), \
                mock.patch('chardata.own_value.turn_per_point', side_effect=per_points):
            own_values(self.char, sets, _input())
        self.assertEqual(1, len({tuple(values) for values in given.values()}), given)
        return given['weapon_hit_terms']

    def test_every_reading_of_both_sets_takes_the_lowest_price(self):
        self.assertEqual([0.5, 0.5], self.priced_at(self.sets, [0.2, 0.5]))
        self.assertEqual([0.5, 0.5], self.priced_at(self.sets, [0.5, 0.2]))

    def test_a_set_whose_turn_the_played_element_does_not_move_takes_the_price_of_the_other(self):
        self.assertEqual([0.5, 0.5], self.priced_at(self.sets, [0, 0.5]))

    def test_a_lone_set_and_another_version_keep_their_own_price(self):
        self.assertEqual([None], self.priced_at(self.sets[:1]))
        self.assertFalse(any(self.priced_at(self.sets, game_version='beta')))

    def test_the_hits_of_two_real_sets_are_their_gains_at_one_price(self):
        self.char.char_class = 'Sacrier'
        one_weapon = [_minimal(GALLOWS_OF_EPHEDRYA, 995), _minimal(GALLOWS_OF_EPHEDRYA, 100)]
        per_points = [own_value._turns(self.char, [model_result_from_minimal(one)], _input())[1] for one in one_weapon]
        self.assertGreater(per_points[0], 2 * per_points[1])
        together = own_values(self.char, one_weapon, _input())
        for minimal, per_point, value in zip(one_weapon, per_points, together):
            alone, = own_values(self.char, [minimal], _input())
            self.assertGreater(alone.hits, 0)
            self.assertAlmostEqual(alone.hits * per_point / per_points[0], value.hits)
            self.assertEqual(alone.weights, value.weights)
        self.assertGreater(together[0].turn, together[1].turn)


class AReadingTakesTheTurnPerPointItIsGivenTests(SimpleTestCase):

    class Reader(object):
        """A turn of 1000 plus 2 per point raised, and 50 more from 3 range."""

        def __init__(self, total=0):
            self.base = 1050.0 if total >= 3 else 1000.0

        def full(self, worn=None, deltas=None):
            return self.base + 2 * sum((deltas or {}).values())

        def lower_gain(self, weapon):
            return 300.0

        gain = lower_gain

    def test_hits(self):
        weapons = {1: SimpleNamespace(weapon=SimpleNamespace(id=1))}
        self.assertEqual(2.0, turn_per_point(self.Reader(), None, ['str']))
        self.assertEqual({1: 300.0 / 2 * 10}, terms_on_stats(self.Reader(), WEIGHTS, None, weapons))
        self.assertEqual({1: 300.0 / 5 * 10}, terms_on_stats(self.Reader(), WEIGHTS, None, weapons, per_point=5))

    def test_range(self):
        self.assertEqual(((3, 250.0),), hinges_on(self.Reader, None, {'range': 0}, WEIGHTS, [3]))
        self.assertEqual(((3, 100.0),), hinges_on(self.Reader, None, {'range': 0}, WEIGHTS, [3], per_point=5))

    def test_crit(self):
        view = SimpleNamespace(breaks=[0, 80], crit=0, cridam=0, per_point=lambda played: 2.0,
                               turn=lambda crit, cridam=None: 1000.0 + 4 * crit + (cridam or 0))
        self.assertEqual(CritReading(20.0, ((80, 20.0),), 5.0), read_curve(view, WEIGHTS))
        self.assertEqual(CritReading(8.0, ((80, 8.0),), 2.0), read_curve(view, WEIGHTS, per_point=5))

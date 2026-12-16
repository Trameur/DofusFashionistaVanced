# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A solve adds weapon hits, crit and range to the weights of any build that plays an element, by its boxes or its weights, whatever its priority."""
import copy
import pickle
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from chardata import presets
from chardata.char_blobs import read_char_blob
from chardata.coaching_view import create_build
from chardata.crit_curve import CritReading
from chardata.fashion_action import (_bind_search, _model_input, _new_search, continuation_input,
                                     solve_with_weapon_hits, solves_per_search)
from chardata.options import set_setup_choices
from chardata.own_value import priced_input, weights_value
from chardata.solver_guard import pulp_solver_required
from chardata.stats_weights import STATS_TO_FILL_DEFAULT, get_stats_weights, set_stats_weights
from chardata.tests_a_search_stopped_on_time_can_go_on import _FlowMixin, _outcome
from chardata.weapon_terms import weapon_hit_terms
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.model import EFFECT_WEIGHT_KEYS, Model, ModelInput
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import set_current_game_version

MULES = {recipe.key: recipe.focus for recipe in presets.RECIPES
         if recipe.key in ('xp_mule', 'prospecting_mule', 'farm', 'pod_carrier')}
MULE_LEVELS = (30, 200)
CHAOTIC_SCYTHE = 26011
MINOTOT_SCEPTRE = 8275
TERMS = {CHAOTIC_SCYTHE: 7.5}
FAR_DEADLINE = 10 ** 9
READERS = ('weapon_hit_terms', 'crit_hinges', 'range_hinges')
PRIORITIES = (None, 'damage', 'defense', 'heals')

MULE_WEIGHTS = {'wis': 500, 'pp': 200, 'pod': 200, 'cha': 20}


def _char(priority=None, aspects=('str',), weights=MULE_WEIGHTS):
    options = {} if priority is None else {'priority': priority}
    return SimpleNamespace(id=1, game_version='dofus3', char_class='Iop', level=200,
                           options=pickle.dumps(options), aspects=pickle.dumps(set(aspects)),
                           stats_weight=pickle.dumps(dict(dict.fromkeys(STATS_TO_FILL_DEFAULT, 0), **weights)))


def _unread():
    """Patches that fail the test when a price is read."""
    return [mock.patch('chardata.fashion_action.%s' % name, side_effect=AssertionError('%s was read' % name))
            for name in READERS]


class _Started(object):

    def start_all(self, patches):
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)


class TheElementDecidesWhateverThePriorityTests(_Started, SimpleTestCase):

    def test_every_priority_counts_damage_on_an_element_and_none_without_one(self):
        for priority in PRIORITIES + ('balanced', 'unknown'):
            with self.subTest(priority=priority):
                self.assertTrue(presets.counts_damage(_char(priority)))
                self.assertFalse(presets.counts_damage(_char(priority, ('wis', 'pp'))))

    def test_a_build_plays_the_elements_of_its_boxes(self):
        self.assertTrue(presets.plays_an_element(_char(aspects=('omni',))))
        self.assertTrue(presets.plays_an_element(_char(aspects=('agi', 'pp'))))
        self.assertEqual(4, len(MULES))
        for key, focus in MULES.items():
            with self.subTest(mule=key):
                self.assertFalse(presets.plays_an_element(_char(aspects=focus)))

    def test_a_build_without_a_box_plays_an_element_when_it_weighs_a_damage_stat(self):
        for key in presets.DAMAGE_STATS:
            with self.subTest(key=key):
                self.assertTrue(presets.plays_an_element(_char(aspects=(), weights=dict(MULE_WEIGHTS, **{key: 1}))))
                self.assertFalse(presets.plays_an_element(_char(aspects=(), weights=dict(MULE_WEIGHTS, **{key: -1}))))
        self.assertFalse(presets.plays_an_element(_char(aspects=(), weights=dict(MULE_WEIGHTS, vit=10, hp=10))))

    def test_a_build_without_an_element_solves_once_without_reading_a_price(self):
        self.start_all(_unread())
        calls = []

        def solve_once(model_input, deadline=None, longest=None):
            calls.append(model_input)
            return 'Optimal', {}, 'first'

        for priority in PRIORITIES:
            with self.subTest(priority=priority):
                char = _char(priority, ('wis', 'pp'))
                del calls[:]
                solved = solve_with_weapon_hits(char, solve_once, 'weights alone', FAR_DEADLINE, 6)
                self.assertEqual(('Optimal', {}, 'first'), solved)
                self.assertEqual(['weights alone'], calls)
                self.assertEqual(1, solves_per_search(char))
                self.assertEqual(2, solves_per_search(_char(priority)))


class ASearchOfEachPriorityTests(_Started, _FlowMixin, TestCase):

    def proven(self, count):
        return [_outcome(self.hat, 1000.0, proven=True)] * count

    def test_hand_set_weights_without_an_element_box_still_count_the_hits(self):
        char = self.build('damage')
        weights = dict(get_stats_weights(char))
        presets.set_char_aspects(char, set(), False)
        set_stats_weights(char, weights)
        char.save()
        self.start_all([mock.patch('chardata.fashion_action.weapon_hit_terms', return_value=TERMS),
                        mock.patch('chardata.fashion_action.crit_hinges', return_value=None),
                        mock.patch('chardata.fashion_action.balanced_weights',
                                   side_effect=lambda char, values: dict(values))])
        model = self.solve(char, *self.proven(2))
        self.assertEqual([{}, TERMS], [getattr(one, 'item_terms', None) or {} for one in model.inputs])

    def test_a_priority_counts_the_hits_in_its_balanced_reference_and_in_its_own_solve(self):
        read_on = []

        def hits(char, result, model_input, range_total=None):
            read_on.append(model_input.objective_values)
            return TERMS

        self.start_all([mock.patch('chardata.fashion_action.weapon_hit_terms', side_effect=hits),
                        mock.patch('chardata.fashion_action.crit_hinges', return_value=None)])
        for priority in PRIORITIES:
            with self.subTest(priority=priority):
                del read_on[:]
                char = self.build(priority)
                weights = get_stats_weights(char)
                solved_on = [weights] if priority is None else [presets.balanced_weights(char, weights), weights]
                model = self.solve(char, *self.proven(2 * len(solved_on)))
                self.assertEqual([one for one in solved_on for _solve in range(2)],
                                 [one.objective_values for one in model.inputs])
                self.assertEqual([{}, TERMS] * len(solved_on),
                                 [getattr(one, 'item_terms', None) or {} for one in model.inputs])
                self.assertEqual(solved_on, read_on)


class ASearchStoppedWithPricesTests(_FlowMixin, TestCase):
    """A set stored before the rule may carry prices its build no longer asks for."""

    STATE = {'objective': 10.0, 'bound': 12.0, 'values': {'x_1': 1}}
    CRITICAL_DAMAGE_ONLY = CritReading(None, (), 350.75)

    def continued(self, char, priced):
        request = RequestFactory().get('/')
        request.user, request.game_version, request.session = self.owner, 'dofus3', {}
        plain = _model_input(request, char, get_stats_weights(char))
        minimal = ModelResultMinimal({'weapon': MINOTOT_SCEPTRE}, {}, {})
        minimal.proven, minimal.data_version = False, '3.7'
        minimal.search = _new_search(self.STATE, priced(plain), 90)
        _bind_search(minimal, plain, presets.guard_plan(char))
        with mock.patch('chardata.fashion_action.current_data_version', return_value='3.7'):
            return continuation_input(request, char, minimal)

    def without_an_element(self, priority, boxes=('wis', 'pp')):
        char = self.build(priority)
        presets.apply_setup_choices(char, set(boxes), priority=priority or 'balanced', set_minimums=False)
        return char

    def test_a_priced_search_goes_on_for_every_priority_and_only_with_an_element(self):
        for priced in (lambda plain: priced_input(plain, TERMS),
                       lambda plain: priced_input(plain, reach_hinges=((2, 80.0),)),
                       lambda plain: priced_input(plain, reading=self.CRITICAL_DAMAGE_ONLY)):
            for priority in PRIORITIES:
                with self.subTest(priority=priority):
                    self.assertIsNotNone(self.continued(self.build(priority), priced))
                    self.assertIsNone(self.continued(self.without_an_element(priority), priced))

    def test_a_search_on_the_weights_goes_on_whatever_the_priority(self):
        for priority in PRIORITIES:
            with self.subTest(priority=priority):
                self.assertIsNotNone(self.continued(self.build(priority), lambda plain: plain))
                self.assertIsNotNone(self.continued(self.without_an_element(priority), lambda plain: plain))

    def test_a_search_on_the_balanced_weights_of_a_safeguard_goes_on(self):
        char = self.without_an_element('defense', ('vit',))
        self.assertFalse(presets.counts_damage(char))

        def on_balanced_weights(plain):
            solved = copy.copy(plain)
            solved.objective_values = presets.balanced_weights(char, plain.objective_values)
            self.assertNotEqual(plain.objective_values, solved.objective_values)
            return solved

        self.assertIsNotNone(self.continued(char, on_balanced_weights))


class MulesNeverCountDamageTests(_Started, _FlowMixin, TestCase):

    def mules(self):
        """(label, build) of each mule preset at each level, without a priority then with Damage."""
        request = RequestFactory().get('/')
        request.user = self.owner
        for key, focus in MULES.items():
            for level in MULE_LEVELS:
                for priority in ('balanced', 'damage'):
                    char = create_build(request, 'Iop', level, set(focus), 'dofus3')
                    presets.apply_setup_choices(char, set(focus), priority=priority, set_minimums=False)
                    yield '%s %d %s' % (key, level, priority), char

    @override_settings(PRICE_SPELL_MODIFIERS=True)
    def test_a_search_of_a_mule_solves_its_weights_alone_once(self):
        self.start_all(_unread() + [
            mock.patch('chardata.fashion_action._priced_input', side_effect=AssertionError('modifiers were priced'))])
        request = RequestFactory().get('/')
        request.user, request.game_version, request.session = self.owner, 'dofus3', {}
        for label, char in self.mules():
            with self.subTest(mule=label):
                plain = _model_input(request, char, get_stats_weights(char))
                model = self.solve(char, _outcome(self.hat, 1000.0, proven=True))
                self.assertEqual([plain.cache_key()], [given.cache_key() for given in model.inputs])

    def test_the_effects_of_the_pieces_are_worth_nothing_to_a_mule(self):
        for label, char in self.mules():
            with self.subTest(mule=label):
                weights = get_stats_weights(char)
                self.assertEqual([], [key for key in EFFECT_WEIGHT_KEYS if weights.get(key)])

    def test_the_chance_of_a_prospecting_mule_alone_would_price_its_weapon(self):
        char = dict(self.mules())['prospecting_mule 200 damage']
        weights = get_stats_weights(char)
        self.assertGreater(weights['cha'], 0)
        plain = ModelInput(200, {name: 0 for name, _key in STATS_NAMES}, {}, {}, set(), weights, {}, 'Iop', 995)
        worn = ModelResultMinimal({'weapon': MINOTOT_SCEPTRE},
                                  {'options': {}, 'base_stats_by_attr': plain.base_stats_by_attr,
                                   'char_level': 200, 'origin': 'generated'},
                                  {'str': 0, 'int': 0, 'cha': 995, 'agi': 0, 'vit': 0, 'wis': 0})
        self.assertTrue(weapon_hit_terms(char, worn, plain))


class ASolvedBuildTests(_Started, TestCase):
    """Requests solved for real at a level where a solve is short."""

    LEVEL = 30

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('counter', 'counter@test.local', 'pw-42-solid')
        self.client.force_login(self.owner)
        self.request = RequestFactory().get('/')
        self.request.user, self.request.game_version, self.request.session = self.owner, 'dofus3', {}

    def make(self, priority):
        char = create_build(self.request, 'Iop', self.LEVEL, {'str'}, 'dofus3')
        presets.apply_setup_choices(char, {'str'}, priority=priority, set_minimums=False)
        return char

    def searched(self, char):
        inputs, setup = [], Model.setup
        self.start_all([mock.patch('chardata.fashion_action.MEMORY.get', return_value=None),
                        mock.patch.object(Model, 'setup', autospec=True,
                                          side_effect=lambda model, given: inputs.append(given)
                                          or setup(model, given))])
        self.assertEqual(302, self.client.get('/fashion/%d/' % char.pk).status_code)
        char.refresh_from_db()
        return read_char_blob(char.minimal_solution, None, 'minimal_solution', char), inputs

    @pulp_solver_required
    def test_a_ticked_box_ends_on_the_proven_best_of_the_weights(self):
        char = self.make('balanced')
        set_setup_choices(char, {presets.WEIGHTS_ONLY_OPTION: True})
        plain = _model_input(self.request, char, get_stats_weights(char))
        model = Model()
        model.setup(plain)
        model.run(2)
        self.assertTrue(model.solution_is_proven())
        found, inputs = self.searched(char)
        self.assertEqual([plain.cache_key()], [given.cache_key() for given in inputs])
        self.assertTrue(found.proven)
        self.assertAlmostEqual(model.problem.objective_value, weights_value(char, found, plain), places=3)

    @pulp_solver_required
    def test_no_priority_ends_on_a_solve_that_counts_the_hits(self):
        _found, inputs = self.searched(self.make('balanced'))
        self.assertEqual([False, True], [bool(given.item_terms) for given in inputs])

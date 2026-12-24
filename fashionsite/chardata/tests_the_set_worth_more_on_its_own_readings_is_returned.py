# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Of the two sets of a two-solve search, the one worth more with its hits, crit and range read on itself is returned."""
import copy
import pickle
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase

from chardata import fashion_action, own_value
from chardata.char_blobs import read_char_blob
from chardata.coaching_view import create_build
from chardata.crit_curve import CritReading
from chardata.fashion_action import (_beyond_weights_after_search, _model_input, _new_search,
                                     continuation_input, solve_with_weapon_hits)
from chardata.own_value import OwnValue, counted_beyond_the_weights, objective_of, priced_input
from chardata.presets import apply_setup_choices
from chardata.solution_memory import DatabaseSolutionMemory
from chardata.solver_guard import pulp_solver_required
from chardata.stats_weights import get_stats_weights, set_stats_weights
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.model import MAXIMUM_TRUNCATE, Model, ModelInput
from fashionistapulp.modelresult import ModelResultMinimal, model_result_from_minimal
from fashionistapulp.structure import get_structure, set_current_game_version

MINOTOT_SCEPTRE = 8275
CHAOTIC_SCYTHE = 26011
WEIGHTS = {'str': 10, 'ch': 20, 'cridam': 5, 'range': 50, 'vit': 1}
CRIT = ('The solver counted critical hits by what they add to the best turn, while the build score counts them '
        'with your weights.')
RANGE = 'The solver also counted what more range adds to the best turn, which the build score leaves out.'
SENTENCES = {'crit': CRIT, 'range': RANGE}


def _input(**fields):
    return ModelInput(200, {name: 0 for name, _key in STATS_NAMES}, {}, {}, set(), dict(WEIGHTS),
                      {'ap_exo': False, 'mp_exo': False, 'range_exo': False}, 'Iop', 995, **fields)


def _minimal(weapon_id, strength):
    """A set of one weapon and its points in strength, with nothing a newer solve records."""
    given = {'options': {'ap_exo': False, 'mp_exo': False, 'range_exo': False},
             'base_stats_by_attr': {name: 0 for name, _key in STATS_NAMES},
             'char_level': 200, 'origin': 'generated'}
    return ModelResultMinimal({'weapon': weapon_id}, given,
                              {'str': strength, 'int': 0, 'cha': 0, 'agi': 0, 'vit': 0, 'wis': 0})


class _TwoSets(SimpleTestCase):
    """A first set ahead on the weights and a second one ahead once its extras are counted, or not."""

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.char = SimpleNamespace(id=1, game_version='dofus3', char_class='Iop', level=200,
                                    options=pickle.dumps({'priority': 'damage'}),
                                    aspects=pickle.dumps({'str'}))
        self.first, self.second = _minimal(MINOTOT_SCEPTRE, 995), _minimal(CHAOTIC_SCYTHE, 0)
        self.lead = self.weighed(self.first) - self.weighed(self.second)
        self.assertGreater(self.lead, 100)

    def weighed(self, minimal, **prices):
        return objective_of(model_result_from_minimal(copy.deepcopy(minimal)),
                            priced_input(_input(), **prices))

    def solved(self, hits=None, crit=None, reach=None, first=None, second=None, turns=(0, 0)):
        """What the search returns when each reading gives the value its weapon is mapped to, on sets of these best turns."""
        sets = [first or self.first, second or self.second]
        calls = []

        def solve_once(solve_input, deadline=None, longest=None):
            calls.append(solve_input)
            return 'Optimal', {}, sets[len(calls) - 1]

        def worn(result):
            return result.item_per_slot['weapon']

        def own_hits(char, result, model_input, worn_only=False, per_point=None):
            self.assertTrue(worn_only)
            return {worn(result): (hits or {}).get(worn(result), 0)}

        with mock.patch('chardata.fashion_action.weapon_hit_terms', return_value={CHAOTIC_SCYTHE: 9999.0}), \
                mock.patch('chardata.fashion_action.crit_hinges', return_value=None), \
                mock.patch('chardata.fashion_action.range_hinges', return_value=()), \
                mock.patch('chardata.own_value.weapon_hit_terms', side_effect=own_hits), \
                mock.patch('chardata.own_value.crit_hinges',
                           side_effect=lambda char, result, given, per_point=None: (crit or {}).get(worn(result))), \
                mock.patch('chardata.own_value.range_hinges',
                           side_effect=lambda char, result, given, per_point=None:
                           (reach or {}).get(worn(result), ())), \
                mock.patch('chardata.own_value._turns', return_value=(turns, 0)), \
                mock.patch('chardata.solution.get_solution_from_minimal',
                           side_effect=lambda char, minimal, refresh_base_stats=True:
                           model_result_from_minimal(minimal)):
            solved = solve_with_weapon_hits(self.char, solve_once, _input())
        self.assertEqual(2, len(calls))
        return solved[2]


class TheSetWorthMoreOnItsOwnReadingsTests(_TwoSets):

    def test_a_second_set_whose_own_hits_do_not_pay_for_its_lost_weights_is_dropped(self):
        self.assertIs(self.first, self.solved(hits={CHAOTIC_SCYTHE: self.lead - 1}))
        self.assertIsNone(getattr(self.first, 'beyond_weights', None))

    def test_a_second_set_whose_own_hits_pay_for_its_lost_weights_is_kept(self):
        kept = self.solved(hits={CHAOTIC_SCYTHE: self.lead + 1})
        self.assertIs(self.second, kept)
        self.assertEqual({'counted': 'hits', 'weights': self.weighed(self.first)}, kept.beyond_weights)

    def test_the_hits_of_the_first_set_count_too(self):
        hits = {CHAOTIC_SCYTHE: self.lead + 1, MINOTOT_SCEPTRE: 2}
        self.assertIs(self.first, self.solved(hits=hits))

    def test_hits_never_pay_for_a_set_lower_on_the_weights_and_on_its_whole_turn(self):
        hits = {CHAOTIC_SCYTHE: self.lead + 1}
        self.assertIs(self.first, self.solved(hits=hits, turns=(310, 309)))
        self.assertIs(self.second, self.solved(hits=hits, turns=(310, 310)))
        self.assertIs(self.second, self.solved(hits=hits, turns=(310, 311)))

    def test_a_higher_turn_alone_does_not_pay_for_lost_weights(self):
        self.assertIs(self.first, self.solved(hits={CHAOTIC_SCYTHE: self.lead - 1}, turns=(310, 999)))

    def test_a_set_ahead_on_the_weights_and_on_its_whole_turn_is_kept_whatever_the_hits(self):
        hits = {CHAOTIC_SCYTHE: 2 * self.lead}
        self.assertIs(self.first, self.solved(first=self.second, second=self.first, hits=hits, turns=(300, 310)))

    def test_a_tie_keeps_the_second_set(self):
        self.assertIs(self.second, self.solved(hits={CHAOTIC_SCYTHE: self.lead}))

    def test_a_second_set_ahead_on_the_weights_too_says_nothing_more(self):
        kept = self.solved(first=self.second, second=self.first, hits={MINOTOT_SCEPTRE: 5})
        self.assertIs(self.first, kept)
        self.assertIsNone(kept.beyond_weights)

    def test_range_the_second_set_reaches_can_keep_it(self):
        own = model_result_from_minimal(copy.deepcopy(self.second)).get_stats_total()['range']
        kept = self.solved(reach={CHAOTIC_SCYTHE: ((own, self.lead + 1), (own + 1, 10 ** 6))})
        self.assertIs(self.second, kept)
        self.assertEqual('range', kept.beyond_weights['counted'])
        self.assertIs(self.first, self.solved(reach={CHAOTIC_SCYTHE: ((own + 1, 10 ** 6),)}))

    def test_a_crit_price_counts_only_when_both_sets_have_one(self):
        dear = CritReading(10 ** 6, (), None)
        self.second.item_per_slot['weapon'] = self.critical_weapon()
        self.lead = self.weighed(self.first) - self.weighed(self.second)
        worn = self.second.item_per_slot['weapon']
        self.assertIs(self.first, self.solved(crit={worn: dear}))
        kept = self.solved(crit={worn: dear, MINOTOT_SCEPTRE: CritReading(20, (), None)})
        self.assertIs(self.second, kept)
        self.assertEqual('crit', kept.beyond_weights['counted'])

    def critical_weapon(self):
        structure = get_structure('dofus3')
        crit = structure.get_stat_by_key('ch').id
        return next(item.id for item in structure.get_available_items_list()
                    if structure.get_type_name_by_id(item.type) == 'Weapon'
                    and dict(item.stats).get(crit, 0) > 0)

    def test_a_set_that_cannot_be_valued_leaves_the_second_one(self):
        with mock.patch('chardata.fashion_action.own_values', side_effect=ValueError('unreadable')), \
                self.assertLogs('chardata.fashion_action', 'ERROR'):
            self.assertIs(self.second, self.solved())

    def test_the_same_set_twice_is_not_valued(self):
        with mock.patch('chardata.fashion_action.own_values') as valued:
            again = copy.deepcopy(self.first)
            self.assertIs(again, self.solved(second=again))
        valued.assert_not_called()


@pulp_solver_required
class TheObjectiveReadOffASetIsTheSolversTests(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')

    def test_it_equals_the_objective_of_the_solve_with_every_price_and_rune(self):
        base = {name: 0 for name, _key in STATS_NAMES}
        base.update({'AP': 6, 'MP': 3, 'Wisdom': 100, 'Strength': 100})
        weights = {'ap': 900, 'ap_before_floor': 900, 'mp': 700, 'range': 60, 'str': 12, 'pow': 12, 'vit': 3, 'hp': 3,
                   'ch': 40, 'cridam': 8, 'dam': 30, 'earthdam': 30, 'permedam': 80, 'wis': 5, 'meleeness': 50}
        options = {'ap_exo': True, 'mp_exo': True, 'range_exo': False, 'dofus': True, 'dragoturkey': True,
                   'seemyool': True, 'rhineetle': True, 'prysmaradite': False, 'shields': True, 'trophies': True,
                   'transcendence': 2, 'dracorunes': 1}
        structure = get_structure('dofus3')
        weapons = [item.id for item in structure.get_available_items_list()
                   if structure.get_type_name_by_id(item.type) == 'Weapon' and item.level <= 50]
        plain = ModelInput(50, base, {}, {}, set(), weights, options, 'Iop', 245,
                           maximum_stats={'Vitality': (200, MAXIMUM_TRUNCATE)})
        priced = priced_input(plain, {item_id: 400.5 for item_id in weapons},
                              CritReading(55.25, ((10, 30.5), (25, 24.75)), 9.5), ((0, 120.5), (2, 80.25)))
        model = Model()
        for given in (plain, priced):
            model.setup(given)
            model.run(2)
            solution = model_result_from_minimal(model.get_result_minimal())
            self.assertAlmostEqual(model.problem.objective_value, objective_of(solution, given), places=3)


class ARememberedSearchIsValuedWithoutASolveTests(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('weigher', 'weigher@test.local', 'pw-42-solid')
        self.client.force_login(self.owner)
        self.request = RequestFactory().get('/')
        self.request.user = self.owner
        self.request.game_version = 'dofus3'
        self.request.session = {}
        self.char = create_build(self.request, 'Iop', 199, {'str'}, 'dofus3')
        apply_setup_choices(self.char, {'str'}, priority='damage', set_minimums=False)
        balanced = mock.patch('chardata.fashion_action.balanced_weights',
                              side_effect=lambda char, values: dict(values))
        balanced.start()
        self.addCleanup(balanced.stop)
        set_stats_weights(self.char, dict(get_stats_weights(self.char), **WEIGHTS))
        self.char.save()
        self.plain = _model_input(self.request, self.char, get_stats_weights(self.char))
        self.terms = {CHAOTIC_SCYTHE: 9999.0}

    def remember(self, model_input, result):
        memory = DatabaseSolutionMemory()
        self.assertIsNone(memory.get(model_input))
        memory.put(model_input, ('Optimal', result.stats, result))

    def search(self, own_hits):
        def hits(char, result, model_input, range_total=None, worn_only=False, per_point=None):
            if not worn_only:
                return self.terms
            return {CHAOTIC_SCYTHE: own_hits} if result.item_per_slot['weapon'] == CHAOTIC_SCYTHE else {}

        with mock.patch('chardata.fashion_action.weapon_hit_terms', side_effect=hits), \
                mock.patch('chardata.own_value.weapon_hit_terms', side_effect=hits), \
                mock.patch('chardata.own_value._turns', return_value=((0, 0), 0)), \
                mock.patch('chardata.fashion_action.borrow_model', side_effect=AssertionError('a solve ran')), \
                mock.patch('chardata.fashion_action.Model', side_effect=AssertionError('a solve ran')):
            response = self.client.get('/fashion/%d/' % self.char.pk)
        self.assertEqual(302, response.status_code)
        self.assertIn('/solution/', response.url)
        self.char.refresh_from_db()
        return read_char_blob(self.char.minimal_solution, None, 'minimal_solution')

    def remembered_pair(self, proven=True):
        first, second = _minimal(MINOTOT_SCEPTRE, 990), _minimal(CHAOTIC_SCYTHE, 0)
        for result in (first, second):
            result.proven = proven
            self.assertFalse(hasattr(result, 'beyond_weights'))
        if not proven:
            first.search = _new_search({'objective': 10.0, 'bound': 12.0, 'values': {'x_1': 1}}, self.plain, 90)
        self.remember(self.plain, first)
        self.remember(priced_input(self.plain, self.terms), second)

    def test_a_solution_remembered_before_the_change_is_chosen_by_its_own_value(self):
        self.remembered_pair()
        self.assertEqual(MINOTOT_SCEPTRE, self.search(own_hits=1.0).item_per_slot['weapon'])

    def test_a_remembered_second_set_worth_more_is_kept_with_what_it_counted(self):
        self.remembered_pair()
        kept = self.search(own_hits=10 ** 6)
        self.assertEqual(CHAOTIC_SCYTHE, kept.item_per_slot['weapon'])
        self.assertEqual('hits', kept.beyond_weights['counted'])

    def test_the_search_of_a_returned_first_set_goes_on_without_the_prices(self):
        self.remembered_pair(proven=False)
        stored = self.search(own_hits=1.0)
        stored.data_version = fashion_action.current_data_version('dofus3')
        solve_input = continuation_input(self.request, self.char, stored)
        self.assertEqual({}, solve_input.item_terms)
        self.assertEqual(self.plain.cache_key(), solve_input.cache_key())


class AContinuedSearchKeepsTheFactWhileItHoldsTests(SimpleTestCase):

    def after(self, score):
        stored = SimpleNamespace(beyond_weights={'counted': 'hits', 'weights': 1000.0})
        priced = priced_input(_input(), {CHAOTIC_SCYTHE: 7.5}, CritReading(99, ((80, 99),), 9), ((1, 5),))
        with mock.patch('chardata.fashion_action.get_stats_weights', return_value=dict(WEIGHTS)), \
                mock.patch('chardata.fashion_action.weights_value', return_value=score) as valued:
            fact = _beyond_weights_after_search(None, stored, priced, 'found')
        self.assertEqual(_input().cache_key(), valued.call_args[0][2].cache_key())
        return fact

    def test_a_found_set_still_lower_on_the_weights_keeps_it(self):
        self.assertEqual({'counted': 'hits', 'weights': 1000.0}, self.after(999.0))

    def test_a_found_set_as_high_on_the_weights_drops_it(self):
        self.assertIsNone(self.after(1000.0))

    def test_a_stored_set_without_the_fact_gives_none(self):
        self.assertIsNone(_beyond_weights_after_search(None, SimpleNamespace(), None, 'found'))


class ThePageNamesWhatTheScoreLeavesOutTests(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('reader', 'reader@test.local', 'pw-42-solid')
        self.client.force_login(self.owner)
        request = RequestFactory().get('/')
        request.user = self.owner
        self.char = create_build(request, 'Iop', 200, {'str'}, 'dofus3')

    def page(self, beyond, language=''):
        minimal = _minimal(MINOTOT_SCEPTRE, 995)
        minimal.proven = True
        if beyond != 'absent':
            minimal.beyond_weights = beyond
        self.char.minimal_solution = pickle.dumps(minimal)
        self.char.save()
        response = self.client.get('%s/solution/%d/' % (language, self.char.pk), HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, response.status_code)
        return response.content.decode('utf-8').replace('&#x27;', "'").replace('&#39;', "'")

    def test_only_the_sentence_of_what_made_the_difference_shows(self):
        gains = {'hits': (30, 0, 0), 'crit': (5, 20, 0), 'range': (0, 2, 20)}
        for counted, (hits, crit, reach) in gains.items():
            with self.subTest(counted=counted):
                fact = counted_beyond_the_weights(OwnValue(90, hits, crit, reach), OwnValue(100, 0, 0, 0))
                page = self.page(fact)
                self.assertEqual([SENTENCES[counted]] if counted in SENTENCES else [],
                                 [sentence for sentence in SENTENCES.values() if sentence in page])
                self.assertEqual(counted in SENTENCES, 'solver-counted' in page)

    def test_a_set_ahead_on_the_weights_or_from_before_shows_none(self):
        self.assertIsNone(counted_beyond_the_weights(OwnValue(100, 5, 0, 0), OwnValue(100, 0, 0, 0)))
        for beyond in (None, 'absent'):
            with self.subTest(beyond=beyond):
                page = self.page(beyond)
                self.assertIn('Why this result?', page)
                self.assertNotIn('solver-counted', page)

    def test_the_sentence_speaks_the_page_language(self):
        expected = {'fr': 'alors que le score du build les compte avec tes poids',
                    'es': 'mientras que la puntuación del build los cuenta con tus pesos',
                    'pt': 'enquanto a pontuação do conjunto os conta com os seus pesos',
                    'de': 'während die Build-Wertung sie mit deinen Gewichten zählt'}
        for language, words in expected.items():
            with self.subTest(language=language):
                self.assertIn(words, self.page({'counted': 'crit', 'weights': 1}, '/' + language))

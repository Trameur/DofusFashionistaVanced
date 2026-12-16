# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build whose "Do not count the best turn's damage" box is ticked is searched and scored on its weights alone, the weights themselves unchanged."""
import pickle
import re
from unittest import mock

from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from chardata import presets
from chardata.char_blobs import read_char_blob
from chardata.fashion_action import (PLAIN_TURN, _bind_search, _keep_in_memory, _model_input,
                                     _new_search, continuation_input, search_turn,
                                     settings_changed_since_the_set, solves_per_search)
from chardata.long_search import _input_key
from chardata.models import Char
from chardata.options import set_setup_choices
from chardata.solution import get_solution_from_minimal
from chardata.solution_scores import project_build_score
from chardata.stats_weights import get_stats_weights
from chardata.tests_a_priority_or_mode_weighs_like_the_boxes_it_stands_for import (_options, _path,
                                                                                   _SetupMixin)
from chardata.tests_a_search_stopped_on_time_can_go_on import _FlowMixin, _outcome
from chardata.tests_the_build_score_counts_the_hits_of_the_worn_weapon import (
    CHAOTIC_SCYTHE, GALLOWS_OF_EPHEDRYA, _AnIop, _minimal)
from chardata.tests_the_setup_script_fills_the_controls_of_a_chip_and_of_a_shared_link_in_order import (
    script)
from fashionistapulp.structure import set_current_game_version

KEY = presets.WEIGHTS_ONLY_OPTION
LABEL = "Do not count the best turn's damage"
TICKED = {'weights_only_choice': '1', KEY: 'on'}
UNTICKED = {'weights_only_choice': '1'}
DAMAGE = {'priority': 'damage'}
TERMS = {CHAOTIC_SCYTHE: 7.5}
BLOBS = ('stats_weight', 'minimum_stats', 'aspects')


class _Started(object):

    def start(self, *patches):
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)


class ATickedBuildIsSearchedOnItsWeightsAloneTests(_Started, _FlowMixin, TestCase):

    def ticked(self, priority='damage'):
        char = self.build(priority)
        set_setup_choices(char, {KEY: True})
        return char

    def request(self):
        request = RequestFactory().get('/')
        request.user, request.game_version, request.session = self.owner, 'dofus3', {}
        return request

    def proven(self, count):
        return [_outcome(self.hat, 1000.0, proven=True)] * count

    def stored(self, char, state_of=None):
        """The stored result of a stopped search on the weights of char, bound to its settings."""
        plain = _model_input(self.request(), char, get_stats_weights(char))
        minimal = _minimal(CHAOTIC_SCYTHE)
        minimal.proven, minimal.data_version = False, '3.7'
        minimal.search = state_of or _new_search({'objective': 10.0, 'bound': 12.0, 'values': {'x_1': 1}}, plain, 90)
        _bind_search(minimal, plain, presets.guard_plan(char), search_turn(char))
        return minimal

    def test_no_solve_of_a_ticked_build_carries_more_than_the_weights(self):
        self.start(*[mock.patch('chardata.fashion_action.%s' % name, side_effect=AssertionError('%s was read' % name))
                     for name in ('weapon_hit_terms', 'crit_hinges', 'range_hinges', '_priced_input')])
        with override_settings(PRICE_SPELL_MODIFIERS=True):
            for priority, solves in ((None, 1), ('damage', 2), ('defense', 2), ('heals', 2)):
                with self.subTest(priority=priority):
                    char = self.ticked(priority)
                    model = self.solve(char, *self.proven(solves))
                    weights = get_stats_weights(char)
                    wanted = [weights] if priority is None else [presets.balanced_weights(char, weights), weights]
                    self.assertEqual(wanted, [one.objective_values for one in model.inputs])
                    self.assertEqual(1, solves_per_search(char))

    def test_the_safeguard_of_a_ticked_build_still_sets_its_floors(self):
        char = self.ticked()
        self.assertEqual(('effective_hp', 10), presets.guard_plan(char))
        first, second = self.solve(char, *self.proven(2)).inputs
        self.assertNotEqual(first.minimum_stats, second.minimum_stats)

    def test_unticking_counts_the_hits_again(self):
        self.start(mock.patch('chardata.fashion_action.weapon_hit_terms', return_value=TERMS),
                   mock.patch('chardata.fashion_action.crit_hinges', return_value=None))
        for priority, solves in ((None, 2), ('damage', 4), ('defense', 4), ('heals', 4)):
            with self.subTest(priority=priority):
                char = self.ticked(priority)
                set_setup_choices(char, {KEY: None})
                model = self.solve(char, *self.proven(solves))
                self.assertEqual([{}, TERMS] * (solves // 2),
                                 [getattr(one, 'item_terms', None) or {} for one in model.inputs])
                self.assertEqual(2, solves_per_search(char))

    def test_a_search_goes_on_only_while_the_box_stays_as_it_was(self):
        self.start(mock.patch('chardata.fashion_action.current_data_version', return_value='3.7'))
        for priority, before, after in [(priority, *ticks) for priority in (None, 'damage', 'defense', 'heals')
                                        for ticks in ((None, True), (True, None))]:
            with self.subTest(priority=priority, before=before):
                char = self.build(priority)
                set_setup_choices(char, {KEY: before})
                minimal = self.stored(char)
                char.minimal_solution = pickle.dumps(minimal)
                self.assertIsNotNone(continuation_input(self.request(), char, minimal))
                self.assertFalse(settings_changed_since_the_set(self.request(), char))
                set_setup_choices(char, {KEY: after})
                self.assertIsNone(continuation_input(self.request(), char, minimal))
                self.assertTrue(settings_changed_since_the_set(self.request(), char))

    def test_a_queued_search_sees_the_box_change_while_it_runs(self):
        char = self.build('damage')
        unticked = _input_key(char)
        set_setup_choices(char, {KEY: True})
        self.assertNotEqual(unticked, _input_key(char))
        set_setup_choices(char, {KEY: None})
        self.assertEqual(unticked, _input_key(char))

    def test_the_box_changes_nothing_for_a_search_that_adds_nothing_anyway(self):
        for priority in (None, 'damage', 'defense', 'heals'):
            with self.subTest(priority=priority), override_settings(PRICE_SPELL_MODIFIERS=True):
                char = self.build(priority)
                presets.apply_setup_choices(char, {'wis', 'pp'}, priority=priority or 'balanced', set_minimums=False)
                char.minimal_solution = pickle.dumps(self.stored(char))
                set_setup_choices(char, {KEY: True})
                self.assertFalse(settings_changed_since_the_set(self.request(), char))

    def test_a_set_the_solution_memory_shares_does_not_carry_the_box_to_another_build(self):
        ticked, other = self.ticked(), self.build('damage')
        self.assertNotEqual(PLAIN_TURN, search_turn(ticked))
        minimal = self.stored(ticked)
        with mock.patch('chardata.fashion_action.MEMORY', self.memory):
            _keep_in_memory(_model_input(self.request(), ticked, get_stats_weights(ticked)), {}, minimal, True)
        shared = self.memory.offered[0][1][2]
        other.minimal_solution = pickle.dumps(self.stored(other, shared.search))
        self.assertFalse(settings_changed_since_the_set(self.request(), other))


class TheWeightsNeverDependOnTheBoxTests(_SetupMixin, TestCase):

    def blobs(self, char):
        return [bytes(getattr(char, name)) for name in BLOBS]

    def test_creating_with_the_box_ticked_stores_it_and_the_same_weights(self):
        for priority in presets.PRIORITIES:
            with self.subTest(priority=priority.key):
                chosen = {'priority': priority.key, 'guard_pct': '5'}
                without = self.create('dofus3', 'Iop', 200, {'str', 'crit'}, dict(chosen, **UNTICKED))
                ticked = self.create('dofus3', 'Iop', 200, {'str', 'crit'}, dict(chosen, **TICKED))
                self.assertEqual(self.blobs(without), self.blobs(ticked))
                self.assertIs(True, _options(ticked).pop(KEY))
                self.assertNotIn(KEY, _options(without))
                self.assertEqual(_options(without), {k: v for k, v in _options(ticked).items() if k != KEY})

    def test_ticking_then_unticking_an_existing_build_rewrites_only_the_box(self):
        for reapply in (False, True):
            for extra in ({}, {'keep_choices': '1'}):
                with self.subTest(reapply=reapply, extra=extra):
                    char = self.create('dofus3', 'Iop', 200, {'str'}, DAMAGE)
                    before, options = self.blobs(char), _options(char)
                    char, state = self.save(char, {'str'}, dict(DAMAGE, **TICKED, **extra), reapply=reapply)
                    self.assertIs(True, state[KEY])
                    self.assertEqual((before, dict(options, **{KEY: True})), (self.blobs(char), _options(char)))
                    char, state = self.save(char, {'str'}, dict(DAMAGE, **UNTICKED, **extra), reapply=reapply)
                    self.assertIs(False, state[KEY])
                    self.assertEqual((before, options), (self.blobs(char), _options(char)))

    def test_a_form_without_the_box_keeps_the_choice(self):
        char = self.create('dofus3', 'Iop', 200, {'str'}, dict(DAMAGE, **TICKED))
        char, state = self.save(char, {'str'}, {'priority': 'defense'}, reapply=False)
        self.assertIs(True, state[KEY])

    def test_a_duplicate_and_a_copy_to_another_version_keep_the_choice(self):
        char = self.create('dofus3', 'Iop', 200, {'str'}, dict(DAMAGE, **TICKED))
        self.client.post('/duplicatemyproject/%d/' % char.pk)
        self.client.post('/copytoversion/%d/' % char.pk, {'version': 'beta'})
        copies = Char.objects.exclude(pk=char.pk)
        self.assertEqual({'dofus3', 'beta'}, {copy.game_version for copy in copies})
        for copy in copies:
            with self.subTest(version=copy.game_version):
                self.assertTrue(presets.weights_only(copy))


class ThePagesShowTheBoxWhereItDoesSomethingTests(_SetupMixin, TestCase):

    def page(self, version, path='/setup/', language='en'):
        set_current_game_version(version)
        prefix = '' if language == 'en' else '/' + language
        page = self.client.get(prefix + _path(version, path), HTTP_ACCEPT_LANGUAGE='en').content.decode('utf-8')
        return page.replace('&#x27;', "'").replace('&#39;', "'")

    def test_only_a_version_whose_search_adds_something_draws_it(self):
        for version in ('dofus3', 'beta', 'dofus2', 'touch', 'retro'):
            with self.subTest(version=version):
                char = self.create(version, 'Iop', 200, {'str'})
                for path in ('/setup/', '/project/%d/' % char.pk):
                    page = self.page(version, path)
                    self.assertIn('name="priority"', page.replace('name=priority', 'name="priority"'))
                    self.assertEqual(version == 'dofus3', LABEL in page)
                    self.assertEqual(version == 'dofus3', 'weights_only_choice' in page)

    @override_settings(PRICE_SPELL_MODIFIERS=True)
    def test_a_version_that_prices_spell_modifiers_draws_it_too(self):
        self.assertTrue(presets.weights_only_offered('beta'))

    def test_it_follows_the_priority_row_and_starts_unticked(self):
        page = self.page('dofus3')
        places = [page.index(name) for name in ('priority-name', 'weights-only-name', 'guard-percent')]
        self.assertEqual(sorted(places), places)
        self.assertNotIn('checked', re.search(r'<input[^>]*weights-only[^>]*>', page).group(0))

    def test_the_french_page_says_it_in_french(self):
        page = self.page('dofus3', language='fr')
        self.assertIn('Ne pas compter les dégâts du meilleur tour', page)
        self.assertIn('La recherche suit seulement tes poids.', page)
        self.assertNotIn(LABEL, page)


class TheScoreOfABuildThatLeavesTheTurnOutTests(_AnIop):

    def setUp(self):
        super().setUp()
        self.worn = get_solution_from_minimal(self.char, _minimal(GALLOWS_OF_EPHEDRYA), refresh_base_stats=False)

    def hits(self):
        return project_build_score(self.char, self.worn).weapon_hits

    def test_ticking_takes_the_hits_off_the_score_and_unticking_brings_them_back(self):
        counted = self.hits()
        self.assertGreater(counted, 0)
        set_setup_choices(self.char, {KEY: True})
        score = project_build_score(self.char, self.worn)
        self.assertEqual((0, self.weights_alone(self.worn)), (score.weapon_hits, score.total))
        set_setup_choices(self.char, {KEY: None})
        self.assertEqual(counted, self.hits())

    def test_a_mule_with_the_damage_priority_has_no_hits_in_its_score(self):
        self.assertGreater(self.hits(), 0)
        for focus in ({'pp'}, {'wis', 'pp'}, {'pods'}):
            with self.subTest(focus=focus):
                self.char.aspects = pickle.dumps(focus)
                self.char.stats_weight = pickle.dumps({'cha': 20, 'pp': 200})
                self.char.save()
                self.assertEqual('damage', presets.stored_choices(self.char)[0])
                self.assertEqual(0, self.hits())


class TheSetupScriptCarriesTheBoxTests(SimpleTestCase):

    def test_a_chip_is_pressed_only_while_the_box_is_unticked(self):
        self.assertEqual([True, True, False], script(self, r"""
var target = setupRecipeTarget(recipe({focus: 'crit'}), page);
return [null, false, true].map(function(on) {
    return setupRecipeMatches(target, {focus: ['crit'], priority: 'balanced', mode: 'general', guard: 10, weightsOnly: on});
});
"""))

    def test_a_shared_setup_says_the_box_and_an_older_one_leaves_it_alone(self):
        self.assertEqual([['on', True, [True]], ['off', False, [False]], [None, None, []]], script(self, r"""
return [true, false, null].map(function(on) {
    var fragment = setupShareEncode({game: 'dofus3', boxes: [], weightsOnly: on});
    var state = setupShareParse(fragment, page);
    var env = controls({});
    var set = [];
    env.weightsOnly = function(value) { set.push(value); };
    setupFillControls({scope: page.focus, boxes: null, weightsOnly: state.weightsOnly}, env);
    var named = /weights_only=(\w+)/.exec(fragment);
    return [named ? named[1] : null, state.weightsOnly, set];
});
"""))

    def test_any_other_value_refuses_the_shared_setup(self):
        self.assertIsNone(script(self, "return setupShareParse('setup=1&game=dofus3&weights_only=1', page);"))

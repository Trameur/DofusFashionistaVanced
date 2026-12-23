# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The build score is the objective the search maximises on the build's weights plus the weapon hits, so a set it prefers never shows less than the one it beat."""
import copy
import pickle
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import caches
from django.test import Client, RequestFactory, TestCase

from chardata.coaching_view import create_build
from chardata.dofusbook_view import _place_items
from chardata.fashion_action import _model_input, _store_set
from chardata.lock_forbid import set_item_included
from chardata.min_stats import set_max_stats
from chardata.models import SolutionGeneration
from chardata.options import get_options, set_setup_choices
from chardata.own_value import weights_value
from chardata.presets import WEIGHTS_ONLY_OPTION
from chardata.solution import get_solution, set_minimal_solution
from chardata.solution_history import get_generation_solution
from chardata.solution_scores import calculate_score_from_stats, project_build_score
from chardata.solution_view import shared_build_path
from chardata.solver_guard import pulp_solver_required
from chardata.stats_weights import get_stats_weights, set_stats_weights
from chardata.util import base_stats_by_attr_for, character_own_stats
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.model import MAXIMUM_TRUNCATE, Model
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure, set_current_game_version

ABYSSAL_DOFUS = 18043
GALLOWS_OF_EPHEDRYA = 27545
MAJOR_VIGOUR = 16332
OBSERVER = 16336
VERDANT_DOFUS = 29135
HITS = 'chardata.solution_scores.worn_weapon_hits'


class _ABuild(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.owner = User.objects.create_user('ranker', 'ranker@test.local', 'pw-42-solid')
        self.client.force_login(self.owner)

    def request(self, version='dofus3'):
        request = RequestFactory().get('/')
        request.user, request.session, request.game_version = self.owner, {}, version
        return request

    def build(self, version='dofus3', level=200, **weights):
        """A build that leaves the turn out, on these weights alone when some are given."""
        set_current_game_version(version)
        char = create_build(self.request(version), 'Iop', level, {'str'}, version)
        if weights:
            set_stats_weights(char, dict({key: 0 for key in get_stats_weights(char)}, **weights))
        set_setup_choices(char, {WEIGHTS_ONLY_OPTION: True})
        return char

    def minimal(self, char, *item_ids, **points):
        """A set as a search of the build returns it."""
        given = {'options': get_options(char), 'base_stats_by_attr': base_stats_by_attr_for(char),
                 'char_level': char.level, 'origin': 'generated', 'locked_equips': {}}
        return ModelResultMinimal.from_item_id_list(
            item_ids, given, {key: points.get(key, 0) for _name, key in STATS_NAMES})

    def objective(self, char, minimal):
        """What the search compares the set on."""
        plain = _model_input(self.request(char.game_version), char, get_stats_weights(char))
        return weights_value(char, minimal, plain)

    def gear_alone(self, char, minimal):
        _store_set(char, minimal.stats, copy.deepcopy(minimal))
        return calculate_score_from_stats(get_solution(char).get_stats_gear(), get_stats_weights(char))

    def page(self, char, client=None, path=None):
        response = (client or self.client).get(path or '/solution/%d/' % char.pk)
        self.assertEqual(200, response.status_code)
        return response.context


class TheOrderOfTheSearchIsTheOrderOfThePageTests(_ABuild):

    def assert_kept(self, char, better, worse):
        """The set the search prefers shows the higher score, though its gear alone is worth less."""
        self.assertGreater(self.objective(char, better), self.objective(char, worse))
        self.assertLess(self.gear_alone(char, better), self.gear_alone(char, worse))
        SolutionGeneration.objects.filter(char=char).delete()
        for current, saved in ((better, worse), (worse, better)):
            _store_set(char, saved.stats, copy.deepcopy(saved))
            row = SolutionGeneration.objects.filter(char=char).latest('id')
            _store_set(char, current.stats, copy.deepcopy(current))
            context = self.page(char)
            entry = next(entry for entry in context['generation_history'] if entry['id'] == row.id)
            self.assertEqual((int(round(self.objective(char, current))), int(round(self.objective(char, saved)))),
                             (context['build_score'], entry['score']))
            self.assertEqual(entry['score'] - context['build_score'], entry['score_delta'])
            self.assertEqual(saved is better, entry['score_delta'] > 0)

    def test_a_set_ahead_by_the_effect_of_an_item_shows_more(self):
        char = self.build(ap=2000, mp=1000, pow=10)
        self.assert_kept(char, self.minimal(char, ABYSSAL_DOFUS), self.minimal(char, MAJOR_VIGOUR))

    def test_a_set_ahead_by_its_points_shows_more(self):
        char = self.build(str=10, vit=1, pow=10)
        self.assert_kept(char, self.minimal(char, OBSERVER, str=300), self.minimal(char, MAJOR_VIGOUR, vit=300))

    def test_range_above_the_cap_of_the_game_adds_nothing(self):
        char = self.build(range=500, pow=10)
        ranged = self.ranged_pieces()
        better = self.minimal(char, MAJOR_VIGOUR, *ranged)
        self.assert_kept(char, better, self.minimal(char, OBSERVER, *ranged))

    def ranged_pieces(self):
        """Pieces reaching the range cap on their own, the most ranged one of each type."""
        structure = get_structure('dofus3')
        key = structure.get_stat_by_key('range').id
        best = {}
        for item in structure.get_available_items_list():
            reach = dict(item.stats).get(key, 0)
            kind = structure.get_type_name_by_id(item.type)
            if kind not in ('Dofus', 'Weapon', 'Shield') and item.level <= 200 and reach > best.get(kind, (0, 0))[0]:
                best[kind] = (reach, item.id)
        self.assertGreaterEqual(sum(reach for reach, _id in best.values()), 6)
        return [item_id for _reach, item_id in best.values()]

    def test_a_stat_above_its_counts_up_to_maximum_adds_nothing(self):
        char = self.build(range=1000, pow=10)
        set_max_stats(char, {'Range': {'value': 2, 'mode': MAXIMUM_TRUNCATE}})
        self.assert_kept(char, self.minimal(char, OBSERVER, MAJOR_VIGOUR), self.minimal(char, OBSERVER, VERDANT_DOFUS))


@pulp_solver_required
class TheScoreIsTheObjectiveOfTheSolverTests(_ABuild):

    def assert_scored_as_solved(self, char):
        """The solved set, the page's reading of it and its snapshot all show the objective the solver ended on."""
        given = _model_input(self.request(char.game_version), char, get_stats_weights(char))
        model = Model(stat_overrides=given.stat_overrides, temporix=bool(given.options.get('temporix')))
        model.setup(given)
        model.run(2)
        self.assertEqual('Optimal', model.get_solved_status())
        asked = model.problem.objective_value
        _store_set(char, model.get_stats(), model.get_result_minimal())
        read = get_solution(char), get_generation_solution(char, SolutionGeneration.objects.get(char=char))
        set_current_game_version('dofus3')
        for solution in read:
            score = project_build_score(char, solution)
            self.assertEqual(0, score.weapon_hits)
            self.assertAlmostEqual(asked, score.total, delta=0.501)
        return solution

    def test_every_version_scores_its_sets_as_its_solver_does(self):
        for version, shiny in (('dofus3', False), ('beta', False), ('dofus2', False), ('touch', False),
                               ('touch', True), ('retro', False)):
            with self.subTest(version=version, temporix=shiny):
                char = self.build(version, 60)
                if shiny:
                    char.options = pickle.dumps(dict(get_options(char), temporix=True))
                set_max_stats(char, {'Vitality': {'value': 250, 'mode': MAXIMUM_TRUNCATE}})
                self.assert_scored_as_solved(char)

    def test_points_placed_by_hand_count_as_the_ones_the_search_places(self):
        char = self.build(level=60)
        char.allow_points_distribution = False
        char.save()
        self.assertEqual(1, char.charbasestats_set.filter(stat='Strength').update(total_value=250))
        self.assert_scored_as_solved(char)

    def test_the_beta_counts_the_effects_its_solver_values_without_a_table(self):
        char = self.build('beta')
        crimson = get_structure('beta').get_item_by_name('Crimson Dofus').id
        set_item_included(char, crimson, 'dofus1', True)
        solution = self.assert_scored_as_solved(char)
        self.assertIn(crimson, [piece.id for piece in solution.item_list if piece.item_added])


class EverySetScoresByTheSameRuleTests(_ABuild):

    def setUp(self):
        super().setUp()
        self.char = self.build(ap=2000, mp=1000, pow=10, str=10, pp=3)
        self.set = self.minimal(self.char, ABYSSAL_DOFUS, str=300)

    def stored(self, minimal):
        """(the score of the stored set, the one of its snapshot)."""
        SolutionGeneration.objects.filter(char=self.char).delete()
        _store_set(self.char, self.set.stats, minimal)
        row = SolutionGeneration.objects.filter(char=self.char).latest('id')
        context = self.page(self.char)
        entry, = [one for one in context['generation_history'] if one['id'] == row.id]
        self.assertEqual(0, entry['score_delta'])
        return context['build_score'], entry['score']

    def test_the_total_is_the_objective_plus_the_hits(self):
        worn = self.minimal(self.char, ABYSSAL_DOFUS, GALLOWS_OF_EPHEDRYA, str=300)
        set_setup_choices(self.char, {WEIGHTS_ONLY_OPTION: None})
        with mock.patch(HITS, return_value=3238.4):
            self.assertEqual([int(round(self.objective(self.char, worn))) + 3238] * 2, list(self.stored(worn)))

    def test_a_set_stored_before_the_change_scores_like_a_new_one(self):
        new = self.stored(copy.deepcopy(self.set))
        self.assertEqual([int(round(self.objective(self.char, self.set)))] * 2, list(new))
        own = character_own_stats(200, 'Iop', 'dofus3')
        for name, base in (('no own stats', {}), ('own stats of an older release', dict.fromkeys(own, 1))):
            with self.subTest(base=name):
                old = copy.deepcopy(self.set)
                old.input['base_stats_by_attr'] = dict(
                    {key: value for key, value in old.input['base_stats_by_attr'].items() if key not in own}, **base)
                del old.exo_option_tops_owned
                self.assertEqual(new, self.stored(old))

    def test_a_guest_sees_the_score_of_the_owner(self):
        self.char.link_shared = True
        self.char.save()
        score, _snapshot = self.stored(copy.deepcopy(self.set))
        self.assertEqual(score, self.page(self.char, Client(), shared_build_path(self.char))['build_score'])

    def test_a_swapped_piece_moves_the_score_by_the_objective(self):
        self.stored(copy.deepcopy(self.set))
        response = self.client.post('/exchange/%d/' % self.char.pk, {'itemName': MAJOR_VIGOUR, 'slot': 'dofus1'})
        self.assertEqual(200, response.status_code)
        swapped = self.minimal(self.char, MAJOR_VIGOUR, str=300)
        self.assertEqual(int(round(self.objective(self.char, swapped))), self.page(self.char)['build_score'])

    def test_an_imported_set_and_an_empty_one_score_without_placed_points(self):
        _place_items(self.char, [ABYSSAL_DOFUS])
        self.char.refresh_from_db()
        imported = self.page(self.char)['build_score']
        self.assertEqual(int(round(self.objective(self.char, self.minimal(self.char, ABYSSAL_DOFUS)))), imported)
        given = dict(self.set.input)
        set_minimal_solution(self.char, ModelResultMinimal.generate_empty_solution(given))
        self.assertEqual(1600, imported - self.page(self.char)['build_score'])

    def test_a_set_that_cannot_be_read_shows_no_score(self):
        self.stored(copy.deepcopy(self.set))
        with mock.patch('chardata.solution_scores.objective_of', side_effect=ValueError('unreadable')), \
                self.assertLogs('chardata.solution_scores', 'ERROR'):
            context = self.page(self.char)
        self.assertFalse(context['has_build_score'])
        self.assertEqual([False], [entry['has_score'] for entry in context['generation_history']])

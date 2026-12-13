# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A maximum either keeps a characteristic of the solved set at most its value, or stops scoring it above that value."""
import math

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata.coaching_view import create_build
from chardata.fashion_action import _model_input
from chardata.min_stats import set_max_stats, set_min_stats
from chardata.solver_guard import pulp_solver_required
from chardata.stats_weights import set_stats_weights
from fashionistapulp.model import (MAXIMUM_ABSOLUTE, MAXIMUM_TRUNCATE, TRUNCATED_PREFIX, Model,
                                   _minimum_bound)
from fashionistapulp.modelresult import model_result_from_minimal
from fashionistapulp.structure import get_structure, set_current_game_version


class _ASolve(TestCase):

    version = 'dofus3'
    char_class = 'Iop'
    level = 200
    weights = {'ap': 1000, 'mp': 800, 'vit': 3, 'str': 1}

    def setUp(self):
        set_current_game_version(self.version)
        self.addCleanup(set_current_game_version, 'dofus3')
        self.structure = get_structure(self.version)
        owner = User.objects.create_user('maxstat', 'ms@test.local', 'pw-max-stat-1')
        self.request = RequestFactory().get('/')
        self.request.user = owner
        self.request.game_version = self.version
        self.char = create_build(self.request, self.char_class, self.level, {'str'},
                                 self.version)
        set_min_stats(self.char, {})
        set_stats_weights(self.char, dict(self.weights))

    def model_input(self, maximums=None, minimums=None):
        set_min_stats(self.char, dict(minimums or {}))
        set_max_stats(self.char, maximums or {})
        return _model_input(self.request, self.char, dict(self.weights))

    def solved(self, model_input, model=None):
        model = model or Model()
        model.setup(model_input)
        model.run(1)
        self.assertEqual('Optimal', model.get_solved_status())
        return model

    def variable(self, model, name):
        stat = self.structure.get_stat_by_name(name)
        return model.problem.pulp_vars['stat_%d' % stat.id].varValue

    def sheet(self, model, name):
        totals = model_result_from_minimal(model.get_result_minimal()).get_stats_total()
        return totals[self.structure.get_stat_by_name(name).key]


class _AbsoluteMaximumsAreKept(object):

    vitality_cap = 600
    ap_cap = 9

    def test_the_set_wears_more_than_the_maximums_without_them(self):
        model = self.solved(self.model_input())
        self.assertGreater(self.sheet(model, 'Vitality'), self.vitality_cap)
        self.assertGreater(self.sheet(model, 'AP'), self.ap_cap)

    def test_the_sheet_stays_at_or_below_every_absolute_maximum(self):
        model = self.solved(self.model_input({
            'Vitality': {'value': self.vitality_cap, 'mode': MAXIMUM_ABSOLUTE},
            'AP': {'value': self.ap_cap, 'mode': MAXIMUM_ABSOLUTE}}))
        self.assertLessEqual(self.sheet(model, 'Vitality'), self.vitality_cap)
        self.assertLessEqual(self.sheet(model, 'AP'), self.ap_cap)
        self.assertLessEqual(self.variable(model, 'Vitality'), self.vitality_cap + 1e-6)


@pulp_solver_required
class Dofus3AbsoluteMaximumsAreKeptTests(_AbsoluteMaximumsAreKept, _ASolve):
    pass


@pulp_solver_required
class TouchAbsoluteMaximumsAreKeptTests(_AbsoluteMaximumsAreKept, _ASolve):
    version = 'touch'
    vitality_cap = 300
    ap_cap = 8


@pulp_solver_required
class RetroAbsoluteMaximumsAreKeptTests(_AbsoluteMaximumsAreKept, _ASolve):
    version = 'retro'
    char_class = 'Ecaflip'
    level = 100
    vitality_cap = 150
    ap_cap = 7


@pulp_solver_required
class ATruncatedMaximumStopsScoringAboveItsValueTests(_ASolve):

    cap = 300

    def truncated(self):
        return self.model_input({'Vitality': {'value': self.cap, 'mode': MAXIMUM_TRUNCATE}})

    def test_the_scored_vitality_never_goes_above_the_maximum(self):
        model = self.solved(self.truncated())
        vitality = self.structure.get_stat_by_name('Vitality')
        scored = model.problem.pulp_vars['%s_%d' % (TRUNCATED_PREFIX, vitality.id)].varValue
        self.assertLessEqual(scored, self.cap + 1e-6)
        self.assertAlmostEqual(min(self.variable(model, 'Vitality'), self.cap), scored, places=4)

    def test_the_points_above_the_maximum_go_to_the_other_weighted_stats(self):
        plain = self.solved(self.model_input())
        capped = self.solved(self.truncated())
        self.assertGreater(self.variable(plain, 'Vitality'), self.cap)
        self.assertGreater(self.sheet(capped, 'Strength'), self.sheet(plain, 'Strength'))
        self.assertLess(capped.problem.pulp_lp.objective.value(),
                        plain.problem.pulp_lp.objective.value())

    def test_a_set_may_go_over_a_truncated_maximum(self):
        set_stats_weights(self.char, {'vit': 1})
        self.weights = {'vit': 1}
        model = self.solved(self.model_input(
            {'Vitality': {'value': 10, 'mode': MAXIMUM_TRUNCATE}},
            minimums={'Vitality': 200}))
        self.assertGreaterEqual(self.sheet(model, 'Vitality'), 200)

    def test_a_truncated_maximum_on_an_unweighted_stat_adds_nothing(self):
        model = Model()
        model.setup(self.model_input({'Wisdom': {'value': 10, 'mode': MAXIMUM_TRUNCATE}}))
        self.assertFalse([name for name in model.problem.pulp_vars
                          if name.startswith(TRUNCATED_PREFIX)])


@pulp_solver_required
class AReusedModelForgetsTheMaximumsOfTheLastSolveTests(_ASolve):

    def test_the_next_setup_drops_the_constraints_and_the_capped_variables(self):
        model = Model()
        model.setup(self.model_input({
            'Vitality': {'value': 100, 'mode': MAXIMUM_TRUNCATE},
            'AP': {'value': 8, 'mode': MAXIMUM_ABSOLUTE}}))
        lp = model.problem.pulp_lp
        self.assertTrue([name for name in lp.constraints if name.startswith('stat_maximum_')])
        self.assertTrue([name for name in model.problem.pulp_vars
                         if name.startswith(TRUNCATED_PREFIX)])

        self.solved(self.model_input(), model)
        self.assertFalse([name for name in lp.constraints
                          if name.startswith(('stat_maximum_', TRUNCATED_PREFIX))])
        self.assertFalse([name for name in model.problem.pulp_vars
                          if name.startswith(TRUNCATED_PREFIX)])
        self.assertFalse([variable for variable in lp.variables()
                          if variable.name.startswith(TRUNCATED_PREFIX)])
        self.assertGreater(self.sheet(model, 'AP'), 8)


@pulp_solver_required
class AMaximumBelowItsMinimumIsExplainedTests(_ASolve):

    def conflicting(self):
        return self.model_input({'Vitality': {'value': 100, 'mode': MAXIMUM_ABSOLUTE}},
                                minimums={'Vitality': 500})

    def test_the_solver_finds_no_set(self):
        model = Model()
        model.setup(self.conflicting())
        model.run(1)
        self.assertEqual('Infeasible', model.get_solved_status())

    def test_the_closest_solve_names_the_maximum_it_had_to_break(self):
        model_input = self.conflicting()
        model = Model()
        model.setup(model_input)
        shortfalls = model.add_elastic_minimums(model_input.minimum_stats, model_input.char_level)
        shortfalls += model.add_elastic_maximums()
        model.minimise_shortfall(shortfalls)
        model.run(1)
        self.assertEqual('Optimal', model.get_solved_status())
        self.assertIn('Vitality', [name for name, _variable, _asked, _weight in shortfalls])
        self.assertGreater(model.get_shortfall(shortfalls), 0)


@pulp_solver_required
class AnAbsoluteMaximumBelowASetCapBoundsTheSheetTests(_ASolve):

    def locked_cire_momore(self, maximums=None):
        model_input = self.model_input(maximums)
        model_input.locked_equips = {
            'weapon': self.structure.get_item_by_name('Claymomore').id,
            'hat': self.structure.get_item_by_name("Cire's Sorrow").id}
        return model_input

    def test_the_two_piece_cap_alone_shows_more_mp_than_the_maximums(self):
        model = self.solved(self.locked_cire_momore())
        self.assertGreater(self.sheet(model, 'MP'), 2)

    def test_the_sheet_never_shows_more_mp_than_the_maximum(self):
        for maximum in (2, 1):
            model = Model()
            model.setup(self.locked_cire_momore({'MP': {'value': maximum,
                                                        'mode': MAXIMUM_ABSOLUTE}}))
            model.run(1)
            if model.get_solved_status() == 'Infeasible':
                continue
            self.assertEqual('Optimal', model.get_solved_status())
            self.assertLessEqual(self.sheet(model, 'MP'), maximum)
            self.assertEqual(self.sheet(model, 'MP'), round(self.variable(model, 'MP')))


@pulp_solver_required
class ATruncatedStatWithDependenciesNeverPaysToLowerThemTests(_ASolve):

    plain_weights = {'str': 1, 'vit': 1}
    main_stats = ('Strength', 'Vitality', 'Agility', 'Chance', 'Intelligence', 'Wisdom')

    def solve_with(self, weights, maximums=None):
        self.weights = dict(weights)
        set_stats_weights(self.char, dict(weights))
        model = self.solved(self.model_input(maximums))
        self.assertTrue(model.problem.solution_is_proven())
        return model

    def assert_only_the_bound_is_added(self, key, weight, name, value):
        plain = self.solve_with(self.plain_weights)
        capped = self.solve_with(dict(self.plain_weights, **{key: weight}),
                                 {name: {'value': value, 'mode': MAXIMUM_TRUNCATE}})
        bound = _minimum_bound(self.version, name, value, self.level)
        stat = self.structure.get_stat_by_name(name)
        scored = capped.problem.pulp_vars['%s_%d' % (TRUNCATED_PREFIX, stat.id)].varValue
        self.assertAlmostEqual(min(self.variable(capped, name), bound), scored, places=4)
        objective = capped.problem.pulp_lp.objective.value()
        self.assertGreaterEqual(objective, plain.problem.pulp_lp.objective.value() - 1e-3)
        self.assertLessEqual(objective,
                             plain.problem.pulp_lp.objective.value() + weight * bound + 1e-3)
        for main in self.main_stats:
            self.assertGreaterEqual(self.sheet(capped, main), 0, main)

    def test_initiative_truncated_below_what_the_main_stats_give_adds_only_its_bound(self):
        self.assert_only_the_bound_is_added('init', 3, 'Initiative', 100)

    def test_initiative_truncated_between_the_main_stats_and_the_set_never_lowers_them(self):
        self.assert_only_the_bound_is_added('init', 3, 'Initiative', 1500)


@pulp_solver_required
class ATruncateThatNeverBindsScoresLikeNoMaximumTests(_ASolve):

    def solve_with(self, weights, maximums=None):
        self.weights = dict(weights)
        set_stats_weights(self.char, dict(weights))
        model = self.solved(self.model_input(maximums))
        self.assertTrue(model.problem.solution_is_proven())
        return model

    def worn(self, model):
        return sorted(name for name, variable in model.problem.pulp_vars.items()
                      if name.startswith('x_') and (variable.varValue or 0) > 0.5)

    def scored(self, model):
        """The worn pieces by type, set and weighted lines: two pieces that score the same are one entry."""
        weighted = {self.structure.get_stat_by_key(key).id for key in self.weights}
        pieces = []
        for name in self.worn(model):
            item = self.structure.get_item_by_id(int(name[2:].replace('_', '-')))
            pieces.append((item.type, item.set or 0,
                           sorted((stat, value) for stat, value in item.stats if stat in weighted)))
        return sorted(pieces)

    def assert_same_solve(self, weights, name, value, same_set=True):
        plain = self.solve_with(weights)
        capped = self.capped = self.solve_with(weights, {name: {'value': value,
                                                                'mode': MAXIMUM_TRUNCATE}})
        self.assertAlmostEqual(plain.problem.pulp_lp.objective.value(),
                               capped.problem.pulp_lp.objective.value(), places=3)
        if same_set:
            self.assertEqual(self.scored(plain), self.scored(capped))

    def test_initiative_truncated_beyond_its_range_reads_its_own_value_and_keeps_the_set(self):
        self.assert_same_solve({'str': 1, 'vit': 1, 'init': 3}, 'Initiative', 1000000)
        initiative = self.structure.get_stat_by_name('Initiative').id
        constraints = self.capped.problem.pulp_lp.constraints
        self.assertIn('%s_%d_own' % (TRUNCATED_PREFIX, initiative), constraints)
        self.assertNotIn('%s_%d_cap' % (TRUNCATED_PREFIX, initiative), constraints)

    def test_a_saved_counts_up_to_on_hp_still_solves(self):
        self.assert_same_solve({'str': 1, 'vit': 1, 'hp': 1}, 'HP', 5000, same_set=False)


@pulp_solver_required
class ATruncateJustAboveTheSolvedValueKeepsTheObjectiveTests(_ASolve):

    weights = {'str': 1, 'vit': 1, 'init': 3, 'ch': 20}

    def solve(self, maximums=None, hinges=(), minimums=None):
        model_input = self.model_input(maximums, minimums)
        model_input.crit_hinges = tuple(hinges)
        model = self.solved(model_input)
        self.assertTrue(model.problem.solution_is_proven())
        return model

    def just_above(self, model, *names):
        return {name: {'value': int(math.ceil(self.variable(model, name) - 1e-6)) + 1,
                       'mode': MAXIMUM_TRUNCATE} for name in names}

    def rows(self, model, name):
        prefix = '%s_%d_' % (TRUNCATED_PREFIX, self.structure.get_stat_by_name(name).id)
        return sorted(row[len(prefix):] for row in model.problem.pulp_lp.constraints
                      if row.startswith(prefix))

    def test_initiative_and_vitality_take_the_upper_rows_and_score_the_same(self):
        plain = self.solve()
        capped = self.solve(self.just_above(plain, 'Initiative', 'Vitality'))
        for name in ('Initiative', 'Vitality'):
            self.assertEqual(['cap', 'raw'], self.rows(capped, name), name)
        self.assertAlmostEqual(plain.problem.pulp_lp.objective.value(),
                               capped.problem.pulp_lp.objective.value(), places=3)

    def test_crit_under_its_tiers_takes_the_big_m_rows_and_scores_the_same(self):
        hinges = ((5, 15), (20, 10))
        plain = self.solve(hinges=hinges)
        capped = self.solve(self.just_above(plain, 'Critical Hits'), hinges)
        self.assertEqual(['cap', 'raw', 'takes_cap', 'takes_own'],
                         self.rows(capped, 'Critical Hits'))
        self.assertAlmostEqual(plain.problem.pulp_lp.objective.value(),
                               capped.problem.pulp_lp.objective.value(), places=3)

    def test_crit_tiers_paying_less_than_nothing_never_lower_the_scored_crit(self):
        cap = 40
        capped = self.solve({'Critical Hits': {'value': cap, 'mode': MAXIMUM_TRUNCATE}},
                            ((10, 30),), {'Critical Hits': 30})
        crit = self.structure.get_stat_by_name('Critical Hits')
        scored = capped.problem.pulp_vars['%s_%d' % (TRUNCATED_PREFIX, crit.id)].varValue
        self.assertGreaterEqual(scored, 30 - 1e-6)
        self.assertAlmostEqual(min(self.variable(capped, 'Critical Hits'), cap), scored, places=4)


@pulp_solver_required
class TheApTiersReadTheApTheSetHasTests(_ASolve):

    def test_a_truncated_ap_leaves_the_tier_at_the_ap_of_the_set(self):
        emerald = self.structure.get_item_by_name('Emerald Dofus')
        model_input = self.model_input({'AP': {'value': 12, 'mode': MAXIMUM_TRUNCATE}})
        model_input.modifier_values = {emerald.id: {9: 5000}}
        model = self.solved(model_input)
        tiers = [int(name.split('_')[1]) for name, variable in model.problem.pulp_vars.items()
                 if name.startswith('modap_') and variable.varValue > 0.5]
        self.assertTrue(tiers)
        self.assertEqual([round(self.variable(model, 'AP'))] * len(tiers), tiers)

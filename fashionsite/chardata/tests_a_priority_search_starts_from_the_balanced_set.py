# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The solve that keeps the safeguard starts from the balanced set, found now or remembered."""
from unittest import mock

from django.test import TestCase

from chardata.char_blobs import read_char_blob
from chardata.solution_memory import DatabaseSolutionMemory
from chardata.solver_guard import pulp_solver_required
from chardata.tests_a_priority_keeps_the_safeguard_share_of_the_balanced_build import _BuildMixin
from fashionistapulp.model import Model


class APrioritySearchStartsFromTheBalancedSetTests(_BuildMixin, TestCase):

    def searched(self, char, terms=None):
        """(start given, whether CBC took it, values found) of each solve of one search."""
        runs = []
        real = Model.run

        def run(model, *args, **options):
            real(model, *args, **options)
            state = model.get_search_state()
            runs.append((options.get('warm_start'), state['start_accepted'], state['values'],
                         state['start_objective'], state['objective']))

        with mock.patch.object(Model, 'run', run), \
                mock.patch('chardata.fashion_action.weapon_hit_terms', return_value=terms or {}), \
                mock.patch('chardata.fashion_action.crit_hinges', return_value=None), \
                mock.patch('chardata.fashion_action.range_hinges', return_value=()), \
                mock.patch('chardata.fashion_action.MEMORY', DatabaseSolutionMemory()):
            self.client.get('/fashion/%d/' % char.pk)
        return runs

    @pulp_solver_required
    def test_the_guarded_solve_takes_the_balanced_set_and_never_ends_below_it(self):
        balanced, guarded = self.searched(self.build({'str'}, 'damage'))
        self.assertIsNone(balanced[0])
        self.assertEqual(balanced[2], guarded[0])
        self.assertTrue(guarded[1])
        self.assertGreaterEqual(guarded[4], guarded[3])

    @pulp_solver_required
    def test_the_start_is_the_balanced_set_kept_and_not_the_last_one_solved(self):
        with mock.patch('chardata.fashion_action._worth_more',
                        side_effect=lambda char, solved, weighed, model_input: solved):
            runs = self.searched(self.build({'str'}, 'damage'), {self.hat.id: 1e7})
        kept, priced = runs[0][2], runs[1][2]
        self.assertNotEqual(kept, priced)
        self.assertEqual(kept, runs[2][0])
        self.assertTrue(runs[2][1])

    @pulp_solver_required
    def test_a_balanced_set_read_from_memory_is_a_start_too(self):
        plain, = self.searched(self.build({'str'}))
        guarded, = self.searched(self.build({'str'}, 'damage'))
        self.assertIsNone(plain[0])
        self.assertEqual(plain[2], guarded[0])
        self.assertTrue(guarded[1])

    @pulp_solver_required
    def test_the_saved_build_carries_no_start(self):
        char = self.build({'str'}, 'damage')
        self.searched(char)
        char.refresh_from_db()
        minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        self.assertTrue(minimal.proven)
        self.assertFalse(hasattr(minimal, 'start'))

# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu search started from the site ends inside the time the page has, on invented items."""

import time
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_search, wakfu_solution
from chardata.fashion_action import GUARD_BUDGET_SECONDS
from chardata.models import SolutionMemory
from chardata.tests_wakfu_solve_obeys_every_rule_on_invented_items import (
    AMULET, BOOTS, HELMET, LEVEL, InventedItemsCase, item)
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import make_char
from fashionistapulp import wakfu_closest, wakfu_model, wakfu_solve

WISE_HELM, LUCKY_HELM, AP_HELM, WISE_AMULET, AP_AMULET, LUCKY_BOOTS, HIGH_BOOTS = (
    range(2001, 2008))
BREED = 1


class AWakfuWebSolveReturnsWithinTheGuardBudgetTests(InventedItemsCase, TestCase):
    @classmethod
    def catalogue(cls):
        return [
            item(WISE_HELM, HELMET, 'Wise Helm', wisdom=3),
            item(LUCKY_HELM, HELMET, 'Lucky Helm', prospection=10),
            item(AP_HELM, HELMET, 'Ap Helm', ap=1),
            item(WISE_AMULET, AMULET, 'Wise Amulet', wisdom=5),
            item(AP_AMULET, AMULET, 'Ap Amulet', ap=1),
            item(LUCKY_BOOTS, BOOTS, 'Lucky Boots', prospection=2, hp=10),
            item(HIGH_BOOTS, BOOTS, 'High Boots', level=LEVEL + 1, prospection=90),
        ]

    def setUp(self):
        cache.clear()
        switched = wakfu_flag(True)
        switched.__enter__()
        self.addCleanup(switched.__exit__, None, None, None)
        patched = mock.patch.object(wakfu_search, 'get_structure', return_value=self.structure)
        patched.start()
        self.addCleanup(patched.stop)
        self.owner = get_user_model().objects.create_user('wakfu_owner', password='x')
        self.client.force_login(self.owner)

    def mule(self, **choices):
        return make_char(self.owner, level=LEVEL, **{
            'class_id': BREED, 'preset': 'mule', 'elements': (), 'aptitudes': 'none',
            'runes': 'none', 'sublimations': 'none', 'passives': 'none', **choices})

    def held(self, char):
        char.refresh_from_db()
        return wakfu_solution.read(char)

    def far(self):
        return time.monotonic() + GUARD_BUDGET_SECONDS

    def test_the_fashion_page_stores_a_set_and_opens_it_inside_the_budget(self):
        char = self.mule()
        started = time.monotonic()
        response = self.client.get('/wakfu/fashion/%d/' % char.id)
        self.assertLess(time.monotonic() - started, GUARD_BUDGET_SECONDS)
        self.assertRedirects(response, '/wakfu/solution/%d/' % char.id,
                             fetch_redirect_response=False)
        self.assertEqual({'HEAD': LUCKY_HELM, 'NECK': WISE_AMULET, 'LEGS': LUCKY_BOOTS},
                         self.held(char).item_per_slot)

    def test_the_solver_is_given_less_than_the_time_left(self):
        asked = wakfu_search.Search(self.mule())
        for left in (GUARD_BUDGET_SECONDS, 60, 25):
            with self.subTest(left=left), mock.patch.object(
                    wakfu_solve, 'solve_build', side_effect=ValueError('stop')) as solver:
                with self.assertRaises(wakfu_search.NoSet):
                    asked.run(time.monotonic() + left)
                self.assertLessEqual(
                    solver.call_args.kwargs['seconds'] + wakfu_search.OVERRUN_SECONDS, left)

    def test_too_little_time_left_starts_no_solve(self):
        asked = wakfu_search.Search(self.mule())
        with mock.patch.object(wakfu_solve, 'solve_build') as solver:
            with self.assertRaises(wakfu_search.NoSet) as none:
                asked.run(time.monotonic() + wakfu_search.LEAST_SECONDS)
        self.assertEqual(wakfu_search.TIME, none.exception.cause)
        solver.assert_not_called()

    def test_a_second_search_of_the_same_choices_reads_the_first_one(self):
        first, second = self.mule(), self.mule()
        self.client.get('/wakfu/fashion/%d/' % first.id)
        with mock.patch.object(wakfu_solve, 'solve_build') as solver:
            self.client.get('/wakfu/fashion/%d/' % second.id)
        solver.assert_not_called()
        self.assertEqual(self.held(first).item_per_slot, self.held(second).item_per_slot)
        self.assertEqual(1, SolutionMemory.objects.count())

    def test_search_again_solves_again(self):
        char = self.mule()
        self.client.get('/wakfu/fashion/%d/' % char.id)
        with mock.patch.object(wakfu_solve, 'solve_build',
                               side_effect=wakfu_solve.solve_build) as solver:
            self.client.post('/wakfu/searchagain/%d/' % char.id)
        self.assertEqual(1, solver.call_count)

    def test_a_search_from_the_totals_of_a_set_gives_no_lesser_set(self):
        asked = wakfu_search.Search(self.mule())
        stored = asked.run(self.far())
        found, better = wakfu_search.search_on(asked, stored, self.far())
        self.assertFalse(better)
        self.assertEqual(stored.item_per_slot, found.item_per_slot)
        self.assertGreaterEqual(found.value, stored.value - 1e-9)

    def test_minimums_out_of_reach_give_the_nearest_set_and_what_it_misses(self):
        char = self.mule(minimums={'ap': 12})
        response = self.client.get('/wakfu/fashion/%d/' % char.id)
        self.assertRedirects(response, '/wakfu/infeasible/%d/' % char.id,
                             fetch_redirect_response=False)
        self.assertIsNone(self.held(char))
        found = wakfu_search.closest(wakfu_search.Search(char), self.far())
        self.assertEqual((('ap', 12, 8),), found.shortfalls)
        self.assertEqual({AP_HELM, AP_AMULET},
                         {found.item_per_slot[place] for place in ('HEAD', 'NECK')})

    def test_the_nearest_minimums_keep_the_ones_a_set_reaches(self):
        asked = wakfu_search.Search(self.mule(minimums={'ap': 12, 'hp': 1}))
        reachable, reason = wakfu_closest.nearest_minimums(
            self.structure, seconds=20, **asked.arguments)
        self.assertIsNone(reason)
        self.assertEqual(dict(asked.arguments['minimums'], ap=8), reachable)

    def test_locks_that_clash_are_refused_by_every_search_as_choices(self):
        asked = wakfu_search.Search(self.mule(
            minimums={'ap': 12}, locked=((WISE_HELM, 'HEAD'), (LUCKY_HELM, 'HEAD'))))
        for search in (wakfu_search.search, wakfu_search.closest):
            with self.subTest(search=search.__name__):
                with self.assertRaises(wakfu_search.NoSet) as none:
                    search(asked, self.far())
                self.assertEqual(wakfu_search.CHOICES, none.exception.cause)

    def test_only_a_proof_of_the_solver_is_called_infeasible(self):
        asked = wakfu_search.Search(self.mule(minimums={'ap': 12}))
        for reason, cause in ((wakfu_model.INFEASIBLE, wakfu_search.INFEASIBLE),
                              (wakfu_model.TIME_LIMIT, wakfu_search.TIME),
                              ('undefined', wakfu_search.CRASH)):
            result = mock.Mock(worn=None, reason=reason, seconds=1)
            with self.subTest(reason=reason), mock.patch.object(
                    wakfu_solve, 'solve_build', return_value=result), mock.patch.object(
                    wakfu_closest, 'nearest_minimums', return_value=(None, reason)):
                for search in (wakfu_search.search, wakfu_search.closest):
                    with self.assertRaises(wakfu_search.NoSet) as none:
                        search(asked, self.far())
                    self.assertEqual(cause, none.exception.cause)

    def test_no_minimum_and_no_set_has_no_nearest_set(self):
        asked = wakfu_search.Search(self.mule())
        with self.assertRaises(wakfu_search.NoSet) as none:
            wakfu_search.closest(asked, self.far())
        self.assertEqual(wakfu_search.INFEASIBLE, none.exception.cause)

    def test_a_piece_put_in_by_hand_leaves_the_others(self):
        asked = wakfu_search.Search(self.mule())
        stored = asked.run(self.far())
        changed = wakfu_search.change_piece(asked, stored, 'HEAD', WISE_HELM, self.far())
        self.assertEqual(dict(stored.item_per_slot, HEAD=WISE_HELM), changed.item_per_slot)
        self.assertEqual(wakfu_solution.EDITED, changed.origin)
        bare = wakfu_search.change_piece(asked, changed, 'HEAD', None, self.far())
        self.assertEqual({'NECK': WISE_AMULET, 'LEGS': LUCKY_BOOTS}, bare.item_per_slot)

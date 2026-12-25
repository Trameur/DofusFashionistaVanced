# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""What a Wakfu search leaves alone: a better set, one stored during it, a deleted build."""

from unittest import mock

from chardata import wakfu_build_options, wakfu_search, wakfu_solution
from chardata.models import Char
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution import MEMORY
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution, pieces


class AWakfuSearchKeepsANewerOrBetterSetTests(ResultPageCase):
    def while_solving(self, act, found):
        def run(*_args, **_options):
            act()
            return found
        return mock.patch.object(wakfu_search.Search, 'run', side_effect=run)

    def test_a_search_again_that_finds_less_gives_the_remembered_set_back(self):
        key = wakfu_search.Search(self.char).key
        for value, kept in ((7.0, 10.0), (12.0, 12.0)):
            with self.subTest(value=value):
                MEMORY.keep_better(key, self.stored)
                with self.solving(make_solution(self.char, value=value)) as run:
                    self.client.post(self.path('searchagain'))
                run.assert_called_once()
                self.assertEqual(kept, self.held().value)
                self.assertEqual(kept, MEMORY.get(key).value)

    def test_a_set_stored_during_a_longer_search_or_a_change_stays(self):
        self.stored = make_solution(self.char, settled=False)
        newer = make_solution(self.char, value=11.0, item_per_slot=pieces(60))
        found = make_solution(self.char, value=15.0, item_per_slot=pieces(50))
        for name, values, note in (('continuesearch', {}, ''),
                                   ('remove', {'slot': 'HEAD'},
                                    '?done=change_moved&slot=HEAD#slot-HEAD')):
            with self.subTest(name=name):
                set_minimal_solution(self.char, self.stored)
                other = Char.objects.get(pk=self.char.pk)
                with self.while_solving(lambda: set_minimal_solution(other, newer), found):
                    response = self.client.post(self.path(name), values)
                self.assertEqual(self.path('solution') + note, response['Location'])
                self.assertEqual(newer.item_per_slot, self.held().item_per_slot)

    def test_a_build_deleted_during_its_search_stays_deleted_and_unchanged(self):
        before = bytes(Char.objects.get(pk=self.char.pk).minimal_solution)
        found = make_solution(self.char, value=15.0, item_per_slot=pieces(50))
        for name, values in (('searchagain', {}), ('remove', {'slot': 'HEAD'})):
            with self.subTest(name=name):
                Char.objects.filter(pk=self.char.pk).update(deleted=False)
                with self.while_solving(lambda: Char.objects.filter(pk=self.char.pk).update(
                        deleted=True), found):
                    response = self.client.post(self.path(name), values)
                    if name == 'searchagain':
                        self.assertEqual('changed', response.context['state'])
                    else:
                        self.assertEqual(302, response.status_code)
                held = Char.objects.get(pk=self.char.pk)
                self.assertTrue(held.deleted)
                self.assertEqual(before, bytes(held.minimal_solution))

    def test_a_choice_made_during_a_search_stays(self):
        head = self.stored.item_per_slot['HEAD']

        def forbid():
            other = Char.objects.get(pk=self.char.pk)
            wakfu_build_options.store(other, wakfu_build_options.forbid(
                wakfu_build_options.read(other), head))

        with self.while_solving(forbid, make_solution(self.char, value=15.0)):
            response = self.client.post(self.path('searchagain'))
        self.assertEqual('changed', response.context['state'])
        self.assertEqual((head,), tuple(self.choices().forbidden))
        self.assertEqual(10.0, self.held().value)
        self.assertIn('Your choices changed', self.text())

    def test_a_change_after_the_choices_moved_still_says_they_moved(self):
        found = make_solution(self.char, value=5.0)
        self.client.post(self.path('setitemforbidden'),
                         {'item_id': self.stored.item_per_slot['HEAD'], 'forbidden': 'true'})
        found.key = wakfu_search.Search(Char.objects.get(pk=self.char.pk)).key
        with self.solving(found):
            self.client.post(self.path('remove'), {'slot': 'NECK'})
        self.assertEqual(5.0, self.held().value)
        self.assertIn('Your choices changed', self.text())

    def test_a_change_leaves_out_a_piece_the_game_removed(self):
        gone = 999999999
        self.stored.item_per_slot = dict(self.stored.item_per_slot, NECK=gone)
        set_minimal_solution(self.char, self.stored)
        with self.solving(make_solution(self.char)) as run:
            self.client.post(self.path('remove'), {'slot': 'HEAD'})
        asked = {place for _ident, place in run.call_args.kwargs['locked']}
        self.assertEqual({'CHEST', 'BELT'}, asked)
        self.assertIsInstance(self.held(), wakfu_solution.WakfuSolution)

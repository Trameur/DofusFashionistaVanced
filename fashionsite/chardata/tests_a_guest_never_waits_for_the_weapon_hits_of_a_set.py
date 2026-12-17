# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A search keeps the weapon hits of its set with the set: a guest reads them there or sees the score without them, and only the owner's view reads them again."""
import pickle
import pickletools
from unittest import mock

from django.core.cache import caches
from django.test import Client, TestCase

from chardata import solution_scores
from chardata.char_blobs import read_char_blob
from chardata.fashion_action import set_stats
from chardata.options import set_setup_choices
from chardata.presets import WEIGHTS_ONLY_OPTION
from chardata.solution import get_solution
from chardata.solution_scores import store_weapon_hits
from chardata.solution_view import shared_build_path
from chardata.stats_weights import get_stats_weights, set_stats_weights
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import (
    _BuildMixin, _Clock, _ElasticModel, _Memory, _PooledModel)
from chardata.tests_a_search_stopped_on_time_can_go_on import _FlowMixin, _outcome
from chardata.tests_the_build_score_counts_the_hits_of_the_worn_weapon import (
    CHAOTIC_SCYTHE, CLASSIC, GALLOWS_OF_EPHEDRYA, HITS, TILE, _AnIop, _minimal)
from chardata.util import get_scrolled_stats

KEPT = 3238


class _ASharedIop(_AnIop):

    def setUp(self):
        super().setUp()
        self.char.link_shared = True
        set_stats(self.char, _minimal(GALLOWS_OF_EPHEDRYA).stats)
        self.char.save()

    def found(self):
        """A set as a search returns it, on the points and scrolls of the build."""
        minimal = _minimal(GALLOWS_OF_EPHEDRYA)
        minimal.input['base_stats_by_attr'].update(get_scrolled_stats(self.char))
        return minimal

    def keep_hits(self, hits=KEPT):
        minimal = self.found()
        with mock.patch(HITS, return_value=float(hits)):
            store_weapon_hits(self.char, minimal)
        caches['best_turn'].clear()
        self.char.minimal_solution = pickle.dumps(minimal)
        self.char.save()
        return minimal

    def view(self, guest=True):
        """(how many times the hits were read, the score shown, its weapon hits line in each design)."""
        with mock.patch(HITS, return_value=77.0) as read:
            if guest:
                response = Client().get(shared_build_path(self.char), HTTP_ACCEPT_LANGUAGE='en')
                self.assertEqual(200, response.status_code)
                page = response.content.decode('utf-8')
            else:
                response, page = self.page()
        return (read.call_count, response.context['build_score'],
                len(TILE.findall(page)), len(CLASSIC.findall(page)))

    def alone(self):
        return self.weights_alone(get_solution(self.char))


class AGuestReadsWhatTheSearchKeptTests(_ASharedIop):

    def test_the_guest_and_the_owner_see_the_kept_hits_without_a_reading(self):
        self.keep_hits()
        for guest in (True, False):
            with self.subTest(guest=guest):
                self.assertEqual((0, self.alone() + KEPT, 1, 1), self.view(guest))

    def test_the_kept_hits_are_the_ones_a_view_would_read(self):
        minimal = self.found()
        store_weapon_hits(self.char, minimal)
        self.char.minimal_solution = pickle.dumps(minimal)
        caches['best_turn'].clear()
        solution = get_solution(self.char)
        solution.weapon_hits = None
        read = solution_scores.project_build_score(self.char, solution)
        self.assertGreater(read.weapon_hits, 0)
        self.assertEqual(read.weapon_hits, minimal.weapon_hits[-1])

    def test_a_set_stored_before_shows_a_guest_the_weights_alone_even_once_the_owner_saw_the_hits(self):
        stored = bytes(self.char.minimal_solution)
        self.assertEqual((0, self.alone(), 0, 0), self.view())
        self.assertEqual((1, self.alone() + 77, 1, 1), self.view(guest=False))
        self.assertEqual((0, self.alone(), 0, 0), self.view())
        self.char.refresh_from_db()
        self.assertEqual(stored, bytes(self.char.minimal_solution))

    def test_hits_kept_under_other_settings_are_not_shown(self):
        def options(**values):
            self.char.options = pickle.dumps(dict(values, priority='damage'))

        def wear():
            minimal = read_char_blob(self.char.minimal_solution, None, 'minimal_solution', self.char)
            minimal.item_per_slot = {'weapon': CHAOTIC_SCYTHE}
            self.char.minimal_solution = pickle.dumps(minimal)

        changes = {
            'weights': lambda: set_stats_weights(self.char, dict(get_stats_weights(self.char), str=11)),
            'weapon': wear,
            'reach': lambda: options(turn_reach='melee'),
            'forge': lambda: setattr(self.char, 'weapon_forge', 'fire'),
        }
        before = {name: getattr(self.char, name) for name in ('stats_weight', 'options', 'weapon_forge')}
        for name, change in changes.items():
            with self.subTest(change=name):
                for field, value in before.items():
                    setattr(self.char, field, value)
                self.keep_hits()
                change()
                self.char.save()
                self.assertEqual((0, self.alone(), 0, 0), self.view())
                self.assertEqual(1, self.view(guest=False)[0])

    def test_after_a_data_update_the_guest_keeps_them_and_the_owner_reads_again(self):
        self.keep_hits()
        with mock.patch.object(solution_scores, 'current_data_version', return_value='9.9.9'):
            self.assertEqual((0, self.alone() + KEPT, 1, 1), self.view())
            self.assertEqual((1, self.alone() + 77, 1, 1), self.view(guest=False))

    def test_a_ticked_box_hides_the_kept_hits_and_keeps_none(self):
        self.keep_hits()
        set_setup_choices(self.char, {'priority': 'damage', WEIGHTS_ONLY_OPTION: True})
        self.char.save()
        self.assertEqual((0, self.alone(), 0, 0), self.view())
        self.assertFalse(hasattr(self.keep_hits(), 'weapon_hits'))

    def test_a_reading_that_fails_keeps_nothing_and_stops_no_search(self):
        minimal = _minimal(GALLOWS_OF_EPHEDRYA)
        with mock.patch(HITS, side_effect=ValueError('unreadable')), \
                self.assertLogs('chardata.solution_scores', 'ERROR'):
            store_weapon_hits(self.char, minimal)
        self.assertFalse(hasattr(minimal, 'weapon_hits'))

    def test_the_stored_set_names_no_class_an_older_release_lacks(self):
        def names(minimal):
            return {argument for opcode, argument, _at in pickletools.genops(pickle.dumps(minimal, 0))
                    if opcode.name == 'GLOBAL'}

        kept = self.keep_hits()
        self.assertEqual(KEPT, kept.weapon_hits[-1])
        self.assertEqual(names(self.found()), names(kept))


class EverySearchKeepsTheHitsOfItsSetTests(_FlowMixin, TestCase):

    def test_a_search_and_the_one_that_goes_on_keep_the_hits_of_the_set_they_store(self):
        char = self.build('damage')
        with mock.patch(HITS, return_value=12.0):
            self.solve(char, *[_outcome(self.hat, 1000.0, 1050.0)] * 4)
        self.assertEqual(12, self.minimal(char).weapon_hits[-1])
        caches['best_turn'].clear()
        with mock.patch(HITS, return_value=34.0):
            self.search_on(char, _outcome(self.other_hat, 1030.0, 1060.0, start=1000.0))
        self.assertEqual((self.other_hat, 34),
                         (self.minimal(char).item_per_slot['hat'], self.minimal(char).weapon_hits[-1]))
        self.search_on(char, _outcome(self.other_hat, 1030.0, proven=True, start=1030.0))
        self.assertIs(True, self.minimal(char).proven)
        self.assertEqual(34, self.minimal(char).weapon_hits[-1])
        self.assertEqual([False, False], [hasattr(offered[2], 'weapon_hits')
                                          for _input, offered, _create in self.memory.offered])


class AClosestSetKeepsItsHitsTests(_BuildMixin, TestCase):

    def kept(self, char):
        char.refresh_from_db()
        return read_char_blob(char.minimal_solution, None, 'minimal_solution', char).weapon_hits[-1]

    def test_the_closest_set_an_owner_keeps_has_its_hits(self):
        char = self.build()
        elastic = _ElasticModel(_Clock(), [(4, 'Optimal'), (3, 'Optimal')], [self.hat.id])
        _response, memory, _borrowed, _returned = self.solve_to_failure(char, elastic)
        with mock.patch(HITS, return_value=56.0), mock.patch('chardata.fashion_action.MEMORY', memory):
            self.client.post('/keepclosest/%d/' % char.pk)
        self.assertEqual(56, self.kept(char))

    def test_the_closest_set_meeting_every_minimum_has_its_hits(self):
        char = self.build()
        clock = _Clock()
        elastic = _ElasticModel(clock, [(4, 'Optimal'), (3, 'Optimal')], [self.hat.id], shortfall=0.0)
        with mock.patch(HITS, return_value=78.0):
            self.solve_to_failure(char, elastic, memory=_Memory(None),
                                  pooled=_PooledModel(clock, status='Not Solved'))
        self.assertEqual(78, self.kept(char))

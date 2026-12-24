# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Wakfu shares the solver queue with the Dofus games and never closes it to them."""

import tempfile
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone

from chardata import long_search, solver_slots
from chardata.models import Char, LongSearch

ANY_LANE, STANDARD_LANE = 0, 1
STANDARD, MAX = ('standard', 1), ('max', 4)


class WakfuSearchesLeaveRoomForTheOtherGamesTests(TestCase):
    def setUp(self):
        long_search.hold_lease('any', ANY_LANE)
        long_search.hold_lease('standard', STANDARD_LANE)
        self.made = 0

    def build(self, game):
        self.made += 1
        owner = User.objects.create_user('player%d' % self.made)
        return Char.objects.create(name='build', char_name='', char_class='Iop', level=200,
                                   owner=owner, game_version=game, link_shared=False,
                                   deleted=False, minimum_stats=b'', stats_weight=b'',
                                   options=b'', inclusions=b'', exclusions=b'',
                                   minimal_solution=b'', allow_points_distribution=True)

    def waiting(self, game, effort=STANDARD):
        """A queued search, each one later than the last."""
        char = self.build(game)
        now = timezone.now() + timedelta(milliseconds=self.made)
        return LongSearch.objects.create(char=char, level=effort[0], scale=effort[1],
                                         visitor='user:%d' % char.owner_id, created=now, seen=now)

    def asked(self, game, effort=STANDARD):
        """(job, why) of a new visitor asking for a search."""
        char = self.build(game)
        request = RequestFactory().post('/', REMOTE_ADDR='10.1.%d.%d' % divmod(self.made, 200))
        request.user = char.owner
        return long_search.queue(request, char, *effort)

    def games_run(self, lane, count):
        """The games of the next searches one lane runs, one after the other."""
        games = []
        for _turn in range(count):
            job = long_search.claim_next(lane)
            games.append(job.char.game_version)
            long_search._finish(job, LongSearch.FOUND)
        return games

    def test_a_queue_full_of_wakfu_searches_still_takes_a_dofus_one(self):
        cap = long_search.STANDARD_QUEUE_CAP
        answers = [self.asked('wakfu') for _index in range(cap)]
        taken = [job for job, _why in answers if job is not None]
        self.assertEqual(cap // long_search.WAKFU_PART, len(taken))
        self.assertEqual({'busy'}, {why for job, why in answers if job is None})
        self.assertIsNotNone(self.asked('dofus3')[0])

    def test_dofus_searches_alone_fill_the_whole_queue(self):
        cap = long_search.STANDARD_QUEUE_CAP
        taken = [self.asked('dofus3')[0] for _index in range(cap + 1)]
        self.assertEqual(cap, sum(job is not None for job in taken))
        self.assertIsNone(taken[-1])

    def test_wakfu_max_searches_leave_max_places_to_dofus(self):
        cap = long_search.QUEUE_CAP
        scales = [self.asked('wakfu', MAX)[0].scale for _index in range(cap)]
        self.assertEqual([4] * (cap // 2) + [1] * (cap - cap // 2), scales)
        self.assertEqual(4, self.asked('dofus3', MAX)[0].scale)

    def test_one_wakfu_search_runs_at_a_time_and_dofus_ones_use_the_other_lane(self):
        first = self.waiting('wakfu')
        second = self.waiting('wakfu')
        self.assertEqual(first.pk, long_search.claim_next(STANDARD_LANE).pk)
        self.assertIsNone(long_search.claim_next(ANY_LANE))
        dofus = self.waiting('dofus3')
        self.assertEqual(dofus.pk, long_search.claim_next(ANY_LANE).pk)
        long_search._finish(LongSearch.objects.get(pk=dofus.pk), LongSearch.FOUND)
        self.assertIsNone(long_search.claim_next(ANY_LANE))
        long_search._finish(LongSearch.objects.get(pk=first.pk), LongSearch.CHANGED)
        self.assertEqual(second.pk, long_search.claim_next(ANY_LANE).pk)

    def test_four_lanes_run_one_wakfu_search(self):
        with mock.patch.dict('os.environ', SEARCH_LANES='any,any,any,standard'):
            for lane in range(4):
                long_search.hold_lease('lane%d' % lane, lane)
            for _index in range(4):
                self.waiting('wakfu')
            running = [long_search.claim_next(lane) for lane in range(4)]
        self.assertEqual(1, sum(job is not None for job in running))

    def test_a_wakfu_search_is_not_started_by_a_lane_that_looked_too_early(self):
        jobs = [self.waiting('wakfu') for _index in range(2)]
        now = timezone.now()
        self.assertTrue(long_search._start(jobs[0], ANY_LANE, now))
        self.assertFalse(long_search._start(jobs[1], STANDARD_LANE, now))
        jobs[1].refresh_from_db()
        self.assertEqual((LongSearch.QUEUED, 0), (jobs[1].state, jobs[1].tries))

    def test_a_dead_lane_frees_the_wakfu_turn_once_its_search_stops_beating(self):
        held = self.waiting('wakfu')
        self.waiting('wakfu')
        long_search.claim_next(STANDARD_LANE)
        self.assertIsNone(long_search.claim_next(ANY_LANE))
        LongSearch.objects.filter(pk=held.pk).update(
            beat=timezone.now() - timedelta(seconds=long_search.DEAD_SECONDS + 1))
        again = long_search.claim_next(ANY_LANE)
        self.assertEqual((held.pk, 2), (again.pk, again.tries))
        self.assertEqual(1, LongSearch.objects.filter(state=LongSearch.RUNNING).count())

    def test_a_restarted_lane_runs_its_own_wakfu_search_again(self):
        held = self.waiting('wakfu')
        long_search.claim_next(STANDARD_LANE)
        self.assertEqual(held.pk, long_search.claim_next(STANDARD_LANE).pk)

    def test_a_waiting_wakfu_search_that_is_dropped_leaves_its_place(self):
        dropped = self.waiting('wakfu')
        LongSearch.objects.filter(pk=dropped.pk).update(
            seen=timezone.now() - timedelta(seconds=long_search.UNSEEN_SECONDS + 1))
        second = self.waiting('wakfu')
        self.assertEqual(second.pk, long_search.claim_next(ANY_LANE).pk)

    def test_the_solver_of_a_deleted_search_is_stopped(self):
        job = self.waiting('wakfu')
        job = long_search.claim_next(ANY_LANE)
        beat = long_search._Beat('any', job)
        with mock.patch.object(long_search, 'stop_solver') as stop:
            beat.tick()
            stop.assert_not_called()
            LongSearch.objects.filter(pk=job.pk).delete()
            beat.tick()
            stop.assert_called_once_with()

    def test_a_wakfu_max_search_is_not_passed_by_later_standard_ones(self):
        self.waiting('dofus3', MAX)
        first, longer, later = (self.waiting('wakfu', effort) for effort in (STANDARD, MAX, STANDARD))
        self.assertEqual('dofus3', long_search.claim_next(ANY_LANE).char.game_version)
        self.assertEqual(first.pk, long_search.claim_next(STANDARD_LANE).pk)
        long_search._finish(LongSearch.objects.get(pk=first.pk), LongSearch.FOUND)
        self.assertIsNone(long_search.claim_next(STANDARD_LANE))
        LongSearch.objects.filter(state=LongSearch.RUNNING).update(state=LongSearch.FOUND)
        self.assertEqual(longer.pk, long_search.claim_next(ANY_LANE).pk)
        self.assertIsNone(long_search.claim_next(STANDARD_LANE))
        long_search._finish(LongSearch.objects.get(pk=longer.pk), LongSearch.FOUND)
        self.assertEqual(later.pk, long_search.claim_next(STANDARD_LANE).pk)

    def test_a_wakfu_player_is_told_of_the_wakfu_searches_before_theirs(self):
        first, longer, mine = (self.waiting('wakfu', effort) for effort in (STANDARD, MAX, STANDARD))
        self.assertEqual([0, 1, 2], [long_search.ahead_of(job) for job in (first, longer, mine)])
        long_search.claim_next(STANDARD_LANE)
        self.assertEqual([1, 2], [long_search.ahead_of(job) for job in (longer, mine)])
        self.waiting('dofus3')
        long_search.claim_next(ANY_LANE)
        self.assertEqual([2, 3], [long_search.ahead_of(job) for job in (longer, mine)])

    def test_one_lane_takes_turns_between_wakfu_and_the_other_games(self):
        for _index in range(3):
            self.waiting('wakfu')
        for _index in range(2):
            self.waiting('dofus3')
        self.assertEqual(['wakfu', 'dofus3', 'wakfu', 'dofus3', 'wakfu'],
                         self.games_run(ANY_LANE, 5))

    def test_a_dofus_player_is_not_told_to_wait_for_the_wakfu_searches_that_let_it_pass(self):
        for _index in range(6):
            self.waiting('wakfu')
        long_search.claim_next(ANY_LANE)
        dofus = self.waiting('dofus3')
        self.assertEqual(0, long_search.ahead_of(dofus))
        self.assertEqual(dofus.pk, long_search.claim_next(STANDARD_LANE).pk)
        self.assertEqual(2, long_search.ahead_of(self.waiting('dofus3')))

    def test_a_max_search_is_not_given_to_the_standard_lane_by_the_turn(self):
        self.waiting('wakfu', MAX)
        self.waiting('dofus3', MAX)
        self.assertIsNone(long_search.claim_next(STANDARD_LANE))
        self.assertEqual('wakfu', long_search.claim_next(ANY_LANE).char.game_version)

    def test_searches_of_the_dofus_games_keep_the_order_they_came_in(self):
        jobs = [self.waiting(game) for game in ('retro', 'dofus3', 'touch')]
        running = [long_search.claim_next(lane) for lane in (ANY_LANE, STANDARD_LANE)]
        self.assertEqual([job.pk for job in jobs[:2]], [job.pk for job in running])
        long_search._finish(running[0], LongSearch.FOUND)
        self.assertEqual(jobs[2].pk, long_search.claim_next(ANY_LANE).pk)

    def test_solves_inside_requests_hold_one_wakfu_search_and_leave_the_other_slots(self):
        def turn(game):
            char = self.build(game)
            request = RequestFactory().post('/')
            request.user = char.owner
            return solver_slots.solver_turn(request, char)

        with tempfile.TemporaryDirectory() as folder, \
                override_settings(SOLVER_SLOTS=3, SOLVER_SLOT_DIR=folder):
            with turn('wakfu'):
                with self.assertRaises(solver_slots.SolverRefused):
                    turn('wakfu').__enter__()
                with turn('dofus3'), turn('retro'):
                    pass
            with turn('wakfu'):
                pass

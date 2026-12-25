# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Wakfu shares the solver queue with the Dofus games and never closes it to them."""

import random
import tempfile
import time
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone, translation
from django.utils.translation import gettext

from chardata import long_search, solver_slots
from chardata.fashion_action import GUARD_BUDGET_SECONDS
from chardata.models import Char, LongSearch, LongSearchLease
from chardata.search_extension import lane_is_calm

ANY_LANE, STANDARD_LANE = 0, 1
STANDARD, MAX = ('standard', 1), ('max', 4)


@override_settings(EXPERIMENTS={'WAKFU': True})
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

    def waiting(self, game, effort=STANDARD, kind=long_search.SOLVE, owner=None, later=0):
        """A queued search, each one later than the last."""
        char = self.build(game)
        if owner is not None:
            Char.objects.filter(pk=char.pk).update(owner=owner)
            char.owner = owner
        now = timezone.now() + timedelta(seconds=later, milliseconds=self.made)
        return LongSearch.objects.create(char=char, level=effort[0], scale=effort[1],
                                         visitor='user:%d' % char.owner_id, created=now, seen=now,
                                         kind=kind)

    def change(self, owner=None):
        return self.waiting('wakfu', kind=long_search.CHANGE, owner=owner)

    def ended(self, job, seconds=None):
        job.refresh_from_db()
        long_search._finish(job, LongSearch.FOUND)
        if seconds is not None:
            now = timezone.now()
            LongSearch.objects.filter(pk=job.pk).update(
                started=now - timedelta(seconds=seconds), finished=now)

    def asked(self, game, effort=STANDARD, kind=long_search.SOLVE):
        """(job, why) of a new visitor asking for a search."""
        char = self.build(game)
        request = RequestFactory().post('/', REMOTE_ADDR='10.1.%d.%d' % divmod(self.made, 200))
        request.user = char.owner
        return long_search.queue(request, char, *effort, kind)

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
        self.assertEqual(cap // long_search.WAKFU_PART - long_search.CHANGE_PLACES, len(taken))
        self.assertEqual({'busy'}, {why for job, why in answers if job is None})
        changes = [self.asked('wakfu', kind=long_search.CHANGE)[0]
                   for _index in range(long_search.CHANGE_PLACES + 1)]
        self.assertEqual(long_search.CHANGE_PLACES, sum(job is not None for job in changes))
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

    def test_a_piece_change_runs_beside_the_full_search_and_before_the_waiting_ones(self):
        first = self.waiting('wakfu')
        self.assertEqual(first.pk, long_search.claim_next(ANY_LANE).pk)
        fulls = [self.waiting('wakfu', effort) for effort in (MAX, STANDARD)]
        change, later = self.change(), self.change()
        self.assertEqual([0, 1], [long_search.ahead_of(job) for job in (change, later)])
        self.assertEqual(change.pk, long_search.claim_next(STANDARD_LANE).pk)
        self.assertEqual([1, 2], [long_search.ahead_of(job) for job in fulls])
        self.ended(change)
        self.assertEqual(later.pk, long_search.claim_next(STANDARD_LANE).pk)

    def test_one_piece_change_runs_at_a_time(self):
        jobs = [self.change() for _index in range(2)]
        now = timezone.now()
        self.assertEqual(jobs[0].pk, long_search.claim_next(ANY_LANE).pk)
        self.assertIsNone(long_search.claim_next(STANDARD_LANE))
        self.assertFalse(long_search._start(jobs[1], STANDARD_LANE, now))
        self.assertEqual(1, long_search.ahead_of(jobs[1]))
        full = self.waiting('wakfu')
        self.assertEqual(0, long_search.ahead_of(full))
        self.assertEqual(full.pk, long_search.claim_next(STANDARD_LANE).pk)

    def test_piece_changes_without_end_stop_neither_a_full_search_nor_the_other_games(self):
        for others, expected in (
                (0, ['change', 'solve', 'change', 'solve']),
                (3, ['change', 'dofus3', 'solve', 'dofus3', 'change', 'dofus3', 'solve'])):
            LongSearch.objects.all().delete()
            for _index in range(4):
                self.change()
            for _index in range(others):
                self.waiting('dofus3')
            for _index in range(2):
                self.waiting('wakfu', MAX)
            ran = []
            for _turn in expected:
                job = long_search.claim_next(ANY_LANE)
                ran.append('dofus3' if job.char.game_version == 'dofus3' else job.kind)
                self.ended(job)
            with self.subTest(others=others):
                self.assertEqual(expected, ran)

    def test_beside_a_full_wakfu_search_a_piece_change_lets_the_dofus_ones_pass(self):
        self.waiting('wakfu')
        long_search.claim_next(ANY_LANE)
        change, dofus = self.change(), self.waiting('dofus3')
        self.assertEqual(dofus.pk, long_search.claim_next(STANDARD_LANE).pk)
        self.ended(dofus)
        self.assertEqual(change.pk, long_search.claim_next(STANDARD_LANE).pk)

    def test_beside_a_piece_change_a_full_wakfu_search_lets_the_dofus_ones_pass(self):
        self.change()
        long_search.claim_next(ANY_LANE)
        full, dofus = self.waiting('wakfu'), self.waiting('dofus3')
        self.assertEqual(0, long_search.ahead_of(dofus))
        self.assertEqual(dofus.pk, long_search.claim_next(STANDARD_LANE).pk)
        self.ended(dofus)
        self.assertEqual(full.pk, long_search.claim_next(STANDARD_LANE).pk)

    def test_two_lanes_that_looked_together_leave_the_second_place_to_a_dofus_search(self):
        change, full, dofus = self.change(), self.waiting('wakfu'), self.waiting('dofus3')
        looked = [long_search.startable(lane) for lane in (ANY_LANE, STANDARD_LANE)]
        with mock.patch.object(long_search, 'startable', side_effect=looked):
            running = [long_search.claim_next(lane) for lane in (ANY_LANE, STANDARD_LANE)]
        self.assertEqual([change.pk, dofus.pk], [job.pk for job in running])
        self.ended(dofus)
        self.assertEqual(full.pk, long_search.claim_next(STANDARD_LANE).pk)

    def test_a_wakfu_search_lets_the_dofus_ones_pass_for_a_time_and_not_for_ever(self):
        for kind, beside, effort in ((long_search.SOLVE, long_search.CHANGE, MAX),
                                     (long_search.CHANGE, long_search.SOLVE, STANDARD)):
            LongSearch.objects.all().delete()
            held = self.waiting('wakfu', effort, kind)
            passed = 0
            for minute in range(1, 61):
                other = self.waiting('wakfu', kind=beside)
                self.assertTrue(long_search._start(other, STANDARD_LANE, timezone.now()))
                self.waiting('dofus3', effort, later=60 * minute)
                taken = long_search.claim_next(ANY_LANE)
                if taken.pk == held.pk:
                    break
                passed += 1
                self.ended(taken)
                self.ended(other)
            with self.subTest(kind=kind):
                self.assertEqual((held.pk, long_search.PASS_SECONDS // 60 - 1),
                                 (taken.pk, passed))

    def test_the_page_counts_the_dofus_searches_that_pass_a_piece_change(self):
        self.waiting('wakfu')
        long_search.claim_next(ANY_LANE)
        change, dofus = self.change(), self.waiting('dofus3')
        self.assertEqual([1, 0], [long_search.ahead_of(job) for job in (change, dofus)])
        long_search.claim_next(STANDARD_LANE)
        self.waiting('dofus3')
        self.assertEqual(3, long_search.ahead_of(change))

    def test_the_page_counts_one_dofus_search_before_the_next_full_wakfu_one(self):
        running, held = self.waiting('wakfu', MAX), self.waiting('wakfu', MAX)
        self.assertEqual(running.pk, long_search.claim_next(ANY_LANE).pk)
        for minute in range(1, 5):
            self.waiting('dofus3', MAX, later=60 * minute)
        self.assertEqual(2, long_search.ahead_of(held))

    def started(self, running):
        """The queued searches in the order the lanes really start them, each lasting its usual time."""
        def end(job):
            return job.started + timedelta(seconds=long_search.USUAL_CHANGE_SECONDS if (
                job.kind == long_search.CHANGE) else long_search.USUAL_SECONDS * job.scale)

        order, busy, now = [], {job.lane: job for job in running}, timezone.now()
        with mock.patch.object(long_search, 'timezone', mock.Mock(now=lambda: now)):
            while LongSearch.objects.filter(state=LongSearch.QUEUED).exists():
                LongSearchLease.objects.update(beat=now)
                LongSearch.objects.update(beat=now, seen=now)
                for lane in {ANY_LANE, STANDARD_LANE} - set(busy):
                    job = long_search.claim_next(lane)
                    if job is not None:
                        busy[lane] = job
                        order.append(job)
                now = min(end(job) for job in busy.values())
                for lane in [lane for lane, job in busy.items() if end(job) == now]:
                    long_search._finish(busy.pop(lane), LongSearch.FOUND)
        return order

    def test_the_page_counts_the_searches_that_really_start_first(self):
        chance = random.Random(11)
        said = set()
        for _round in range(40):
            LongSearch.objects.all().delete()
            running = []
            for _index in range(chance.randint(3, 8)):
                kind = chance.choice((long_search.SOLVE, long_search.CHANGE))
                self.waiting(chance.choice(('wakfu', 'dofus3')) if kind == long_search.SOLVE
                             else 'wakfu', chance.choice((STANDARD, MAX))
                             if kind == long_search.SOLVE else STANDARD, kind,
                             later=chance.choice((0, 60, 900)))
                if len(running) < 2:
                    running.append(long_search.claim_next(len(running)))
                    running = [job for job in running if job is not None]
            counted = {job.pk: long_search.ahead_of(job)
                       for job in LongSearch.objects.filter(state=LongSearch.QUEUED)}
            games = dict(LongSearch.objects.values_list('pk', 'char__game_version'))
            if len(running) < 2:
                continue
            order = self.started(running)
            for place, mine in enumerate(order):
                wakfu = games[mine.pk] == 'wakfu'
                full = mine.kind != long_search.CHANGE
                fulls = [job for job in running
                         if games[job.pk] == 'wakfu' and job.kind != long_search.CHANGE]
                real = 0
                for job in running + order[:place]:
                    if wakfu and games[job.pk] == 'wakfu':
                        real += (job.kind != long_search.CHANGE) == full
                    elif job in running:
                        real += job.lane in long_search.lanes_for(mine.scale)
                    else:
                        real += job.scale <= 1 or mine.scale > 1
                if wakfu and any(games[job.pk] == 'wakfu' and (
                        job.kind != long_search.CHANGE) != full
                        and job.lane in long_search.lanes_for(mine.scale)
                        and not (full and fulls) for job in running):
                    real += 1
                self.assertEqual(real, counted[mine.pk])
                said.add(real)
        self.assertLess(4, len(said))

    def test_the_page_does_not_count_a_piece_change_that_waits_for_its_own_player(self):
        full = self.waiting('wakfu')
        long_search.claim_next(ANY_LANE)
        held, change, later = self.change(full.char.owner), self.change(), self.change()
        self.assertEqual([3, 0, 1], [long_search.ahead_of(job) for job in (held, change, later)])

    def test_the_page_says_a_search_is_next_only_when_a_free_lane_starts_it(self):
        chance = random.Random(24)
        checked = set()
        player = self.build('wakfu').owner
        for _round in range(100):
            LongSearch.objects.all().delete()
            for _index in range(chance.randint(1, 7)):
                game = chance.choice(('wakfu', 'wakfu', 'dofus3'))
                effort = chance.choice((STANDARD, STANDARD, MAX))
                change = game == 'wakfu' and effort == STANDARD and chance.random() < .5
                self.waiting(game, effort, long_search.CHANGE if change else long_search.SOLVE,
                             chance.choice((None, None, player)), chance.choice((0, 60, 3600)))
                lane = chance.choice((ANY_LANE, STANDARD_LANE))
                if (chance.random() < .5 and not LongSearch.objects.filter(
                        lane=lane, state=LongSearch.RUNNING).exists()):
                    job = long_search.claim_next(lane)
                    if job is not None and chance.random() < .4:
                        self.ended(job)
            busy = LongSearch.objects.filter(state=LongSearch.RUNNING).values_list('lane',
                                                                                   flat=True)
            following = {job.pk for lane in {ANY_LANE, STANDARD_LANE} - set(busy)
                         for job in long_search.startable(lane)[:1]}
            for job in LongSearch.objects.filter(state=LongSearch.QUEUED):
                self.assertEqual(job.pk in following, long_search.ahead_of(job) == 0)
                checked.add(job.pk in following)
        self.assertEqual({True, False}, checked)

    def test_a_player_has_one_wakfu_search_running(self):
        full = self.waiting('wakfu')
        long_search.claim_next(ANY_LANE)
        mine, other = self.change(full.char.owner), self.change()
        self.assertFalse(long_search._start(mine, STANDARD_LANE, timezone.now()))
        self.assertEqual(2, long_search.ahead_of(mine))
        self.assertEqual(other.pk, long_search.claim_next(STANDARD_LANE).pk)
        self.ended(other)
        self.assertIsNone(long_search.claim_next(STANDARD_LANE))
        self.ended(full)
        self.assertEqual(mine.pk, long_search.claim_next(STANDARD_LANE).pk)
        self.waiting('wakfu', owner=mine.char.owner)
        self.assertIsNone(long_search.claim_next(ANY_LANE))

    def test_a_player_who_signed_in_since_has_one_wakfu_search_running(self):
        full = self.waiting('wakfu')
        change = self.change(full.char.owner)
        LongSearch.objects.filter(pk=full.pk).update(visitor='session:before')
        for first, second in ((full, change), (change, full)):
            LongSearch.objects.update(state=LongSearch.QUEUED)
            for job in (first, second):
                job.refresh_from_db()
            with self.subTest(first=first.kind):
                self.assertTrue(long_search._start(first, ANY_LANE, timezone.now()))
                self.assertFalse(long_search._start(second, STANDARD_LANE, timezone.now()))
                self.assertEqual([], long_search.startable(STANDARD_LANE))
                self.assertEqual(1, long_search.ahead_of(second))
        other = self.waiting('wakfu')
        LongSearch.objects.filter(pk=full.pk).delete()
        self.assertEqual([other.pk], [job.pk for job in long_search.startable(STANDARD_LANE)])

    def test_the_piece_changes_of_a_player_do_not_hold_back_their_full_search_for_ever(self):
        full = self.waiting('wakfu', MAX)
        ran = []
        for minute in range(0, 31, 2):
            LongSearch.objects.filter(pk=full.pk).update(
                created=timezone.now() - timedelta(minutes=minute))
            self.change(full.char.owner)
            self.waiting('dofus3', MAX)
            change = long_search.claim_next(STANDARD_LANE)
            ran.append(long_search.claim_next(ANY_LANE).pk)
            if ran[-1] == full.pk:
                break
            self.assertEqual(long_search.CHANGE, change.kind)
            for job in LongSearch.objects.filter(state=LongSearch.RUNNING):
                self.ended(job)
        self.assertEqual((full.pk, long_search.PASS_SECONDS // 120 + 1), (ran[-1], len(ran)))
        self.assertIsNone(change)

    def test_two_guests_are_two_players(self):
        jobs = [self.waiting('wakfu'), self.change()]
        for job in jobs:
            Char.objects.filter(pk=job.char_id).update(owner=None)
            LongSearch.objects.filter(pk=job.pk).update(visitor='session:%d' % job.pk)
        self.assertEqual({job.pk for job in jobs},
                         {long_search.claim_next(lane).pk for lane in (ANY_LANE, STANDARD_LANE)})

    def test_only_a_wakfu_search_the_lane_could_start_takes_the_extra_time_of_a_dofus_one(self):
        def calm():
            return [lane_is_calm(lane) for lane in (ANY_LANE, STANDARD_LANE)]

        full = self.waiting('wakfu')
        self.assertEqual([False, False], calm())
        long_search._start(full, ANY_LANE, timezone.now())
        self.waiting('dofus3')
        long_search.claim_next(STANDARD_LANE)
        self.waiting('wakfu')
        self.change(full.char.owner)
        self.assertEqual([True, True], calm())
        change = self.change()
        self.assertEqual([False, False], calm())
        LongSearch.objects.filter(pk=change.pk).delete()
        self.waiting('wakfu', MAX)
        self.waiting('dofus3', MAX)
        self.assertEqual([False, True], calm())
        self.waiting('dofus3')
        self.assertEqual([False, False], calm())

    def test_a_standard_wakfu_search_is_shorter_only_while_another_full_one_waits(self):
        def ran(job):
            with mock.patch('chardata.wakfu_solution_view.solve') as solve:
                long_search._solve(job, mock.Mock(), job.char, {}, None, None)
            now = solve.call_args.args[2] - time.monotonic()
            return solve.call_args.kwargs['scale'], round(now / GUARD_BUDGET_SECONDS)

        self.waiting('wakfu')
        job, longer = long_search.claim_next(ANY_LANE), self.waiting('wakfu', MAX)
        LongSearch.objects.filter(pk=longer.pk).update(state=LongSearch.RUNNING)
        self.waiting('dofus3')
        self.change()
        self.assertEqual((1, 1), ran(job))
        self.waiting('wakfu')
        self.assertEqual((long_search.SHARED_SCALE, 1), ran(job))
        self.assertEqual((4, 4), ran(longer))

    def test_the_wait_of_a_full_search_follows_the_pace_of_the_last_ones(self):
        def wait(job):
            return long_search.state_of(job, 95).get('wait')

        for _index in range(long_search.PACE_LEAST):
            self.assertIsNone(wait(self.waiting('wakfu')))
            self.ended(long_search.claim_next(ANY_LANE), seconds=60)
            LongSearch.objects.filter(state=LongSearch.QUEUED).delete()
        change = self.change()
        self.assertEqual(change.pk, long_search.claim_next(ANY_LANE).pk)
        self.ended(change, seconds=2)
        change.refresh_from_db()
        self.assertEqual(LongSearch.FOUND, change.state)
        first, longer, last = (self.waiting('wakfu', effort) for effort in (STANDARD, MAX, STANDARD))
        change, dofus = self.change(), self.waiting('dofus3')
        self.assertEqual([0, 60, 300, None, None],
                         [wait(job) for job in (first, longer, last, change, dofus)])
        long_search._start(first, ANY_LANE, timezone.now() - timedelta(seconds=20))
        self.assertIsNone(wait(first))
        self.assertAlmostEqual(40, wait(longer), delta=2)
        LongSearch.objects.filter(pk=first.pk).update(started=timezone.now() - timedelta(seconds=80))
        self.assertEqual(240, wait(last))

    def test_the_wait_follows_the_order_of_the_queue_and_not_the_one_of_the_rows(self):
        for _index in range(long_search.PACE_LEAST):
            self.waiting('wakfu')
            self.ended(long_search.claim_next(ANY_LANE), seconds=60)
        now = timezone.now()
        running = self.waiting('wakfu')
        long_search._start(running, ANY_LANE, now - timedelta(seconds=30))
        later, earlier = self.waiting('wakfu', later=2), self.waiting('wakfu', MAX, later=1)
        self.assertLess(later.pk, earlier.pk)
        self.assertEqual([30, 270], [long_search.wakfu_wait(job, now) for job in (earlier, later)])

    def test_the_wait_is_translated(self):
        for language in ('de', 'es', 'fr', 'pt'):
            with self.subTest(language=language), translation.override(language):
                self.assertNotEqual('Wait: about %%(minutes)s min.',
                                    gettext('Wait: about %%(minutes)s min.'))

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

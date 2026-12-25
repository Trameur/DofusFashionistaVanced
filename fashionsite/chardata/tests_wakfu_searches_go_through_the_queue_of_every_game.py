# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A Wakfu search never solves in the request while a worker lives, and follows the effort level."""

import contextlib
import copy
import dataclasses
import re
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from chardata import (fashion_action, long_search, solver_slots, wakfu_build_options,
                      wakfu_search, wakfu_solution)
from chardata.anon_projects import SESSION_KEY
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char, LongSearch, LongSearchLease
from chardata.search_effort import EFFORT_LEVELS, EFFORT_STORAGE_KEY
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution import CLOSEST, EDITED, MEMORY
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution, pieces
from fashionistapulp import lpproblem, wakfu_solve, wakfu_value
from fashionistapulp.fashionista_config import get_fashionista_path
from fashionistapulp.wakfu_model import INFEASIBLE, TIME_LIMIT

ANY_LANE, STANDARD_LANE = 0, 1

SHORTER_WAIT = 'a Standard search runs instead'
SHORTER_RESULT = 'This result comes from a Standard search'


class _QueueCase(ResultPageCase):
    def setUp(self):
        super().setUp()
        long_search.hold_lease('any', ANY_LANE)
        long_search.hold_lease('standard', STANDARD_LANE)

    @contextlib.contextmanager
    def solver(self, found=None, reason=TIME_LIMIT, during=None):
        """solve_build finds the solution, or nothing for `reason`; yields its mock."""
        def solve(*_args, **_asked):
            if during is not None:
                during()
            return SimpleNamespace(worn=None if found is None else {'HEAD': 1},
                                   reason=reason, seconds=1, model=SimpleNamespace(damage_floor=None))

        def stored(_structure, _level, _choices, key, _result, _damage, origin):
            made = copy.copy(found)
            made.key, made.origin = key, origin
            return made

        with mock.patch.object(wakfu_solve, 'solve_build', side_effect=solve) as run, \
                mock.patch.object(wakfu_solution, 'from_result', side_effect=stored):
            yield run

    def job(self):
        return LongSearch.objects.filter(char=self.char).latest('id')

    def queued(self, response, kind, **args):
        job = self.job()
        self.assertEqual(self.path('longsearch')[:-1] + '/wait/' + (
            '?search=%d' % job.pk if kind == long_search.CHANGE else ''), response['Location'])
        self.assertEqual((kind, LongSearch.QUEUED), (job.kind, job.state))
        held = long_search.job_args(job)
        self.assertEqual(args, {name: held.get(name) for name in args})
        return job

    def work(self, job, lane=STANDARD_LANE):
        held = long_search.claim_next(lane)
        self.assertEqual(job.pk, held.pk)
        long_search.run(held)
        job.refresh_from_db()
        return job

    def landed(self):
        return self.client.get('/wakfu/longsearch/%d/result/' % self.char.pk)['Location']

    def ask_for(self, minimums):
        wakfu_build_options.store(self.char, dataclasses.replace(self.choices(),
                                                                 minimums=minimums))

    def better(self, **facts):
        return make_solution(self.char, **{'value': 20.0, **facts})


class WakfuSearchesGoThroughTheQueueTests(_QueueCase):
    def test_every_action_that_solves_is_queued_and_none_solves_in_the_request(self):
        for name, values, kind, args in (
                ('fashion', None, long_search.SOLVE, {'seed': None}),
                ('searchagain', {}, long_search.SOLVE, {'seed': 1}),
                ('continuesearch', {}, long_search.CONTINUE, {}),
                ('closestset', {}, long_search.CLOSEST, {}),
                ('exchange', {'slot': 'HEAD', 'item_id': pieces()['HEAD']}, long_search.CHANGE,
                 {'slot': 'HEAD', 'item': pieces()['HEAD']}),
                ('remove', {'slot': 'HEAD'}, long_search.CHANGE, {'slot': 'HEAD', 'item': None})):
            set_minimal_solution(self.char, make_solution(self.char, settled=False))
            with self.subTest(name=name), self.solver(self.better()) as run:
                response = (self.client.get(self.path(name)) if values is None
                            else self.client.post(self.path(name), values))
                self.queued(response, kind, **args)
                run.assert_not_called()
            LongSearch.objects.all().delete()

    def test_the_worker_stores_the_set_and_the_visitor_lands_on_it(self):
        job = self.queued(self.client.get(self.path('fashion')), long_search.SOLVE)
        with self.solver(self.better()) as run:
            self.work(job)
        self.assertEqual(1, run.call_count)
        self.assertEqual(LongSearch.FOUND, job.state)
        self.assertEqual(self.path('solution'), self.landed())
        self.assertEqual(20.0, self.held().value)

    def test_a_remembered_set_lands_without_the_queue(self):
        MEMORY.keep_better(self.stored.key, self.stored)
        with self.solver(self.better()) as run:
            response = self.client.get(self.path('fashion'))
        self.assertEqual(self.path('solution'), response['Location'])
        run.assert_not_called()
        self.assertFalse(LongSearch.objects.exists())

    def test_the_wait_page_is_a_wakfu_page_and_polls_the_wakfu_routes(self):
        self.client.get(self.path('fashion'))
        text = self.text('/wakfu/longsearch/%d/wait/' % self.char.pk)
        for name in ('state', 'result'):
            self.assertIn('/wakfu/longsearch/%d/%s/' % (self.char.pk, name), text)
        self.assertIn('wakfu-notice', text)
        self.assertIn('data-budget="%d"' % fashion_action.GUARD_BUDGET_SECONDS, text)
        state = self.client.get('/wakfu/longsearch/%d/state/' % self.char.pk).json()
        self.assertEqual('queued', state['state'])

    def test_a_note_of_the_worker_reaches_the_result_page(self):
        set_minimal_solution(self.char, make_solution(self.char, settled=False))
        for value, note in ((5.0, 'no_better'), (20.0, 'better')):
            with self.subTest(note=note), self.solver(self.better(value=value)):
                self.work(self.queued(self.client.post(self.path('continuesearch')),
                                      long_search.CONTINUE))
                self.assertEqual(self.path('solution') + '?done=' + note, self.landed())
        self.assertEqual(20.0, self.held().value)

    def test_a_changed_piece_is_stored_by_the_worker(self):
        with self.solver(self.better(value=3.0)) as run:
            self.work(self.queued(self.client.post(self.path('remove'), {'slot': 'HEAD'}),
                                  long_search.CHANGE))
        self.assertNotIn('HEAD', [place for _item, place in run.call_args.kwargs['locked']])
        self.assertEqual(self.path('solution') + '?done=removed&slot=HEAD#slot-HEAD', self.landed())
        self.assertEqual((3.0, EDITED), (self.held().value, self.held().origin))

    def test_a_failed_change_offers_no_retry_without_its_piece(self):
        self.client.post(self.path('remove'), {'slot': 'HEAD'})
        LongSearch.objects.update(state=LongSearch.FAILED)
        text = self.text('/wakfu/longsearch/%d/wait/' % self.char.pk)
        self.assertIn('data-state="failed"', text)
        self.assertNotIn('name="level"', text)

    def test_a_failure_of_the_worker_is_explained_to_the_visitor(self):
        job = self.queued(self.client.get(self.path('fashion')), long_search.SOLVE)
        with self.solver(reason=INFEASIBLE):
            self.work(job)
        self.assertEqual(LongSearch.NO_SET, job.state)
        self.assertEqual(self.path('infeasible'), self.landed())
        self.assertIn('No set keeps all your choices', self.text(self.path('infeasible')))

    def test_a_failure_the_visitor_left_before_its_end_is_explained_when_they_come_back(self):
        self.ask_for({'ap': 30})
        job = self.queued(self.client.get(self.path('fashion')), long_search.SOLVE)
        with self.solver(reason=INFEASIBLE):
            self.work(job)
        self.assertEqual(LongSearch.NO_SET, job.state)
        self.assertNotIn('wakfu_no_set', self.client.session)
        page = self.text(self.path('infeasible'))
        self.assertIn('No set keeps all your choices', page)
        self.assertIn('30', page)

    def test_a_build_with_a_set_says_its_last_search_failed_until_the_choices_change(self):
        said = 'The last search with your current choices found no set.'
        self.ask_for({'ap': 30})
        self.assertNotIn(said, self.text())
        job = self.queued(self.client.get(self.path('fashion')), long_search.SOLVE)
        with self.solver(reason=INFEASIBLE):
            self.work(job)
        page = self.text()
        self.assertIn(said, page)
        self.assertIn(self.path('infeasible'), page)
        self.ask_for({'ap': 9})
        self.assertNotIn(said, self.text())

    def test_a_failure_is_forgotten_once_a_later_search_finds_a_set(self):
        self.ask_for({'ap': 30})
        for found, state in ((None, LongSearch.NO_SET), (self.better(), LongSearch.FOUND)):
            job = self.queued(self.client.get(self.path('fashion')), long_search.SOLVE)
            with self.solver(found, reason=INFEASIBLE):
                self.work(job)
            self.assertEqual(state, job.state)
        self.assertRedirects(self.client.get(self.path('infeasible')), self.path('solution'))

    def test_a_closest_set_not_found_says_why_and_one_found_is_shown(self):
        self.ask_for({'ap': 30})
        session = self.client.session
        session['wakfu_no_set'] = {str(self.char.pk): {
            'cause': wakfu_search.INFEASIBLE, 'key': wakfu_search.key_now(self.char)}}
        session.save()
        for found, ending in ((None, '?closest=time'), (self.better(origin=CLOSEST), '')):
            with self.subTest(ending=ending), self.solver(found), mock.patch.object(
                    wakfu_search.wakfu_closest, 'nearest_minimums', return_value=({}, None)):
                self.work(self.queued(self.client.post(self.path('closestset')),
                                      long_search.CLOSEST))
                self.assertEqual(self.path('infeasible') + ending, self.landed())
        self.assertIn('The closest set found', self.text(self.path('infeasible')))
        with self.solver(self.better()) as run:
            again = self.client.post(self.path('closestset'))
        self.assertEqual(self.path('infeasible'), again['Location'])
        run.assert_not_called()

    def test_a_result_is_dropped_when_the_build_changed_meanwhile(self):
        newer = self.better(value=99.0)

        for name, values, act in (
                ('fashion', None, lambda: self.ask_for({'ap': 12})),
                ('remove', {'slot': 'HEAD'}, lambda: set_minimal_solution(self.char, newer))):
            with self.subTest(name=name), self.solver(self.better(value=1.0), during=act):
                response = (self.client.get(self.path(name)) if values is None
                            else self.client.post(self.path(name), values))
                self.assertIn('/wait/', response['Location'])
                self.assertEqual(LongSearch.CHANGED, self.work(self.job()).state)
                self.assertNotEqual(1.0, self.held().value)

    def test_a_max_search_runs_four_times_as_long_and_a_shorter_answer_does_not_stand_for_it(self):
        MEMORY.keep_better(self.stored.key, make_solution(self.char, settled=False))
        self.client.cookies[EFFORT_STORAGE_KEY] = 'max'
        page = self.text(self.path('fashion'))
        start = '/wakfu/longsearch/%d/start/' % self.char.pk
        self.assertIn('action="%s"' % start, page)
        job = self.queued(self.client.post(start, {'level': 'max'}), long_search.SOLVE)
        self.assertEqual(4, job.scale)
        limits = []
        with self.solver(self.better(value=1.0),
                         during=lambda: limits.append(lpproblem.SOLVER.timeLimit)) as run:
            self.work(job, ANY_LANE)
        self.assertEqual([4 * lpproblem.TIME_LIMIT_SECONDS], limits)
        self.assertAlmostEqual(4 * wakfu_search.SEARCH_SECONDS,
                               run.call_args_list[0].kwargs['seconds'], delta=5)
        self.assertEqual((10.0, 4), (self.held().value, MEMORY.get(self.stored.key).scale))
        with self.solver(self.better()) as run:
            again = self.client.get(self.path('fashion'))
        self.assertEqual(self.path('solution'), again['Location'])
        run.assert_not_called()

    def ask_for_max(self):
        self.client.cookies[EFFORT_STORAGE_KEY] = 'max'
        return self.client.post('/wakfu/longsearch/%d/start/' % self.char.pk, {'level': 'max'})

    def test_a_max_search_run_as_standard_says_so_while_it_runs_and_on_its_result(self):
        for settled in (False, True):
            with self.subTest(settled=settled), \
                    mock.patch.object(long_search, 'DAILY_PER_VISITOR', 0):
                self.ask_for({'hp': 100 + settled})
                job = self.queued(self.ask_for_max(), long_search.SOLVE, shorter=True)
                self.assertEqual(1, job.scale)
                self.assertIn(SHORTER_WAIT, self.text('/wakfu/longsearch/%d/wait/' % self.char.pk))
                with self.solver(self.better(settled=settled)):
                    self.work(job)
                self.assertEqual(not settled, SHORTER_RESULT in self.text(self.landed()))

    def test_a_max_search_without_a_worker_says_that_a_standard_one_answered(self):
        LongSearchLease.objects.all().delete()
        with self.solver(self.better(settled=False)):
            answer = self.ask_for_max()
        self.assertFalse(LongSearch.objects.exists())
        self.assertIn(SHORTER_RESULT, self.text(answer['Location']))

    def test_a_max_search_run_as_standard_that_finds_nothing_says_so(self):
        with mock.patch.object(long_search, 'DAILY_PER_VISITOR', 0), self.solver():
            self.work(self.queued(self.ask_for_max(), long_search.SOLVE))
        self.assertIn(SHORTER_RESULT, self.text(self.landed()))

    def test_a_search_that_runs_as_asked_says_nothing_of_a_shorter_one(self):
        self.client.get(self.path('fashion'))
        self.assertNotIn(SHORTER_WAIT, self.text('/wakfu/longsearch/%d/wait/' % self.char.pk))
        with self.solver(self.better(settled=False)):
            self.work(self.job())
        self.assertNotIn(SHORTER_RESULT, self.text(self.landed()))

    def test_a_finished_search_answers_every_level(self):
        MEMORY.keep_better(self.stored.key, self.stored)
        for level in EFFORT_LEVELS:
            self.client.cookies[EFFORT_STORAGE_KEY] = level.key
            with self.subTest(level=level.key):
                self.assertEqual(self.path('solution'),
                                 self.client.get(self.path('fashion'))['Location'])

    def test_the_setup_form_offers_the_levels_with_the_wakfu_times(self):
        text = self.text('/wakfu/setup/')
        self.assertEqual([level.key for level in EFFORT_LEVELS],
                         re.findall(r'setup-power-step[^>]*data-power="?(\w+)', text))
        self.assertIn('up to %d s' % fashion_action.GUARD_BUDGET_SECONDS, text)
        self.assertIn('search_effort', text)

    def test_a_guest_who_signs_in_while_a_search_waits_runs_one_at_a_time(self):
        visitor = self.client_class()
        guest = make_char(None)
        session = visitor.session
        session[SESSION_KEY] = {'wakfu': guest.pk}
        session.save()
        visitor.get(self.path('fashion', guest))
        visitor.force_login(self.owner)
        visitor.post('/saveprojecttouser/')
        guest.refresh_from_db()
        self.assertEqual(self.owner, guest.owner)
        visitor.post(self.path('remove'), {'slot': 'HEAD'})
        self.assertEqual(2, LongSearch.objects.values('visitor').distinct().count())
        running = [long_search.claim_next(lane) for lane in (ANY_LANE, STANDARD_LANE)]
        self.assertEqual([self.char.pk, None], [job and job.char_id for job in running])
        long_search._finish(running[0], LongSearch.FOUND)
        self.assertEqual(guest.pk, long_search.claim_next(STANDARD_LANE).char_id)

    def test_a_visitor_over_the_hourly_ceiling_is_refused_before_the_queue(self):
        with mock.patch.object(solver_slots, 'SOLVES_PER_CLIENT', 1):
            self.client.get(self.path('fashion'))
            LongSearch.objects.all().delete()
            self.assertEqual(429, self.client.post(self.path('remove'),
                                                   {'slot': 'HEAD'}).status_code)

    def test_a_copy_of_a_shared_build_opens_in_its_game(self):
        dofus = Char.objects.get(pk=self.char.pk)
        dofus.pk, dofus.game_version = None, 'dofus3'
        dofus.save()
        Char.objects.filter(pk__in=(self.char.pk, dofus.pk)).update(link_shared=True)
        for char, opened in ((self.char, '/wakfu/loadproject/%d/'), (dofus, '/loadproject/%d/')):
            with self.subTest(opened=opened):
                copied = self.client.post(
                    '/duplicatesomeonesproject/%s/' % encode_char_id(char.pk))
                copy = Char.objects.latest('pk')
                self.assertNotIn(copy.pk, (self.char.pk, dofus.pk))
                self.assertEqual(char.game_version, copy.game_version)
                self.assertEqual(opened % copy.pk, copied['Location'])


class TheWakfuSolverLimitTests(SimpleTestCase):
    def test_a_longer_search_gives_each_wakfu_solve_more_than_the_usual_limit(self):
        usual = lpproblem.TIME_LIMIT_SECONDS
        for scale, expected in ((1, usual), (4, 4 * usual)):
            with self.subTest(scale=scale), fashion_action.longer_search(scale), \
                    wakfu_value.solver_time_limit(fashion_action.deadline_in(10000)) as limit:
                self.assertEqual(expected, limit)

    def test_nginx_limits_the_solves_of_every_game_and_the_piece_changes_of_wakfu_only(self):
        with open('%s/docker/nginx.conf' % get_fashionista_path(), encoding='utf-8') as config:
            rules = [line.split('~ ', 1)[1].rsplit(' {', 1)[0]
                     for line in config if 'location ~ ' in line and 'fashion|' in line]
        self.assertEqual(1, len(rules))
        for path, limited in (
                ('/fashion/1/', True), ('/fr/beta/closestset/1/', True),
                ('/wakfu/searchagain/1/', True), ('/wakfu/exchange/1/', True),
                ('/es/wakfu/remove/1/', True), ('/exchange/1/', False),
                ('/beta/remove/1/', False), ('/wakfu/solution/1/', False)):
            with self.subTest(path=path):
                self.assertEqual(limited, bool(re.match(rules[0], path)))

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every solve goes to the queue, a remembered answer comes at once, and a lane kept for Standard runs it beside a High or Max search."""
import io
import json
import os
import pickle
import re
import shutil
import subprocess
import tempfile
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone, translation
from django.utils.translation import gettext

from chardata import fashion_action, long_search, search_extension
from chardata.models import Char, LongSearch
from chardata.search_effort import EFFORT_STORAGE_KEY
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import (
    _Clock, _ElasticModel, _Memory)
from chardata.tests_a_long_search_runs_alone_in_order_and_lands_like_a_solve import (
    _HookModel, _LimitModel, _LongMixin)
from chardata.tests_a_search_stopped_on_time_without_a_set_says_so import (
    _SeededModel, _found_runs)

STANDARD_LANE = 1


class _QueueMixin(_LongMixin):

    def setUp(self):
        super().setUp()
        long_search.hold_lease('standard-worker', STANDARD_LANE)

    def standard(self, char, client=None, **headers):
        """The Standard job a /fashion/ visit queues for the build."""
        client = client or self.client
        headers.setdefault('HTTP_USER_AGENT', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)')
        clock = _Clock()
        pooled = _SeededModel(clock, 30)
        with self.solving(pooled, _ElasticModel(clock, _found_runs(1), [self.hat.id])) as borrowed:
            response = client.get('/fashion/%d/' % char.pk, **headers)
        self.assertEqual('/longsearch/%d/wait/' % char.pk, response.url)
        self.assertEqual(0, borrowed.call_count)
        return LongSearch.objects.filter(char=char).latest('id')

    def owned_by_another(self, name):
        user, client = self.other(name)
        char = self.build()
        Char.objects.filter(pk=char.pk).update(owner=user)
        char.refresh_from_db()
        return char, client


class ASolveIsQueuedInsteadOfRunInTheRequestTests(_QueueMixin, TestCase):

    def test_the_tailor_link_queues_a_standard_search_and_answers_at_once(self):
        char = self.build()
        job = self.standard(char)
        self.assertEqual((long_search.SOLVE, 1, LongSearch.QUEUED),
                         (job.kind, job.scale, job.state))
        self.assertEqual({'extend': True, 'seed': None, 'spells': False},
                         long_search.job_args(job))

    def test_search_again_queues_its_seed(self):
        char = self.build()
        with self.solving(_SeededModel(_Clock(), 30), _ElasticModel(_Clock(), [], [])), \
                mock.patch('chardata.closest_set.read_failure', return_value={'attempt': 2}):
            posted = self.client.post('/searchagain/%d/' % char.pk)
        self.assertEqual('/longsearch/%d/wait/' % char.pk, posted.url)
        self.assertEqual(3, long_search.job_args(LongSearch.objects.get(char=char))['seed'])

    def test_continuing_a_search_is_queued_and_its_retry_goes_back_to_it(self):
        char = self.build()
        with mock.patch('chardata.fashion_action.continuation_input', return_value=object()), \
                mock.patch('chardata.fashion_action._continue_search') as searched:
            posted = self.client.post('/continuesearch/%d/' % char.pk)
        self.assertEqual('/longsearch/%d/wait/' % char.pk, posted.url)
        searched.assert_not_called()
        job = LongSearch.objects.get(char=char)
        self.assertEqual(long_search.CONTINUE, job.kind)
        LongSearch.objects.filter(pk=job.pk).update(state=LongSearch.FAILED)
        page = self.client.get('/longsearch/%d/wait/' % char.pk).content.decode('utf-8')
        self.assertIn('action="/continuesearch/%d/"' % char.pk, page)

    def test_the_closest_set_is_queued_with_the_failure_it_answers(self):
        char = self.build()
        failure = {'cause': 'time', 'seconds': 90, 'attempt': 1}
        with mock.patch('chardata.closest_set.read_failure', return_value=failure), \
                mock.patch('chardata.fashion_action._closest_solve') as solved:
            posted = self.client.post('/closestset/%d/' % char.pk)
        self.assertEqual('/longsearch/%d/wait/' % char.pk, posted.url)
        solved.assert_not_called()
        job = LongSearch.objects.get(char=char)
        self.assertEqual(long_search.CLOSEST, job.kind)
        self.assertEqual(failure, {name: long_search.job_args(job)[name] for name in failure})

    def test_the_worker_runs_a_continued_search_and_lands_on_the_set(self):
        char = self.build()
        LongSearch.objects.create(char=char, level='standard', scale=1, visitor='v',
                                  created=timezone.now(), seen=timezone.now(),
                                  kind=long_search.CONTINUE)
        job = long_search.claim_next(STANDARD_LANE)
        with mock.patch('chardata.fashion_action.continue_stored_search') as searched:
            long_search.run(job)
        job.refresh_from_db()
        self.assertEqual(LongSearch.FOUND, job.state)
        self.assertEqual(1, searched.call_count)

    def test_the_spells_page_without_a_set_lands_back_on_the_spells(self):
        char = self.build()
        job = LongSearch.objects.create(char=char, level='standard', scale=1, visitor='v',
                                        created=timezone.now(), seen=timezone.now(),
                                        args=json.dumps({'spells': True}),
                                        state=LongSearch.FOUND)
        self.assertEqual(job.pk, long_search.latest(char).pk)
        landed = self.client.get('/longsearch/%d/result/' % char.pk)
        self.assertTrue(landed.url.startswith('/spells/%d/' % char.pk), landed.url)


class ARememberedAnswerStaysInstantTests(_QueueMixin, TestCase):

    def test_a_remembered_proof_lands_without_the_queue_or_the_solver(self):
        char = self.build()
        Char.objects.filter(pk=char.pk).update(minimum_stats=pickle.dumps({}))
        clock = _Clock()
        elastic = _ElasticModel(clock, _found_runs(1), [self.hat.id])
        with self.solving(_SeededModel(clock), elastic, _Memory('Infeasible')) as borrowed:
            response = self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual('/infeasible/%d/' % char.pk, response.url)
        self.assertEqual((0, []), (borrowed.call_count, elastic.calls))
        self.assertFalse(LongSearch.objects.exists())

    def test_a_remembered_proof_whose_closest_set_needs_the_solver_is_queued(self):
        char = self.build()
        clock = _Clock()
        elastic = _ElasticModel(clock, _found_runs(1), [self.hat.id])
        with self.solving(_SeededModel(clock), elastic, _Memory('Infeasible')):
            response = self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual('/longsearch/%d/wait/' % char.pk, response.url)
        self.assertEqual([], elastic.calls)


class AStandardSearchNeverWaitsBehindALongOneTests(_QueueMixin, TestCase):

    def test_with_a_max_running_a_standard_search_starts_on_its_own_lane(self):
        long_job = self.queue(self.build(), 'max')
        self.assertEqual(long_job.pk, long_search.claim_next(0).pk)
        char, client = self.owned_by_another('standard-player')
        job = self.standard(char, client=client)
        self.assertEqual(0, long_search.ahead_of(job))
        self.assertEqual(job.pk, long_search.claim_next(STANDARD_LANE).pk)
        job.refresh_from_db()
        self.assertEqual((LongSearch.RUNNING, STANDARD_LANE), (job.state, job.lane))

    def test_the_standard_lane_never_takes_a_high_or_max_search(self):
        self.queue(self.build(), 'high')
        self.assertIsNone(long_search.claim_next(STANDARD_LANE))
        self.assertIsNotNone(long_search.claim_next(0))

    def test_without_a_lane_for_long_searches_a_max_runs_as_standard(self):
        long_search.LongSearchLease.objects.filter(pk=1).delete()
        char = self.build()
        with mock.patch('chardata.fashion_action.MEMORY', _Memory(None)):
            posted = self.client.post('/longsearch/%d/start/' % char.pk, {'level': 'max'})
        self.assertEqual('/longsearch/%d/wait/' % char.pk, posted.url)
        self.assertEqual(1, LongSearch.objects.get(char=char).scale)


class TheLanesBoundHowManySearchesRunTests(_QueueMixin, TestCase):

    def test_search_lanes_reads_one_variable_and_always_keeps_a_lane_for_every_search(self):
        cases = ((None, ['any', 'standard']), ('any', ['any']),
                 ('standard, any ,any', ['any', 'standard', 'any']),
                 ('standard', ['any', 'standard']), ('nonsense', ['any']),
                 (','.join(['any'] * 20), ['any'] * long_search.MAX_LANES))
        for value, kinds in cases:
            with self.subTest(value=value):
                environment = {} if value is None else {'SEARCH_LANES': value}
                with mock.patch.dict(os.environ, environment, clear=False):
                    if value is None:
                        os.environ.pop('SEARCH_LANES', None)
                    self.assertEqual(kinds, long_search.lane_kinds())

    def test_the_worker_prints_its_lane_count_and_refuses_a_lane_it_does_not_have(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {'SEARCH_LANES': 'any,standard,standard'}):
            call_command('long_search_worker', lane_count=True, stdout=out)
            with mock.patch('chardata.management.commands.long_search_worker.work_once') as worked:
                call_command('long_search_worker', lane=3, stdout=io.StringIO(),
                             stderr=io.StringIO())
        self.assertEqual('3', out.getvalue().strip())
        worked.assert_not_called()

    def test_two_lanes_run_two_searches_and_the_third_waits_with_its_place(self):
        jobs = []
        for name in ('first', 'second', 'third'):
            char, client = self.owned_by_another(name)
            jobs.append(self.standard(char, client=client))
        self.assertEqual([0, 1, 2], [long_search.ahead_of(job) for job in jobs])
        self.assertEqual(jobs[0].pk, long_search.claim_next(0).pk)
        self.assertEqual(jobs[1].pk, long_search.claim_next(STANDARD_LANE).pk)
        jobs[2].refresh_from_db()
        self.assertEqual(LongSearch.QUEUED, jobs[2].state)
        self.assertEqual(2, long_search.ahead_of(jobs[2]))

    def test_one_worker_holds_a_lane_while_it_beats(self):
        self.assertFalse(long_search.hold_lease('intruder', STANDARD_LANE))
        self.assertTrue(long_search.hold_lease('intruder', 2))

    def test_past_the_standard_cap_the_tailor_link_answers_busy(self):
        busy = self.build()
        now = timezone.now()
        LongSearch.objects.bulk_create([
            LongSearch(char=busy, level='standard', scale=1, visitor='other:%d' % index,
                       created=now, seen=now)
            for index in range(long_search.STANDARD_QUEUE_CAP)])
        char = self.build()
        with self.solving(_SeededModel(_Clock(), 30), _ElasticModel(_Clock(), [], [])) as borrowed:
            response = self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual(429, response.status_code)
        self.assertEqual(0, borrowed.call_count)
        self.assertFalse(LongSearch.objects.filter(char=char).exists())

    def test_a_fourth_search_of_one_visitor_answers_busy_and_asks_again_by_itself(self):
        for _ in range(long_search.ACTIVE_PER_VISITOR):
            self.standard(self.build())
        char = self.build()
        with self.solving(_SeededModel(_Clock(), 30), _ElasticModel(_Clock(), [], [])) as borrowed:
            response = self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual((429, '15'), (response.status_code, response['Retry-After']))
        self.assertIn('http-equiv="refresh"', response.content.decode('utf-8'))
        self.assertEqual(0, borrowed.call_count)
        self.assertFalse(LongSearch.objects.filter(char=char).exists())

    def test_past_the_client_ceiling_the_tailor_link_answers_too_many(self):
        char = self.build()
        with mock.patch('chardata.solver_slots.SOLVES_PER_CLIENT', 0), \
                mock.patch('chardata.solver_slots.SOLVES_PER_ADDRESS', 0):
            with self.solving(_SeededModel(_Clock(), 30), _ElasticModel(_Clock(), [], [])):
                response = self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual(429, response.status_code)
        self.assertEqual('600', response['Retry-After'])


class ACrashedSearchIsRetriedOrFailedNeverLostTests(_QueueMixin, TestCase):

    def test_a_dead_worker_puts_its_search_back_at_its_place_ahead_of_later_ones(self):
        first_char, first_client = self.owned_by_another('first')
        first = self.standard(first_char, client=first_client)
        second_char, second_client = self.owned_by_another('second')
        second = self.standard(second_char, client=second_client)
        long_search.claim_next(0)
        self.die(first)
        long_search.expire()
        first.refresh_from_db()
        self.assertEqual((LongSearch.QUEUED, None, 1), (first.state, first.lane, first.tries))
        self.assertEqual(0, long_search.ahead_of(first))
        self.assertEqual(first.pk, long_search.claim_next(STANDARD_LANE).pk)
        self.assertEqual(second.pk, long_search.claim_next(0).pk)

    def test_a_long_search_waits_for_the_worker_that_replaces_a_dead_one(self):
        job = self.standard(self.build())
        LongSearch.objects.filter(pk=job.pk).update(scale=4)
        long_search.claim_next(0)
        self.die(job)
        for dead_for, state in ((1, LongSearch.QUEUED), (2, LongSearch.FAILED)):
            long_search.LongSearchLease.objects.filter(pk=long_search._lease_id(0)).update(
                beat=timezone.now() - timedelta(seconds=dead_for * long_search.DEAD_SECONDS + 5))
            long_search.expire()
            job.refresh_from_db()
            self.assertEqual(state, job.state)

    def test_a_search_that_kills_its_worker_twice_is_failed(self):
        job = self.standard(self.build())
        for _ in range(long_search.MAX_TRIES):
            self.assertEqual(job.pk, long_search.claim_next(0).pk)
            self.die(job)
        long_search.expire()
        job.refresh_from_db()
        self.assertEqual(LongSearch.FAILED, job.state)

    def test_a_run_whose_search_went_to_another_worker_writes_nothing(self):
        char = self.build()
        before = bytes(char.minimal_solution or b'')
        job = self.standard(char)
        long_search.claim_next(0)

        def handed_on():
            self.die(job)
            long_search.expire()
            long_search.claim_next(STANDARD_LANE)

        clock = _Clock()
        self.solve(job, _HookModel(clock, 3, 'Optimal', [self.hat.id], handed_on),
                   _ElasticModel(clock, [], [self.hat.id]))
        char.refresh_from_db()
        self.assertEqual((LongSearch.RUNNING, STANDARD_LANE, 2), (job.state, job.lane, job.tries))
        self.assertEqual(before, bytes(char.minimal_solution or b''))

    def test_a_search_that_raises_is_failed_at_once(self):
        self.standard(self.build())
        job = long_search.claim_next(0)
        with mock.patch('chardata.long_search._solve', side_effect=RuntimeError('boom')):
            long_search.run(job)
        job.refresh_from_db()
        self.assertEqual(LongSearch.FAILED, job.state)


def _stopped_set(gap=0.01, **facts):
    search = {'objective': 100.0, 'bound': 100.0 * (1 + gap), 'limit': 90}
    return SimpleNamespace(**dict({'proven': False, 'search': search}, **facts))


class TheWorkerSearchesOnOnceWhenItsLaneIsCalmTests(_QueueMixin, TestCase):

    def test_the_rule_takes_an_unproven_set_close_to_the_best_never_searched_on(self):
        self.assertTrue(search_extension.worth_extending(_stopped_set(0.02)))
        for refused in (_stopped_set(0.03), _stopped_set(proven=True),
                        _stopped_set(extended=True), SimpleNamespace(proven=False, search=None),
                        _stopped_set(search={'objective': 100.0, 'bound': 101.0, 'rounds': 1})):
            with self.subTest(refused=refused):
                self.assertFalse(search_extension.worth_extending(refused))

    def test_a_lane_is_calm_only_with_nothing_waiting_it_could_run(self):
        self.assertTrue(search_extension.lane_is_calm(STANDARD_LANE))
        self.queue(self.build(), 'max')
        self.assertTrue(search_extension.lane_is_calm(STANDARD_LANE))
        self.assertFalse(search_extension.lane_is_calm(0))
        char, client = self.owned_by_another('waiting')
        self.standard(char, client=client)
        self.assertFalse(search_extension.lane_is_calm(STANDARD_LANE))

    def extend(self, char, minimal, solve_input=None):
        Char.objects.filter(pk=char.pk).update(minimal_solution=pickle.dumps(minimal))
        job = LongSearch.objects.create(char=char, level='standard', scale=1, visitor='v',
                                        created=timezone.now(), seen=timezone.now())
        job = long_search.claim_next(STANDARD_LANE)
        solve_input = solve_input or SimpleNamespace(stat_overrides=None, options={})
        with mock.patch('chardata.fashion_action.continuation_input', return_value=solve_input), \
                mock.patch('chardata.fashion_action._continue_search') as searched, \
                mock.patch('chardata.fashion_action.time') as clock:
            clock.monotonic.return_value = 1000.0
            extended = search_extension.extend(job, long_search._stand_in(char), char)
        job.refresh_from_db()
        return extended, job, searched

    def test_a_close_stop_searches_on_sixty_seconds_and_the_job_says_so(self):
        extended, job, searched = self.extend(self.build(), _stopped_set())
        self.assertTrue(extended)
        self.assertTrue(job.extended)
        minimal, deadline = searched.call_args[0][3], searched.call_args[0][5]
        self.assertTrue(minimal.extended)
        self.assertEqual(1000.0 + search_extension.EXTENSION_SECONDS, deadline)
        state = self.client.get('/longsearch/%d/state/' % job.char_id).json()
        self.assertEqual(self.client.get('/longsearch/%d/wait/' % job.char_id).context['budget'],
                         state['budget'])

    def test_no_extra_search_for_temporix_stat_overrides_or_a_busy_lane(self):
        for solve_input in (SimpleNamespace(stat_overrides=None, options={'temporix': 1}),
                            SimpleNamespace(stat_overrides={1: {}}, options={})):
            with self.subTest(solve_input=solve_input):
                LongSearch.objects.all().delete()
                extended, job, searched = self.extend(self.build(), _stopped_set(), solve_input)
                self.assertEqual((False, False), (extended, job.extended))
                searched.assert_not_called()
        LongSearch.objects.all().delete()
        char, client = self.owned_by_another('waiting')
        self.standard(char, client=client)
        extended, _job, searched = self.extend(self.build(), _stopped_set())
        self.assertFalse(extended)
        searched.assert_not_called()

    def run_found(self, job):
        long_search.claim_next(0 if job.scale > 1 else STANDARD_LANE)
        job.refresh_from_db()
        clock = _Clock()
        with mock.patch('chardata.search_extension.extend') as extend:
            self.solve(job, _LimitModel(clock, 3, 'Optimal', [self.hat.id]),
                       _ElasticModel(clock, [], [self.hat.id]))
        self.assertEqual(LongSearch.FOUND, job.state)
        return extend

    def test_the_worker_asks_for_an_extra_search_after_a_fresh_standard_set_only(self):
        self.assertEqual(1, self.run_found(self.standard(self.build())).call_count)
        robot_char, robot = self.owned_by_another('robot')
        robot_job = self.standard(robot_char, client=robot, HTTP_USER_AGENT='Googlebot/2.1')
        self.assertFalse(long_search.job_args(robot_job)['extend'])
        self.assertEqual(0, self.run_found(robot_job).call_count)
        max_char, max_client = self.owned_by_another('max')
        self.assertEqual(0, self.run_found(self.queue(max_char, 'max', max_client)).call_count)

    def test_the_cap_of_a_standard_solve_leaves_room_for_its_extra_search(self):
        job = self.standard(self.build())
        self.assertEqual(long_search.cap_seconds(job),
                         fashion_action.GUARD_BUDGET_SECONDS + long_search.CAP_MARGIN_SECONDS + search_extension.EXTENSION_SECONDS)


FAST_DRIVER = """
var replaced = [], timers = [], waits = [], calls = 0, answers = %(answers)s;
var attributes = %(attributes)s;
var box = {getAttribute: function(name) { return attributes[name]; }};
var document = {readyState: 'complete', getElementById: function() { return box; },
                querySelector: function() { return null; }};
var window = {location: {replace: function(url) { replaced.push(url); }}};
var setTimeout = function(callback, wait) { timers.push(callback); waits.push(wait); };
var setInterval = function() {};
var fetch = window.fetch = function() {
    var answer = answers[Math.min(calls, answers.length - 1)];
    calls += 1;
    return Promise.resolve({ok: true, status: 200,
                            json: function() { return Promise.resolve({state: answer, ahead: 1,
                                                                       elapsed: 0, budget: 95}); }});
};
%(script)s
(async function() {
    for (var turn = 0; turn < 12 && !replaced.length; turn++) {
        await new Promise(function(done) { setImmediate(done); });
        var next = timers.shift();
        if (next) {
            next();
        }
    }
    await new Promise(function(done) { setImmediate(done); });
    console.log(JSON.stringify({replaced: replaced, calls: calls, waits: waits}));
})();
"""


class TheStandardWaitPageAsksSoonAndSaysItsPlaceTests(_QueueMixin, TestCase):

    def page(self, char):
        return self.client.get('/longsearch/%d/wait/' % char.pk).content.decode('utf-8')

    def test_a_standard_wait_polls_at_once_then_backs_off_and_lands_on_the_result(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        char = self.build()
        self.standard(char)
        page = self.page(char)
        box = re.search(r'<div[^>]*id="long-search"[^>]*>', page).group(0)
        attributes = dict(re.findall(r'(data-[\w-]+)="([^"]*)"', box))
        self.assertEqual('1', attributes['data-fast'])
        start = page.index('(function() {', page.index('id="long-search"'))
        script = page[start:page.index('</script>', start)]
        program = FAST_DRIVER % {'answers': json.dumps(['queued'] * 4 + ['done']),
                                 'attributes': json.dumps(attributes), 'script': script}
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
            handle.write(program)
            name = handle.name
        try:
            done = subprocess.run([node, name], capture_output=True, text=True, encoding='utf-8')
        finally:
            os.unlink(name)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        followed = json.loads(done.stdout)
        self.assertEqual(['/longsearch/%d/result/' % char.pk], followed['replaced'])
        self.assertEqual(5, followed['calls'])
        self.assertEqual([250, 500, 750, 1000], followed['waits'])

    def test_a_max_wait_keeps_its_slow_polls(self):
        char = self.build()
        self.queue(char, 'max')
        page = self.page(char)
        self.assertIn('data-fast="0"', page)
        self.assertIn('content="10;url=', page)
        self.assertIn('They run one at a time.', page)

    def test_the_page_says_how_many_searches_come_first_without_claiming_one_at_a_time(self):
        for name in ('first', 'second'):
            char, client = self.owned_by_another(name)
            self.standard(char, client=client)
        long_search.claim_next(0)
        long_search.claim_next(STANDARD_LANE)
        char = self.build()
        self.standard(char)
        state = self.client.get('/longsearch/%d/state/' % char.pk).json()
        self.assertEqual(('queued', 2), (state['state'], state['ahead']))
        page = self.page(char)
        self.assertIn('Searches before yours: %(ahead)s.', page)
        self.assertNotIn('They run one at a time.', page)
        self.assertIn('content="3;url=', page)

    def test_the_new_line_is_translated(self):
        for language in ('de', 'es', 'fr', 'pt'):
            with self.subTest(language=language), translation.override(language):
                # A template line keeps its percent doubled in the catalogue
                self.assertNotEqual('Searches before yours: %%(ahead)s.',
                                    gettext('Searches before yours: %%(ahead)s.'))


class ACallerWithoutScriptFollowsTheQueueToTheSetTests(_QueueMixin, TestCase):

    def test_redirects_and_a_refresh_lead_from_the_tailor_link_to_the_set(self):
        char = self.build()
        job = self.standard(char)
        result = self.client.get('/longsearch/%d/result/' % char.pk)
        self.assertEqual('/longsearch/%d/wait/' % char.pk, result.url)
        self.assertIn('content="3;url=/longsearch/%d/result/"' % char.pk,
                      self.client.get(result.url).content.decode('utf-8'))
        long_search.claim_next(0)
        job.refresh_from_db()
        clock = _Clock()
        self.solve(job, _LimitModel(clock, 3, 'Optimal', [self.hat.id]),
                   _ElasticModel(clock, [], [self.hat.id]))
        landed = self.client.get('/longsearch/%d/result/' % char.pk)
        self.assertTrue(landed.url.startswith('/solution/%d/' % char.pk), landed.url)

    def test_the_tailor_link_again_goes_back_to_the_search_under_way(self):
        char = self.build()
        job = self.standard(char)
        again = self.standard(char)
        self.assertEqual(job.pk, again.pk)
        self.assertEqual(1, LongSearch.objects.filter(char=char).count())

    def test_a_dead_queue_hands_the_solve_back_to_the_request(self):
        self.stop_beating()
        char = self.build()
        clock = _Clock()
        pooled = _SeededModel(clock, 30)
        with self.solving(pooled, _ElasticModel(clock, _found_runs(1), [self.hat.id])):
            response = self.client.get('/fashion/%d/' % char.pk)
        self.assertEqual('/infeasible/%d/' % char.pk, response.url)
        self.assertEqual([None], pooled.seeds)

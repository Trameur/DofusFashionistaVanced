# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""compare_turns holds a web worker for a bounded time: a request stops at its CPU budget, the host runs one at a time, a client gets so much CPU, and a comparison already searched is read back by everybody."""
import os
import tempfile
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import caches
from django.core.cache.backends.filebased import FileBasedCache
from django.core.cache.backends.locmem import LocMemCache
from django.test import Client, TestCase, override_settings

from chardata import solver_slots, turn_limits
from chardata.compare_fight_search import REQUEST_CPU_SECONDS, FightSearches
from chardata.encoded_char_id import encode_char_id
from chardata.models import RateCounter
from chardata.solution import get_solution
from chardata.targets import build_target
from chardata.tests_the_character_tab_of_the_target_picker import _make_build
from fashionistapulp.structure import set_current_game_version

BROWSER = {'HTTP_USER_AGENT': 'Mozilla/5.0'}
ANSWERS = {'turn': {'total': 500, 'later_total': 0},
           'taken': {'total': 100, 'later_total': 0, 'hp_share': 5, 'turns': {'count': 9}, 'not_counted': []},
           'win': 3,
           'defense': {'total': 40, 'has_shields': True, 'steals_apart': False, 'assumes_states': False}}


class _Fights(TestCase):

    seconds = 0.0
    page_searches = False

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        for name in ('fights', 'best_turn'):
            caches[name].clear()
        self.now = 0.0
        self.searched = []
        fakes = {'cpu_clock': lambda: self.now, 'FightSearches._search': self._searching()}
        if not self.page_searches:
            fakes['FightSearches.run_quick'] = lambda _searches, _row: None
        for name, fake in fakes.items():
            patched = mock.patch('chardata.compare_fight_search.' + name, fake)
            patched.start()
            self.addCleanup(patched.stop)
        self.owner = User.objects.create_user('owner', 'o@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)

    def _searching(self):
        def search(_searches, row, build_id):
            self.searched.append((row, build_id))
            self.now += self.seconds
            return ANSWERS[row]
        return search

    def builds(self, count=4, owner=None):
        return [_make_build(owner or self.owner, 'dofus3', 'Set %d' % place, char_class)
                for place, char_class in enumerate(('Iop', 'Cra', 'Feca', 'Eniripsa')[:count])]

    def url(self, builds):
        return '/compare_turns/%s/?target=b%d' % ('/'.join(str(build.pk) for build in builds), builds[0].pk)

    def share(self, builds):
        for build in builds:
            build.link_shared = True
            build.save()

    def shared_url(self, builds):
        links = ['s' + encode_char_id(build.pk) for build in builds]
        return '/compare_turns/%s/?target=b%s' % ('/'.join(links), links[0])

    def ask(self, builds):
        return self.client.get(self.url(builds), **BROWSER)


class _OneSlot(_Fights):

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(SOLVER_SLOTS=3, SOLVER_SLOT_DIR=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)

    def hold(self, slots, kind):
        for _slot in range(slots):
            held = solver_slots._take_slot(slots, kind)
            self.assertIsNotNone(held)
            self.addCleanup(solver_slots._release_slot, held)

    def spent(self):
        return dict(RateCounter.objects.filter(key__startswith='fight-ms-').values_list('key', 'count'))


class ARequestStopsAtItsBudgetTests(_Fights):

    def test_no_search_starts_once_the_budget_is_spent(self):
        builds = self.builds()
        self.seconds = REQUEST_CPU_SECONDS * 0.4
        answer = self.ask(builds)
        self.assertEqual(3, len(self.searched))
        self.assertTrue(answer.json()['waiting'])

    def test_a_search_longer_than_the_budget_is_the_only_one_of_its_request_and_the_page_still_ends(self):
        builds = self.builds()
        self.seconds = REQUEST_CPU_SECONDS * 5
        for request in range(1, 17):
            answer = self.ask(builds)
            self.assertEqual(request, len(self.searched))
            self.assertEqual(request < 16, answer.json()['waiting'])
        self.assertEqual(16, len(set(self.searched)))
        self.assertNotIn('aria-busy', answer.json()['rows'])

    def test_a_row_is_shown_as_soon_as_its_last_set_is_known(self):
        builds = self.builds(2)
        self.seconds = REQUEST_CPU_SECONDS
        for _request in range(3):
            self.ask(builds)
        rows = {row['key']: row['waiting'] for row in self.ask(builds).context['fight_rows']}
        self.assertEqual({'taken': False, 'win': True, 'lose': False, 'defense': True}, rows)

    def test_a_search_that_fails_is_not_started_again_by_the_next_request(self):
        builds = self.builds(2)
        broken = mock.Mock(side_effect=ValueError('unreadable'))
        with mock.patch.object(FightSearches, '_search', broken), \
                self.assertLogs('chardata.compare_fight_search', 'ERROR'):
            self.assertFalse(self.ask(builds).json()['waiting'])
            self.assertFalse(self.ask(builds).json()['waiting'])
        self.assertEqual(8, broken.call_count)


class AComparisonIsSearchedOnceTests(_Fights):

    def test_another_visitor_of_the_same_sets_starts_no_search(self):
        builds = self.builds()
        self.share(builds)
        self.ask(builds)
        self.assertEqual(16, len(self.searched))
        self.client.force_login(User.objects.create_user('visitor', 'v@x.test', 'pw-42-solid'))
        for client in (self.client, Client()):
            answer = client.get(self.shared_url(builds), **BROWSER)
            self.assertEqual((200, False), (answer.status_code, answer.json()['waiting']))
            self.assertEqual(4, len(answer.context['fight_rows']))
        self.assertEqual(16, len(self.searched))

    def test_an_edited_set_is_searched_again_and_the_others_are_not(self):
        first, second = self.builds(2)
        self.ask((first, second))
        self.searched.clear()
        second.level = 120
        second.save()
        self.ask((first, second))
        self.assertEqual({(row, second.pk) for row in ('turn', 'taken', 'win', 'defense')}, set(self.searched))

    def test_a_stored_answer_is_read_by_another_worker(self):
        builds = self.builds(2)
        with tempfile.TemporaryDirectory() as folder:
            workers = [{'fights': FileBasedCache(folder, {}), 'best_turn': LocMemCache('worker%d' % worker, {})}
                       for worker in range(2)]
            for place, stores in enumerate(workers):
                with mock.patch.object(turn_limits, 'caches', stores):
                    searches = self.searches(builds)
                    self.assertEqual(0 if place else 8, len(searches.missing))
                    searches.run()
        self.assertEqual(8, len(self.searched))

    def searches(self, builds):
        compared = [SimpleNamespace(id=build.pk, char=build, solution=get_solution(build)) for build in builds]
        return FightSearches(compared, 'dofus3', build_target(builds[0], compared[0].solution, 'dofus3'))

    def test_the_container_gives_its_workers_a_folder_for_the_answers(self):
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        with open(os.path.join(root, 'fashionsite', 'supervise_web.py'), encoding='utf-8') as script:
            self.assertIn('FIGHT_CACHE_DIR=', script.read())


class TheHostRunsOneFightAtATimeTests(_OneSlot):

    def test_a_second_request_is_told_to_come_back_and_searches_nothing(self):
        builds = self.builds(2)
        self.hold(1, 'fight')
        answer = self.ask(builds)
        self.assertEqual((429, {'again': True}), (answer.status_code, answer.json()))
        self.assertGreater(int(answer['Retry-After']), 0)
        self.assertEqual([], self.searched)
        self.assertFalse(RateCounter.objects.filter(key__startswith='fight-ms-').exists())

    def test_the_place_is_free_again_after_the_answer(self):
        builds = self.builds(2)
        self.assertEqual(200, self.ask(builds).status_code)
        self.hold(1, 'fight')

    def test_a_comparison_already_searched_needs_no_place(self):
        builds = self.builds(2)
        self.ask(builds)
        spent = self.spent()
        self.hold(1, 'fight')
        self.assertEqual(200, self.ask(builds).status_code)
        self.assertEqual(spent, self.spent())

    def test_running_solves_and_fights_do_not_take_each_others_place(self):
        builds = self.builds(2)
        self.hold(3, 'solver')
        self.assertEqual(200, self.ask(builds).status_code)
        self.assertFalse(RateCounter.objects.filter(key__startswith='solve-').exists())

    def test_a_client_is_counted_the_cpu_of_its_searches_and_not_their_number(self):
        builds = self.builds(2)
        self.seconds = 1.5
        with mock.patch.object(solver_slots, 'cpu_clock', lambda: self.now):
            for _request in range(4):
                self.ask(builds)
        self.assertEqual({'user', 'address'}, {key.split(':')[0].split('-')[-1] for key in self.spent()})
        self.assertEqual({12000}, set(self.spent().values()))

    def test_a_request_that_fails_is_counted_the_cpu_it_took(self):
        with mock.patch.object(solver_slots, 'cpu_clock', lambda: self.now), self.assertRaises(ValueError):
            with solver_slots.fight_turn(self.ask(self.builds(2)).wsgi_request):
                self.now += 2
                raise ValueError('broken')
        self.assertEqual({2000}, set(self.spent().values()))
        self.hold(1, 'fight')

    def test_a_guest_without_a_cookie_is_counted_by_address(self):
        builds = self.builds(2)
        self.share(builds)
        self.seconds = 1.5
        with mock.patch.object(solver_slots, 'cpu_clock', lambda: self.now), \
                mock.patch.object(solver_slots, 'FIGHT_CPU_MS_PER_CLIENT', 5000):
            answers = [Client().get(self.shared_url(builds), **BROWSER).status_code for _request in range(3)]
        self.assertEqual([200, 200, 429], answers)

    def test_a_client_past_its_share_is_told_not_to_come_back(self):
        builds = self.builds(2)
        self.seconds = 1.5
        with mock.patch.object(solver_slots, 'FIGHT_CPU_MS_PER_CLIENT', 12000), \
                mock.patch.object(solver_slots, 'cpu_clock', lambda: self.now):
            for _request in range(4):
                self.assertEqual(200, self.ask(builds).status_code)
            builds[1].level = 120
            builds[1].save()
            self.searched.clear()
            answer = self.ask(builds)
        self.assertEqual((429, {'again': False}), (answer.status_code, answer.json()))
        self.assertEqual([], self.searched)

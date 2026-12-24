# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The spells page carries every turn found within its CPU limit, a slower one is searched after it, alone on the host and in several requests if it has to, and a robot starts none."""
import json
import os
import re
import tempfile
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache, caches
from django.test import SimpleTestCase, TestCase, override_settings

from chardata import defense_turn, solver_slots, spell_combo, turn_limits, turn_requests
from chardata.models import RateCounter
from chardata.tests_the_character_tab_of_the_target_picker import _make_build
from chardata.turn_limits import SearchStopped, at_most, checkpoint, kept_answer, until
from fashionistapulp.structure import set_current_game_version

BROWSER = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0'
ROBOT = 'SomeBot/1.0 bot'
STEP = 0.1


class _Clock(object):

    def setUp(self):
        super().setUp()
        cache.clear()
        self.forget()
        self.addCleanup(self.forget)
        self.now = 0.0
        self.begun = []
        self.ended = []
        clock = mock.patch.object(turn_limits, 'cpu_clock', lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def forget(self):
        for name in ('best_turn', 'fights'):
            caches[name].clear()

    def search(self, name, seconds):
        """A search of this many seconds, that calls checkpoint all along."""
        def run():
            self.begun.append(name)
            for _step in range(round(seconds / STEP)):
                self.now += STEP
                checkpoint()
            self.ended.append(name)
            return name
        return run

    def kept(self, name, seconds):
        return kept_answer(name, self.search(name, seconds), 60)


class ALimitStopsTheSearchesOfItsBlockTests(_Clock, SimpleTestCase):

    def test_a_search_is_stopped_in_the_middle_and_not_begun_again_within_the_same_limit(self):
        for _view in range(3):
            with self.assertRaises(SearchStopped), at_most(1.0):
                self.kept('slow', 5.0)
        self.assertEqual((['slow'], []), (self.begun, self.ended))
        self.assertLess(self.now, 1.2)

    def test_a_search_stopped_with_little_left_is_tried_again_with_the_whole_limit(self):
        with self.assertRaises(SearchStopped), at_most(1.0):
            self.kept('first', 0.8)
            self.kept('second', 0.6)
        with at_most(1.0):
            self.assertEqual('second', self.kept('second', 0.6))

    def test_a_failed_turn_swallowed_by_the_view_does_not_hide_a_stop(self):
        with self.assertRaises(SearchStopped), at_most(0.2):
            try:
                self.kept('slow', 1.0)
            except Exception:
                self.fail('swallowed')

    def test_no_cpu_reads_the_kept_answers_alone(self):
        self.kept('known', 0.1)
        with at_most(0):
            self.assertEqual('known', self.kept('known', 0.1))
            with self.assertRaises(SearchStopped):
                self.kept('new', 0.1)
        self.assertEqual(['known'], self.begun)

    def test_a_search_without_a_key_is_stopped_too(self):
        with self.assertRaises(SearchStopped), at_most(0.5):
            self.search('no key', 5.0)()

    def test_until_ends_its_first_search_and_starts_none_once_spent(self):
        answers = []
        for request in range(3):
            try:
                with until(2.0):
                    answers = [self.kept(name, 5.0) for name in ('a', 'b', 'c')]
            except SearchStopped:
                self.assertLess(request, 2)
            self.assertEqual(request + 1, len(self.ended))
        self.assertEqual((['a', 'b', 'c'], ['a', 'b', 'c']), (answers, self.begun))

    def test_what_a_worker_searched_is_read_by_another(self):
        with until(2.0):
            self.kept('slow', 5.0)
        caches['best_turn'].clear()
        with at_most(0):
            self.assertEqual('slow', self.kept('slow', 5.0))

    def test_no_limit_leaves_a_search_whole_and_off_the_shared_files(self):
        self.assertEqual('long', self.kept('long', 50.0))
        caches['best_turn'].clear()
        self.kept('long', 50.0)
        self.assertEqual(['long', 'long'], self.ended)


class _Pages(_Clock, TestCase):

    damage_seconds = 0.0
    defense_seconds = 0.0

    def setUp(self):
        super().setUp()
        self.addCleanup(set_current_game_version, 'dofus3')
        true_turn = spell_combo._search_best_turn
        true_defense = defense_turn.best_defensive_turn

        def damage(stats, spells, *args, **kwargs):
            if len(spells) > 1 and not kwargs.get('casts'):
                self.search('damage', self.damage_seconds)()
            with mock.patch.object(spell_combo, 'checkpoint', return_value=False), \
                    mock.patch.object(spell_combo, '_search_best_turn', true_turn):
                return true_turn(stats, spells, *args, **kwargs)

        def defense(*args, **kwargs):
            self.search('defense', self.defense_seconds)()
            with mock.patch.object(defense_turn, 'checkpoint', return_value=False):
                return true_defense(*args, **kwargs)

        for module, name, fake in ((spell_combo, '_search_best_turn', damage),
                                   (defense_turn, 'best_defensive_turn', defense)):
            patched = mock.patch.object(module, name, fake)
            patched.start()
            self.addCleanup(patched.stop)
        self.owner = User.objects.create_user('owner', 'o@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)
        self.client.defaults['HTTP_USER_AGENT'] = BROWSER
        self.build = _make_build(self.owner, 'dofus3', 'Mine', 'Iop')

    def page(self, **headers):
        return self.client.get('/spells/%d/' % self.build.pk, **headers).content.decode('utf-8')

    def waiting(self, page):
        return [name for name in ('best-combo', 'best-defense')
                if re.search(r'<div [^>]*id="%s"[^>]*is-waiting' % name, page)
                or re.search(r'<div [^>]*is-waiting[^>]*id="%s"' % name, page)]

    def ask(self, turn, **headers):
        path = '/%s/%d/' % (turn, self.build.pk)
        if turn == 'best_defense':
            return self.client.get(path, **headers)
        return self.client.post(path, {'buff_state': '{}'}, **headers)


class AQuickTurnIsOnThePageTests(_Pages):

    def test_two_quick_turns_leave_nothing_to_wait_for(self):
        self.damage_seconds = self.defense_seconds = 0.1
        page = self.page()
        self.assertEqual([], self.waiting(page))
        self.assertNotIn('Loading...', page)
        self.assertRegex(page, r'best-combo-total[^<]*>\s*\d+ damage')

    def test_only_the_slow_turn_waits(self):
        for slow, waits in (('damage', ['best-combo', 'best-defense']), ('defense', ['best-defense'])):
            with self.subTest(slow=slow):
                self.forget()
                self.damage_seconds = 5.0 if slow == 'damage' else 0.1
                self.defense_seconds = 5.0 if slow == 'defense' else 0.1
                self.assertEqual(waits, self.waiting(self.page()))

    def test_a_page_view_spends_no_more_than_its_limit_and_nothing_once_both_turns_are_known_to_be_slow(self):
        self.damage_seconds = self.defense_seconds = 5.0
        for _turn in range(2):
            before = self.now
            self.page()
            self.assertLess(self.now - before, turn_limits.PAGE_CPU_SECONDS + 2 * STEP)
        spent = self.now
        self.page()
        self.assertEqual(spent, self.now)

    def test_a_slow_turn_searched_after_the_page_is_on_the_next_one(self):
        self.damage_seconds = self.defense_seconds = 5.0
        self.page()
        for turn in ('best_combo', 'best_defense'):
            while self.ask(turn).json().get('waiting'):
                pass
        searches = len(self.begun)
        self.assertEqual([], self.waiting(self.page()))
        self.assertEqual(searches, len(self.begun))


class ASlowTurnIsSearchedAloneTests(_Pages):

    def setUp(self):
        super().setUp()
        self.damage_seconds = self.defense_seconds = 5.0
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(SOLVER_SLOTS=3, SOLVER_SLOT_DIR=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)

    def held(self):
        descriptor = solver_slots._take_slot(1, 'fight')
        self.addCleanup(solver_slots._release_slot, descriptor)

    def test_a_host_already_searching_refuses_a_slow_turn_and_says_to_ask_again(self):
        self.held()
        for turn in ('best_combo', 'best_defense'):
            with self.subTest(turn=turn):
                answer = self.ask(turn)
                self.assertEqual((429, {'again': True}), (answer.status_code, answer.json()))
                self.assertEqual(str(turn_requests.FIGHT_RETRY_SECONDS), answer['Retry-After'])
        self.assertEqual([], self.ended)

    def counted(self):
        return set(RateCounter.objects.values_list('count', flat=True))

    def test_a_quick_turn_needs_no_place_and_its_cpu_is_counted_once(self):
        self.damage_seconds = self.defense_seconds = 0.1
        self.held()
        for turn in ('best_combo', 'best_defense'):
            self.assertEqual(200, self.ask(turn).status_code)
        counted = self.counted()
        self.assertEqual(1, len(counted))
        self.assertAlmostEqual(1000 * self.now, max(counted), delta=5)
        self.page()
        self.assertEqual(counted, self.counted())

    def test_a_client_that_had_its_share_starts_no_quick_search_and_still_reads_the_kept_turns(self):
        self.damage_seconds = self.defense_seconds = 0.1
        self.ask('best_combo')
        searched = list(self.begun)
        with mock.patch.object(solver_slots, 'FIGHT_CPU_MS_PER_CLIENT', 0):
            self.assertEqual(200, self.ask('best_combo').status_code)
            answer = self.ask('best_defense')
            self.assertEqual((429, {'again': False}), (answer.status_code, answer.json()))
            self.assertEqual(['best-defense'], self.waiting(self.page()))
        self.assertEqual(searched, self.begun)

    def test_a_client_that_had_its_share_is_told_not_to_ask_again(self):
        with mock.patch.object(solver_slots, 'FIGHT_CPU_MS_PER_CLIENT', 0):
            answer = self.ask('best_combo')
        self.assertEqual((429, {'again': False}), (answer.status_code, answer.json()))
        self.assertEqual(str(solver_slots.CLIENT_WINDOW), answer['Retry-After'])

    def test_a_request_ends_one_long_search_at_most(self):
        asked = 0
        while True:
            before = len(self.ended)
            answer = self.ask('best_combo').json()
            asked += 1
            self.assertLessEqual(len(self.ended) - before, 1)
            if not answer.get('waiting'):
                break
            self.assertLess(asked, 8)
        self.assertGreater(answer['best_combo']['total'], 0)

    def test_the_answer_after_a_wait_is_the_one_of_a_quick_host(self):
        while self.ask('best_combo').json().get('waiting'):
            pass
        slow = self.ask('best_combo').json()
        self.forget()
        self.damage_seconds = 0.0
        self.assertEqual(json.dumps(slow, sort_keys=True), json.dumps(self.ask('best_combo').json(), sort_keys=True))


class ARobotStartsNoLongSearchTests(_Pages):

    def test_a_robot_gets_the_quick_damage_turn_and_no_defensive_search(self):
        self.damage_seconds = self.defense_seconds = 0.1
        self.assertEqual(['best-defense'], self.waiting(self.page(HTTP_USER_AGENT=ROBOT)))
        self.assertNotIn('defense', self.begun)

    def test_a_robot_gets_nothing_for_a_slow_turn_and_ends_no_search(self):
        self.damage_seconds = self.defense_seconds = 5.0
        self.page(HTTP_USER_AGENT=ROBOT)
        self.assertEqual({'best_combo': None, 'left_out': True}, self.ask('best_combo', HTTP_USER_AGENT=ROBOT).json())
        self.assertEqual({'html': '', 'left_out': True}, self.ask('best_defense', HTTP_USER_AGENT=ROBOT).json())
        self.assertEqual([], self.ended)
        self.assertNotIn('defense', self.begun)


class ThePageAsksQuietlyTests(SimpleTestCase):

    def test_the_script_asks_again_when_told_and_ends_with_the_sentence(self):
        with open(os.path.join(os.path.dirname(__file__), 'static', 'chardata', 'spell_turns.js'), encoding='utf-8') as file:
            script = file.read()
        for word in ('answer.waiting', 'answer.left_out', '429', 'Retry-After', 'MOST_ANSWERS', 'MOST_REFUSALS', 'giveUp()'):
            self.assertIn(word, script)

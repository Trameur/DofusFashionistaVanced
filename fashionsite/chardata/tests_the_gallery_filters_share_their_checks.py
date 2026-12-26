# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The gallery filters that open each set share their answers: a request adds a bounded number of them, and a list still incomplete says so."""
import datetime
import tempfile
from unittest import mock

from django.core.cache import caches
from django.test import TestCase, override_settings
from django.utils import timezone
from django.utils.translation import gettext, override

from chardata import shared_builds_view, solver_slots
from chardata.models import Char
from chardata.tests_the_touch_gallery_filters_on_temporix import _solution

TOUCH = '/touch/sharedbuilds/'
MORE_TO_COME = ('This filter is still being prepared, so there may be more builds than the ones listed. '
                'Reload the page in a moment to see them.')
NONE_YET = 'This filter is still being prepared. Reload the page in a moment to see its builds.'
BUILDS = 120


class _Gallery(TestCase):

    seconds = 0.0

    @classmethod
    def setUpTestData(cls):
        now = timezone.now()
        worn = {temporix: _solution(temporix) for temporix in (True, False)}
        Char.objects.bulk_create([
            Char(name='Set %d' % n, char_name='set%d' % n, char_class='Cra', char_build='Str', level=200,
                 minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'', inclusions=b'',
                 exclusions=b'', minimal_solution=b'unreadable' if n % 10 == 3 else worn[n % 2 == 0],
                 link_shared=True, game_version='touch')
            for n in range(BUILDS)])
        for n, char in enumerate(Char.objects.order_by('id')):
            Char.objects.filter(pk=char.pk).update(created_time=now - datetime.timedelta(minutes=n))
        cls.valid = ['set%d' % n for n in range(BUILDS) if n % 10 != 3]
        cls.temporix = ['set%d' % n for n in range(0, BUILDS, 2)]

    def setUp(self):
        self.forget('default', 'fights', 'best_turn')
        self.addCleanup(self.forget, 'default', 'fights', 'best_turn')
        self.now = 0.0
        self.checked = []
        opened = shared_builds_view._open_build

        def open_build(char, card=True, page=None):
            if not card:
                self.checked.append(char.pk)
                self.now += self.seconds
            return opened(char, card, page)

        for name, fake in (('chardata.turn_limits.cpu_clock', lambda: self.now),
                           ('chardata.shared_builds_view._open_build', open_build)):
            patched = mock.patch(name, fake)
            patched.start()
            self.addCleanup(patched.stop)

    def forget(self, *names):
        for name in names:
            caches[name].clear()

    def ask(self, query, path=TOUCH):
        self.checked.clear()
        answer = self.client.get(path + query, HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, answer.status_code)
        return answer

    def names(self, answer):
        return [char.char_name for char in Char.objects.filter(pk__in=answer.context['page_obj'].object_list)
                .order_by('-created_time')]


class ARequestChecksWhatItsBudgetAllowsTests(_Gallery):

    seconds = 0.125

    def test_the_checks_stop_at_the_budget_whatever_the_page_and_the_filters(self):
        for query in ('?hide_invalid=1', '?hide_invalid=1&page=4', '?hide_invalid=1&page=999999',
                      '?hide_invalid=1&page=0', '?temporix=only&order_by=views', '?temporix=hide&page=x',
                      '?temporix=only&hide_invalid=1&order_by=modified&min_level=100'):
            with self.subTest(query=query):
                self.forget('default', 'fights')
                self.ask(query)
                self.assertEqual(16, len(self.checked))

    def test_an_incomplete_list_holds_the_right_first_builds_and_says_more_may_follow(self):
        answer = self.ask('?hide_invalid=1')
        self.assertEqual(self.valid[:14], self.names(answer))
        self.assertContains(answer, MORE_TO_COME)
        self.assertNotContains(answer, 'Found 14 shared builds')
        self.assertContains(answer, 'noindex')
        self.assertEqual('private, no-store', answer['Cache-Control'])

    def test_the_next_requests_go_on_until_the_list_is_whole(self):
        checked = []
        for _request in range(8):
            answer = self.ask('?hide_invalid=1&page=5')
            checked += self.checked
        self.assertEqual(sorted(Char.objects.values_list('pk', flat=True)), sorted(checked))
        self.assertEqual(self.valid[96:], self.names(answer))
        self.assertContains(answer, 'Found %d shared builds' % len(self.valid))
        self.assertNotContains(answer, 'being prepared')
        self.assertFalse(answer.has_header('Cache-Control'))

    def test_what_one_filter_and_language_checked_serves_the_others_and_the_other_workers(self):
        for _request in range(8):
            self.ask('?hide_invalid=1&page=5')
        self.forget('default', 'best_turn')
        self.assertEqual(self.temporix[:24], self.names(self.ask('?temporix=only&order_by=created')))
        self.assertEqual([], self.checked)
        self.ask('?temporix=hide', path='/fr' + TOUCH)
        self.assertEqual([], self.checked)

    def test_a_build_saved_since_is_checked_again(self):
        for _request in range(8):
            self.ask('?hide_invalid=1&page=5')
        changed = Char.objects.get(char_name='set0')
        changed.minimal_solution = b'unreadable'
        changed.save()
        answer = self.ask('?hide_invalid=1')
        self.assertEqual([changed.pk], self.checked)
        self.assertEqual(self.valid[1:25], self.names(answer))


class AFullPageDoesNotWaitForTheRestTests(_Gallery):

    seconds = 0.015625

    def test_the_first_page_is_full_and_right_before_every_build_is_checked(self):
        answer = self.ask('?hide_invalid=1')
        self.assertEqual(32, len(self.checked))
        self.assertEqual(self.valid[:24], self.names(answer))
        self.assertTrue(answer.context['page_obj'].has_next())
        self.assertContains(answer, MORE_TO_COME)


class OneRequestAtATimeChecksTests(_Gallery):

    seconds = 0.125

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(SOLVER_SLOTS=3, SOLVER_SLOT_DIR=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)

    def hold(self):
        held = solver_slots._take_slot(1, 'gallery')
        self.assertIsNotNone(held)
        return held

    def test_a_second_request_checks_nothing_and_says_the_filter_is_being_prepared(self):
        self.addCleanup(solver_slots._release_slot, self.hold())
        answer = self.ask('?hide_invalid=1')
        self.assertEqual([], self.checked)
        self.assertContains(answer, NONE_YET)
        self.assertNotContains(answer, 'No shared builds found')

    def test_a_second_request_lists_what_the_first_ones_checked(self):
        self.ask('?hide_invalid=1')
        self.ask('?hide_invalid=1&page=2')
        self.addCleanup(solver_slots._release_slot, self.hold())
        answer = self.ask('?hide_invalid=1')
        self.assertEqual([], self.checked)
        self.assertEqual(self.valid[:24], self.names(answer))

    def test_the_place_is_free_again_after_a_request(self):
        self.ask('?hide_invalid=1')
        solver_slots._release_slot(self.hold())


class TheSentencesAreTranslatedTests(TestCase):

    def test_each_language_has_its_own(self):
        for language in ('fr', 'de', 'es', 'pt'):
            for sentence in (MORE_TO_COME, NONE_YET):
                with self.subTest(language=language, sentence=sentence), override(language):
                    self.assertNotEqual(sentence, gettext(sentence))

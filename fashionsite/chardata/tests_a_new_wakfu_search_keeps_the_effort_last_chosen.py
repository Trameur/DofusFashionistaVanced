# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Search again on a Wakfu build runs at the effort last chosen, and the build says when it runs."""

from django.utils import translation
from django.utils.translation import gettext

from chardata import long_search
from chardata.models import LongSearch
from chardata.search_effort import EFFORT_STORAGE_KEY
from chardata.solution import set_minimal_solution
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution

SAID = 'A new search will use the effort you last chose: %s.'
RUNNING = 'A search is running for this build.'


class ANewWakfuSearchKeepsTheEffortTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        long_search.hold_lease('any', 0)
        long_search.hold_lease('standard', 1)

    def chosen(self, level):
        self.client.cookies[EFFORT_STORAGE_KEY] = level

    def job(self):
        return LongSearch.objects.get(char=self.char)

    def test_search_again_is_queued_at_the_effort_last_chosen(self):
        for level, scale in (('high', 2), ('max', 4), ('standard', 1), ('unheard', 1)):
            self.chosen(level)
            with self.subTest(level=level):
                response = self.client.post(self.path('searchagain'))
                self.assertTrue(response['Location'].endswith('/wait/'))
                job = self.job()
                self.assertEqual(scale, job.scale)
                self.assertEqual(1, long_search.job_args(job)['seed'])
            LongSearch.objects.all().delete()

    def test_the_build_and_the_wait_page_say_the_effort(self):
        self.assertNotIn(SAID[:30], self.text())
        self.chosen('high')
        self.assertIn(SAID % 'High', self.text())
        self.client.post(self.path('searchagain'))
        self.assertIn('Search effort: High', self.text(
            '/wakfu/longsearch/%d/wait/' % self.char.id))

    def test_a_high_search_without_a_worker_says_a_standard_one_answered(self):
        LongSearch.objects.all().delete()
        long_search.LongSearchLease.objects.all().delete()
        self.chosen('high')
        with self.solving(make_solution(self.char, value=20.0)):
            response = self.client.post(self.path('searchagain'))
        self.assertTrue(response['Location'].endswith('?done=shorter'), response['Location'])

    def test_a_running_search_is_shown_on_the_build_until_it_ends(self):
        wait = 'href="/wakfu/longsearch/%d/wait/"' % self.char.id
        set_minimal_solution(self.char, make_solution(self.char, settled=False))
        self.assertNotIn(wait, self.text())
        self.client.post(self.path('continuesearch'))
        page = self.text()
        self.assertIn(wait, page)
        self.assertIn(RUNNING, page)
        for door in ('continuesearch', 'searchagain'):
            self.assertNotIn(self.path(door), page)
        LongSearch.objects.update(state=LongSearch.FOUND)
        page = self.text()
        self.assertNotIn(RUNNING, page)
        self.assertIn(self.path('continuesearch'), page)

    def test_a_first_search_left_before_its_end_is_shown_too(self):
        self.char.minimal_solution = b''
        self.char.save()
        self.client.post(self.path('searchagain'))
        page = self.text()
        self.assertIn(RUNNING, page)
        self.assertNotIn('window.location.replace(', page)

    def test_the_sentences_exist_in_five_languages(self):
        for sentence in (RUNNING, 'See the search', 'Search effort: %(level)s',
                         'A new search will use the effort you last chose: %(level)s.'):
            said = set()
            for language in ('en', 'fr', 'es', 'pt', 'de'):
                with translation.override(language):
                    said.add(gettext(sentence))
            self.assertEqual(5, len(said), sentence)

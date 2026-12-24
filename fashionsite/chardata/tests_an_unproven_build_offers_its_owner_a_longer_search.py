# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build whose search stopped before a proof shows its owner a banner offering to search on or in Max mode."""
import re
from unittest import mock

from django.contrib.auth.models import User
from django.test import Client, TestCase

from chardata.long_search import ACTIVE
from chardata.models import LongSearch
from chardata.search_effort import EFFORT_BY_KEY, EFFORT_LEVELS
from chardata.tests_a_search_stopped_on_time_can_go_on import _FlowMixin, _outcome
from chardata.util import shared_build_path
from fashionistapulp import lpproblem

BANNER = 'The search stopped before proving this is the best set.'
GAP = 'A better set may exist, at most %s%% better on your criteria.'
MAX_BUTTON = 'Search in Max mode'


def _banner(page):
    found = re.search(r'<div class="solution-history-notice solver-unproven-notice">(.*?)'
                      r'</div>\s*</div>', page, re.S)
    return found.group(1) if found else None


def _max_form(page):
    found = re.search(r'<form[^>]*solver-max-search[^>]*>(.*?)</form>', page, re.S)
    if found is None:
        return None, None
    action = re.search(r'action="([^"]+)"', found.group(0)).group(1)
    field = re.search(r'<input[^>]*name="?level"?[^>]*>', found.group(1)).group(0)
    level = re.search(r'value="?([^" >]+)', field).group(1)
    return action, level


class TheUnprovenBuildBannerTests(_FlowMixin, TestCase):
    version = 'dofus2'
    prefix = '/dofus2'

    def test_an_unproven_owned_build_shows_the_banner_with_its_gap_and_both_actions(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, 1200.0))
        page = self.page(char)
        banner = _banner(page)
        self.assertIsNotNone(banner)
        self.assertIn(BANNER, banner)
        self.assertIn(GAP % '20', banner)
        self.assertIn('Continue the search', banner)
        self.assertIn(MAX_BUTTON, banner)
        self.assertEqual(1, page.count(GAP % '20'))
        self.assertEqual(1, page.count('Continue the search'))
        self.assertEqual('%s/continuesearch/%d/' % (self.prefix, char.pk), self.form_action(page))

    def test_a_proven_build_shows_no_banner(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        page = self.page(char)
        self.assertIsNone(_banner(page))
        self.assertNotIn(BANNER, page)
        self.assertNotIn(MAX_BUTTON, page)

    def test_a_visitor_of_the_shared_build_sees_no_banner_but_still_the_gap(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, 1200.0))
        char.link_shared = True
        char.save()
        page = self.page(char, Client(), shared_build_path(char))
        self.assertNotIn(BANNER, page)
        self.assertNotIn(MAX_BUTTON, page)
        self.assertIn(GAP % '20', page)

    def test_another_signed_in_player_cannot_open_the_owners_page(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, 1200.0))
        other = Client()
        other.force_login(User.objects.create_user('stranger', 'stranger@test.local',
                                                   'pw-42-solid'))
        response = other.get('%s/solution/%d/' % (self.prefix, char.pk))
        self.assertNotIn(BANNER, response.content.decode('utf-8'))

    def test_the_max_action_posts_the_max_level_to_the_long_search(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, 1200.0))
        action, level = _max_form(self.page(char))
        self.assertEqual('%s/longsearch/%d/start/' % (self.prefix, char.pk), action)
        self.assertEqual('max', level)
        self.assertEqual(EFFORT_LEVELS[-1], EFFORT_BY_KEY[level])
        with mock.patch('chardata.long_search.worker_alive', return_value=True), \
                mock.patch('chardata.long_search_view.answered_at_once', return_value=False):
            response = self.client.post(action, {'level': level})
        self.assertEqual(302, response.status_code)
        self.assertTrue(response['Location'].endswith(
            '%s/longsearch/%d/wait/' % (self.prefix, char.pk)))
        job = LongSearch.objects.get(char=char)
        self.assertEqual((level, EFFORT_BY_KEY['max'].scale), (job.level, job.scale))
        self.assertIn(job.state, ACTIVE)

    def test_a_set_already_searched_at_max_length_offers_only_to_continue(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, 1200.0))
        longest = lpproblem.TIME_LIMIT_SECONDS * EFFORT_LEVELS[-1].scale
        with mock.patch('chardata.solution_view.searched_seconds', return_value=longest):
            page = self.page(char)
        self.assertIn(BANNER, page)
        self.assertIn('Continue the search', _banner(page))
        self.assertNotIn(MAX_BUTTON, page)

    def test_the_new_strings_are_translated_without_dashes(self):
        for language, words in (('fr', ('Chercher en mode Max',)),
                                ('de', ('Im Modus Max suchen',)),
                                ('es', ('Buscar en modo Máx',)),
                                ('pt', ('Buscar no modo Máx',))):
            char = self.build()
            self.solve(char, _outcome(self.hat, 1000.0, 1200.0))
            response = self.client.get('/%s%s/solution/%d/' % (language, self.prefix, char.pk))
            page = response.content.decode('utf-8')
            for word in words:
                self.assertIn(word, page)
            self.assertNotIn(BANNER, page)
            self.assertNotIn(MAX_BUTTON, page)
            self.assertNotIn('\u2014', page.split('solver-unproven-notice')[1][:2000])
            self.assertNotIn('\u2013', page.split('solver-unproven-notice')[1][:2000])

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import re

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.urls import get_resolver

from chardata.tests_noindex_needs_to_be_readable import _allows, _rules, _says_noindex


def _routes_of_one_project():
    found = set()
    for pattern in get_resolver().url_patterns:
        route = str(pattern.pattern)
        if r'(?P<char_id>\d+)' in route:
            found.add(re.match(r'\^?([A-Za-z0-9_-]+)/', route).group(1))
    return sorted(found)


class RobotsSkipsThePagesOfOneProjectTests(SimpleTestCase):

    def test_every_route_of_one_project_is_left_out(self):
        rules, words = _rules(), _routes_of_one_project()
        self.assertGreater(len(words), 40)
        for prefix in ('', '/beta', '/fr', '/fr/retro'):
            self.assertEqual([], [word for word in words
                                  if _allows(rules, '%s/%s/12/' % (prefix, word))], prefix)

    def test_the_public_pages_stay_open(self):
        for path in ('/s/Iop/abc/', '/fr/s/Iop/abc/', '/sharedbuilds/cra/', '/encyclopedia/monster/101-gobball/',
                     '/spells_linked/Iop/abc/', '/best_combo_linked/abc/', '/user/someone/', '/setup/', '/import/text/'):
            self.assertTrue(_allows(_rules(), path), path)


class APlayerProfileIsNotIndexedTests(TestCase):

    def test_it_says_so_in_every_version_and_language(self):
        User.objects.create_user('profile_owner')
        for path in ('/user/profile_owner/', '/fr/user/profile_owner/', '/retro/user/profile_owner/'):
            answer = self.client.get(path)
            self.assertEqual(200, answer.status_code, path)
            self.assertTrue(_says_noindex(answer.content.decode('utf-8')), path)
            self.assertTrue(_allows(_rules(), path), path)

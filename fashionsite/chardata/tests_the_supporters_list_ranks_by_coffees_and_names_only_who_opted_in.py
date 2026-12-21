# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The public supporters list: every active donation, most coffees first, Anonymous unless opted in."""
import datetime
import re

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from social_django.models import UserSocialAuth

from chardata import supporters
from chardata.models import Supporter, UserAlias
from chardata.profile_view import _resolve_user

PAGE = '/supporters/'


def _account(username, alias=None):
    user = User.objects.create_user(username, '', 'pw-42-solid')
    if alias is not None:
        UserAlias.objects.create(user=user, alias=alias)
    return user


def _row(user, coffees, since=datetime.date(2026, 12, 1), **fields):
    return Supporter.objects.create(user=user, coffees=coffees, since=since, **fields)


class TheSupportersListTests(TestCase):

    def _html(self, path=PAGE):
        answer = self.client.get(path)
        self.assertEqual(200, answer.status_code)
        return answer.content.decode('utf-8')

    def _entries(self, path=PAGE):
        html = self._html(path)
        block = html.split('class="supporters-list"', 1)[1].split('</ol>', 1)[0]
        return [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', item)).strip()
                for item in block.split('<li>')[1:]]

    def test_most_coffees_come_first_and_ties_go_to_the_earliest(self):
        _row(_account('fern', 'Fernleaf'), 3, datetime.date(2026, 12, 5), show_on_list=True)
        _row(_account('moss', 'Mossleaf'), 12, datetime.date(2026, 12, 9), show_on_list=True)
        _row(_account('ivy', 'Ivyleaf'), 3, datetime.date(2026, 11, 2), show_on_list=True)
        self.assertEqual(['Mossleaf 12 coffees', 'Ivyleaf 3 coffees', 'Fernleaf 3 coffees'],
                         self._entries())

    def test_a_supporter_is_anonymous_until_they_opt_in(self):
        hidden = _account('reed', 'Reedleaf')
        _row(hidden, 5)
        html = self._html()
        self.assertNotIn('Reedleaf', html)
        self.assertEqual(['Anonymous 5 coffees'], self._entries())
        Supporter.objects.filter(user=hidden).update(show_on_list=True)
        self.assertEqual(['Reedleaf 5 coffees'], self._entries())
        self.assertIn('href="/user/Reedleaf/"', self._html())

    def test_an_opted_in_address_never_shows(self):
        address = _account('sage@example.test')
        emptied = _account('thyme@example.test', alias='')
        for user in (address, emptied):
            _row(user, 2, show_on_list=True)
        html = self._html()
        self.assertNotIn('@example.test', html)
        self.assertIn('Player%d' % address.pk, html)
        self.assertIn('Player%d' % emptied.pk, html)
        self.assertNotIn('href="/user/Player', html)

    def test_a_donor_without_an_account_shows_as_anonymous_with_no_badge(self):
        Supporter.objects.create(user=None, coffees=7, since=datetime.date(2026, 12, 1),
                                 show_badge=True, show_on_list=True)
        self.assertEqual(['Anonymous 7 coffees'], self._entries())
        self.assertNotIn('fm-supporter-badge', self._html())

    def test_an_ended_support_leaves_the_list(self):
        yesterday = timezone.localdate() - datetime.timedelta(days=1)
        _row(_account('rue', 'Rueleaf'), 9, until=yesterday, show_on_list=True)
        _row(_account('dill', 'Dillleaf'), 1, until=timezone.localdate(), show_on_list=True)
        self.assertEqual(['Dillleaf 1 coffee'], self._entries())

    def test_the_count_takes_each_languages_plural(self):
        _row(_account('balm', 'Balmleaf'), 1)
        _row(_account('mint', 'Mintleaf'), 12)
        expected = {'/supporters/': ['Anonymous 12 coffees', 'Anonymous 1 coffee'],
                    '/fr/supporters/': ['Anonyme 12 cafés', 'Anonyme 1 café'],
                    '/es/supporters/': ['Anónimo 12 cafés', 'Anónimo 1 café'],
                    '/pt/supporters/': ['Anônimo 12 cafés', 'Anônimo 1 café'],
                    '/de/supporters/': ['Anonym 12 Kaffees', 'Anonym 1 Kaffee']}
        for path, entries in expected.items():
            with self.subTest(path=path):
                self.assertEqual(entries, self._entries(path))

    def test_a_social_account_without_an_alias_shows_its_handle_not_its_username(self):
        missing = _account('jane.sorrel.private')
        emptied = _account('john.sorrel.private', alias='')
        for user in (missing, emptied):
            UserSocialAuth.objects.create(user=user, provider='google-oauth2', uid='uid-%d' % user.pk)
            _row(user, 2, show_on_list=True)
        html = self._html()
        self.assertNotIn('sorrel.private', html)
        self.assertEqual(['Player%d 2 coffees' % missing.pk, 'Player%d 2 coffees' % emptied.pk],
                         self._entries())
        for user in (missing, emptied):
            self.assertEqual('Player%d' % user.pk, supporters.public_name(user))
            self.assertEqual(user, supporters.find_account('Player%d' % user.pk))

    def test_a_name_links_only_to_its_owners_own_profile(self):
        plain = _account('Tansyleaf')
        shadowed = _account('Yarrowleaf')
        _account('other', alias='yarrowleaf')
        for user in (plain, shadowed, _account('up', 'Élodie')):
            _row(user, 1, show_on_list=True)
        linked = {entry['name']: entry['linked'] for entry in supporters.thanks_list()}
        self.assertEqual({'Tansyleaf': True, 'Yarrowleaf': False, 'Élodie': True}, linked)
        for row in Supporter.objects.select_related('user'):
            name = supporters.public_name(row.user)
            with self.subTest(name=name):
                self.assertEqual(linked[name], _resolve_user(name) == row.user)

    def test_the_list_costs_the_same_queries_for_one_or_twenty_names(self):
        counts = []
        for start, stop in ((0, 2), (2, 20)):
            for number in range(start, stop):
                alias = 'Leaf%d' % number if number % 2 else None
                _row(_account('leaf-account-%d' % number, alias), 1, show_on_list=True)
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(stop, len(supporters.thanks_list()))
            counts.append(len(queries))
        self.assertEqual(counts[0], counts[1])

    def test_robots_may_follow_the_page_but_not_index_it(self):
        self.assertIn('content="noindex, follow"', self._html())

    def test_an_empty_list_says_so(self):
        html = self._html()
        self.assertIn('Nobody on the list yet.', html)
        self.assertNotIn('supporters-list"', html)

    def test_the_support_page_links_the_list(self):
        self.assertIn('href="/supporters/"', self._html('/support/'))
        self.assertIn('href="/fr/supporters/"', self._html('/fr/support/'))

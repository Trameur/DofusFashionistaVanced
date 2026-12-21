# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Supporter badge follows the flag: shown once flagged, gone when expired, hidden or never set."""
import datetime
import pickle

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from chardata.models import BuildComment, Char, Supporter, UserAlias
from chardata.util import shared_build_path

BADGE = 'class="fm-supporter-badge"'


def _solution():
    from fashionistapulp.modelresult import ModelResultMinimal
    entry = {
        'options': {'ap_exo': False, 'mp_exo': False},
        'origin': 'generated',
        'char_level': 200,
        'base_stats_by_attr': {'Vitality': 0, 'Wisdom': 0, 'Strength': 0,
                               'Intelligence': 0, 'Chance': 0, 'Agility': 0},
        'locked_equips': {},
    }
    return pickle.dumps(ModelResultMinimal({}, entry, {}))


def _account(name):
    user = User.objects.create_user(name, '%s@example.test' % name, 'pw-42-solid')
    UserAlias.objects.create(user=user, alias=name)
    return user


def _build(owner, name='Gilded'):
    return Char.objects.create(
        name=name, char_name=name, char_class='Cra', char_build='Str', level=200,
        minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'',
        inclusions=b'', exclusions=b'', minimal_solution=_solution(),
        owner=owner, link_shared=True)


class _Pages(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.donor = _account('Goldleaf')
        self.build = _build(self.donor)
        BuildComment.objects.create(user=self.donor, build=self.build, content='first note')

    def _html(self, path):
        response = self.client.get(path, follow=True)
        self.assertEqual(200, response.status_code, path)
        return response.content.decode('utf-8', 'replace')

    def _profile(self):
        return self._html('/user/Goldleaf/')

    def _build_page(self):
        return self._html(shared_build_path(self.build))

    def _gallery(self):
        return self._html('/sharedbuilds/')

    def _places(self):
        return {'profile': self._profile(), 'build page': self._build_page(),
                'gallery': self._gallery()}


class AFlaggedAccountShowsTheBadgeTests(_Pages):

    def setUp(self):
        super().setUp()
        Supporter.objects.create(user=self.donor, since=datetime.date(2026, 12, 1))

    def test_the_badge_is_on_the_profile_the_build_page_and_the_gallery(self):
        for place, html in self._places().items():
            with self.subTest(place=place):
                self.assertIn(BADGE, html)

    def test_the_build_page_shows_it_by_the_name_and_on_the_comment(self):
        html = self._build_page()
        comments = html[html.index('id="comments_list"'):]
        self.assertIn(BADGE, comments[:comments.index('</ul>')])
        self.assertGreaterEqual(html.count(BADGE), 3)

    def test_the_profile_says_since_when(self):
        self.assertIn('Supporter since December 2026', self._profile())

    def test_a_comment_posted_by_a_supporter_comes_back_flagged(self):
        self.client.force_login(self.donor)
        answer = self.client.post('/postcomment/%d/' % self.build.id,
                                  {'content': 'thanks for the tool'}).json()
        self.assertTrue(answer['comment']['supporter'])

    def test_the_badge_reads_in_french(self):
        html = self._html('/fr/user/Goldleaf/')
        self.assertIn('>Soutien</span>', html)


class NoBadgeWithoutAnActiveFlagTests(_Pages):

    def _assert_no_badge_anywhere(self):
        for place, html in self._places().items():
            with self.subTest(place=place):
                self.assertNotIn(BADGE, html)
        self.assertNotIn('Supporter since', self._profile())

    def test_an_account_never_flagged_shows_none(self):
        self._assert_no_badge_anywhere()

    def test_an_expired_flag_shows_none(self):
        Supporter.objects.create(user=self.donor, since=datetime.date(2025, 1, 1),
                                 until=timezone.localdate() - datetime.timedelta(days=1))
        self._assert_no_badge_anywhere()

    def test_a_donor_who_hid_the_badge_shows_none(self):
        Supporter.objects.create(user=self.donor, since=datetime.date(2026, 12, 1),
                                 show_badge=False)
        self._assert_no_badge_anywhere()

    def test_a_comment_from_someone_else_carries_no_badge(self):
        Supporter.objects.create(user=self.donor, since=datetime.date(2026, 12, 1))
        stranger = _account('Plainleaf')
        self.client.force_login(stranger)
        answer = self.client.post('/postcomment/%d/' % self.build.id,
                                  {'content': 'nice set'}).json()
        self.assertFalse(answer['comment']['supporter'])


class TheDonorCanHideTheBadgeTests(_Pages):

    def setUp(self):
        super().setUp()
        Supporter.objects.create(user=self.donor, since=datetime.date(2026, 12, 1))
        self.client.force_login(self.donor)

    def test_the_settings_page_offers_the_switch_to_a_supporter_only(self):
        self.assertIn('name="supporter_badge"', self._html('/settings/'))
        self.client.force_login(_account('Plainleaf'))
        self.assertNotIn('name="supporter_badge"', self._html('/settings/'))

    def test_unticking_the_switch_hides_the_badge_everywhere(self):
        self.client.post('/settings/save/', {'from_page': '1', 'supporter_badge': '0'})
        self.assertFalse(Supporter.objects.get(user=self.donor).show_badge)
        self.client.logout()
        for place, html in self._places().items():
            with self.subTest(place=place):
                self.assertNotIn(BADGE, html)

    def test_ticking_it_again_brings_it_back(self):
        self.client.post('/settings/save/', {'from_page': '1', 'supporter_badge': '0'})
        self.client.post('/settings/save/', {'from_page': '1', 'supporter_badge': '1'})
        self.assertTrue(Supporter.objects.get(user=self.donor).show_badge)

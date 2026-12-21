# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An account without an alias shows its default public name everywhere, never its private username."""
from django.contrib.auth.models import AnonymousUser, User
from django.core.cache import cache
from django.test import TestCase
from social_django.models import UserSocialAuth

from chardata.comment_view import get_comments_for_build
from chardata.data_versions import current_data_version
from chardata.encoded_char_id import encode_char_id
from chardata.home_view import _score_featured_builds
from chardata.models import BuildComment, Char, UserAlias, UserFollow, public_handle
from chardata.tests_a_supporter_badge_shows_only_for_an_active_flagged_account import _build

LOCAL_PART = 'jeanne.durand'


class EveryPublicDoorShowsThePublicNameTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.owner = User.objects.create_user(LOCAL_PART, LOCAL_PART + '@example.test')
        UserSocialAuth.objects.create(user=self.owner, provider='google-oauth2', uid='1')
        self.build = _build(self.owner, 'Moss')
        self.handle = public_handle(self.owner.pk)
        self.assertFalse(UserAlias.objects.filter(user=self.owner).exists())

    def _assert_only_the_handle(self, text):
        self.assertIn(self.handle, text)
        self.assertNotIn(LOCAL_PART, text)

    def _page(self, path):
        answer = self.client.get(path)
        self.assertEqual(200, answer.status_code)
        return answer.content.decode('utf-8')

    def test_the_gallery(self):
        self._assert_only_the_handle(self._page('/sharedbuilds/'))

    def test_the_followed_builds(self):
        reader = User.objects.create_user('reader', 'reader@example.test', 'pw')
        UserFollow.objects.create(follower=reader, followed=self.owner)
        self.client.force_login(reader)
        self._assert_only_the_handle(self._page('/feed/'))

    def test_the_home_page(self):
        Char.objects.filter(pk=self.build.pk).update(
            solved_version=current_data_version('dofus3'))
        self._assert_only_the_handle(repr(_score_featured_builds('dofus3')))

    def test_the_api(self):
        for path in ('/api/v1/shared-builds/', '/api/v1/tier-list/',
                     '/api/v1/shared-builds/%s/' % encode_char_id(self.build.pk)):
            with self.subTest(path=path):
                self._assert_only_the_handle(self._page(path))

    def test_the_comments(self):
        BuildComment.objects.create(build=self.build, user=self.owner, content='Nice')
        shown = get_comments_for_build(self.build, AnonymousUser())
        self._assert_only_the_handle(repr(shown))

    def test_a_password_account_keeps_its_username_and_an_alias_wins(self):
        _build(User.objects.create_user('plainfern', 'plain@example.test', 'pw'), 'Fern')
        named = User.objects.create_user('hiddenoak', 'oak@example.test', 'pw')
        UserAlias.objects.create(user=named, alias='Oakname')
        _build(named, 'Oak')
        html = self._page('/sharedbuilds/')
        self.assertIn('plainfern', html)
        self.assertIn('Oakname', html)
        self.assertNotIn('hiddenoak', html)

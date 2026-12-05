# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every old settings page answers 302 to its section of the build details page, after the access check."""
import pickle

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import translation

from chardata.models import Char, CharBaseStats
from fashionistapulp.game_versions import GAME_VERSIONS, version_keys
from fashionistapulp.structure import set_current_game_version

OLD_PAGES = (
    ('stats', 'weights'),
    ('min_stats', 'minimums'),
    ('options', 'options'),
    ('setup', 'characteristics'),
    ('initbasestats', 'characteristics'),
    ('inclusions', 'locks'),
    ('exclusions', 'forbids'),
    ('wizard', ''),
)

LANGUAGE_PREFIXES = ('', '/fr', '/es', '/pt', '/de')


def version_prefix(version):
    return '' if version == 'dofus3' else '/' + GAME_VERSIONS[version].prefix


def a_build(owner, version):
    return Char.objects.create(
        name='Redirected', char_name='redirected', char_class='Iop', char_build='build', level=200,
        minimum_stats=pickle.dumps({'Vitality': 100}), minimum_crits=b'',
        stats_weight=pickle.dumps({"vit": 1}), options=pickle.dumps({}),
        inclusions=pickle.dumps({}), exclusions=pickle.dumps([]),
        owner=owner, link_shared=False, game_version=version)


def stored(char):
    return (Char.objects.filter(pk=char.pk).values().get(),
            sorted(CharBaseStats.objects.filter(char=char).values_list('stat', 'total_value')))


class TheOldPagesRedirectTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user('old-pages', 'old-pages@test.local', 'pw-old-pages-8')
        cls.stranger = User.objects.create_user('old-pages-stranger', 'stranger@test.local', 'pw-stranger-8')
        cls.builds = {version: a_build(cls.owner, version) for version in version_keys()}

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.addCleanup(translation.activate, 'en')

    def get(self, path):
        return self.client.get(path)

    def test_every_old_page_answers_302_to_its_anchor_in_every_version_and_language(self):
        self.client.force_login(self.owner)
        for version, char in self.builds.items():
            for language in LANGUAGE_PREFIXES:
                base = language + version_prefix(version)
                for route, anchor in OLD_PAGES:
                    with self.subTest(version=version, language=language, route=route):
                        response = self.get('%s/%s/%d/' % (base, route, char.pk))
                        self.assertEqual(302, response.status_code)
                        wanted = '%s/project/%d/' % (base, char.pk) + ('#' + anchor if anchor else '')
                        self.assertEqual(wanted, response['Location'])

    def test_the_redirect_is_never_stored_by_a_cache(self):
        self.client.force_login(self.owner)
        char = self.builds['retro']
        for route, _anchor in OLD_PAGES:
            with self.subTest(route=route):
                response = self.get('/fr/retro/%s/%d/' % (route, char.pk))
                self.assertIn('no-store', response['Cache-Control'])
                self.assertIn('private', response['Cache-Control'])

    def test_a_stranger_still_gets_403_and_no_location(self):
        for who in (self.stranger, None):
            if who is None:
                self.client.logout()
            else:
                self.client.force_login(who)
            for version in ('dofus3', 'retro'):
                char = self.builds[version]
                for route, _anchor in OLD_PAGES:
                    with self.subTest(who=who and who.username, version=version, route=route):
                        response = self.get('%s/%s/%d/' % (version_prefix(version), route, char.pk))
                        self.assertEqual(403, response.status_code)
                        self.assertFalse(response.has_header('Location'))

    def test_a_build_of_another_version_is_404(self):
        self.client.force_login(self.owner)
        char = self.builds['retro']
        for route, _anchor in OLD_PAGES:
            with self.subTest(route=route):
                self.assertEqual(404, self.get('/%s/%d/' % (route, char.pk)).status_code)

    def test_a_deleted_build_is_refused(self):
        self.client.force_login(self.owner)
        char = a_build(self.owner, 'dofus3')
        Char.objects.filter(pk=char.pk).update(deleted=True)
        for route, _anchor in OLD_PAGES:
            with self.subTest(route=route):
                self.assertEqual(403, self.get('/%s/%d/' % (route, char.pk)).status_code)

    def test_following_the_redirect_writes_nothing(self):
        self.client.force_login(self.owner)
        for version in ('dofus3', 'touch', 'retro'):
            char = self.builds[version]
            before = stored(char)
            for route, _anchor in OLD_PAGES:
                with self.subTest(version=version, route=route):
                    set_current_game_version(version)
                    response = self.client.get('%s/%s/%d/' % (version_prefix(version), route, char.pk),
                                               follow=True)
                    self.assertEqual(200, response.status_code)
                    self.assertEqual(before, stored(char))

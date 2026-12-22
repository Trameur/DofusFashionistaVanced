# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""HIDE_CAUGHT_UP_BETAS: a beta that is not ahead of its live game answers at its address but no menu or list names it."""
import re

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings

from chardata import fashionista_build, readable_versions, version_copy
from chardata.anon_projects import SESSION_KEY
from chardata.context_processors import listed_game_versions, switcher_groups
from chardata.data_versions import indexed_versions, is_listed, listed_versions, steps_aside
from chardata.guides_content import guide_canonical_version, GUIDES
from chardata.models import Char
from fashionistapulp.game_versions import main_of, switcher_order, version_keys

BETAS = tuple(key for key in version_keys() if steps_aside(key))
LIVE = tuple(key for key in version_keys() if key not in BETAS)


def stamped(beta_stamp, live_stamp='1.10.0'):
    return dict(settings.SITE_VERSIONS, **{key: beta_stamp for key in BETAS},
                **{main_of(key): live_stamp for key in BETAS})


BEHIND = stamped('1.9.0')
EQUAL = stamped('1.10.0')
AHEAD = stamped('1.11.0')


def named_in_the_switcher(page):
    return set(re.findall(r'<a [^>]*data-version="(\w+)"', page))


class TheSettingAndTheStampsDecideTests(SimpleTestCase):

    def test_hidden_while_behind_or_equal_and_listed_once_ahead(self):
        for hide in (True, False):
            for versions, ahead in ((BEHIND, False), (EQUAL, False), (AHEAD, True)):
                with self.subTest(hide=hide, versions=versions), \
                        override_settings(HIDE_CAUGHT_UP_BETAS=hide, SITE_VERSIONS=versions):
                    for beta in BETAS:
                        self.assertEqual(ahead or not hide, is_listed(beta))
                    self.assertEqual(list(LIVE), [key for key in listed_versions(version_keys()) if key in LIVE])

    def test_hidden_is_the_default(self):
        self.assertIs(True, settings.HIDE_CAUGHT_UP_BETAS)
        with override_settings(SITE_VERSIONS=BEHIND):
            del settings.HIDE_CAUGHT_UP_BETAS
            self.assertFalse(is_listed(BETAS[0]))

    def test_a_beta_whose_stamp_cannot_be_read_is_not_listed(self):
        for stamp in ('', 'soon'):
            with self.subTest(stamp=stamp), override_settings(SITE_VERSIONS=stamped(stamp)):
                self.assertEqual([False] * len(BETAS), [is_listed(beta) for beta in BETAS])
                self.assertEqual(list(LIVE), indexed_versions(version_keys()))

    def test_every_list_follows_it(self):
        for versions, listed in ((BEHIND, False), (AHEAD, True)):
            with override_settings(SITE_VERSIONS=versions):
                lists = {
                    'switcher': [row['key'] for group in switcher_groups() for row in group['members']],
                    'listed': [key for key, _label in listed_game_versions()],
                    'readable': readable_versions.readable_keys(),
                }
                for beta in BETAS:
                    lists['copies of ' + main_of(beta)] = [
                        target['key'] for target in version_copy.copy_targets(main_of(beta))]
                message = fashionista_build.message('unknown_game')
            for name, keys in lists.items():
                with self.subTest(name=name, listed=listed):
                    wanted = set(BETAS) if not name.startswith('copies') else {
                        beta for beta in BETAS if name.endswith(' ' + main_of(beta))}
                    self.assertEqual(wanted if listed else set(), set(keys) & set(BETAS))
            self.assertEqual(listed, 'touchbeta' in message)

    def test_a_guide_never_names_a_beta_that_steps_aside_as_its_canonical(self):
        for versions in (BEHIND, AHEAD):
            with override_settings(SITE_VERSIONS=versions):
                for key in GUIDES:
                    for version in LIVE:
                        with self.subTest(guide=key, version=version):
                            self.assertNotIn(guide_canonical_version(key, version), BETAS)


class ThePagesFollowItTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def _page(self, url):
        response = self.client.get(url)
        self.assertEqual(200, response.status_code, url)
        return response.content.decode('utf-8')

    def test_the_live_pages_name_the_betas_only_when_listed(self):
        for hide, versions, listed in ((True, BEHIND, False), (True, AHEAD, True), (False, BEHIND, True)):
            with override_settings(HIDE_CAUGHT_UP_BETAS=hide, SITE_VERSIONS=versions):
                for path in ('/', '/touch/', '/retro/setup/', '/touch/encyclopedia/', '/faq/'):
                    with self.subTest(hide=hide, listed=listed, path=path):
                        cache.clear()
                        page = self._page(path)
                        found = named_in_the_switcher(page)
                        self.assertEqual(set(BETAS) if listed else set(), found & set(BETAS))
                        self.assertLessEqual(set(LIVE), found)
                        if not listed:
                            for beta in BETAS:
                                self.assertNotIn('/%s/' % beta, page)

    def test_a_hidden_beta_answers_shows_its_note_and_stays_in_its_own_switcher(self):
        with override_settings(SITE_VERSIONS=BEHIND):
            for beta in BETAS:
                for path in ('', 'setup/', 'encyclopedia/', 'sharedbuilds/', 'loadprojects/', 'forgemagie/'):
                    with self.subTest(beta=beta, path=path):
                        page = self._page('/%s/%s' % (beta, path))
                        self.assertEqual({beta}, named_in_the_switcher(page) & set(BETAS))
                        self.assertIn('caught-up-note', page)


class ABuildOnAHiddenBetaStaysWithItsOwnerTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.owner = User.objects.create_user('owner', password='x')

    def _build(self, version, owner=None, **fields):
        return Char.objects.create(name='Mine', char_name='Mine', char_class='Iop', level=50, owner=owner,
                                   game_version=version, minimal_solution=b'', link_shared=False, **fields)

    def _links(self, url='/loadprojects/'):
        response = self.client.get(url)
        self.assertEqual(200, response.status_code)
        return re.findall(r'unlisted-builds[^>]*>\s*<a href="?([^">]+)', response.content.decode('utf-8'))

    def test_the_owner_finds_a_link_from_every_other_version(self):
        for beta in BETAS:
            self._build(beta, self.owner)
        self.client.force_login(self.owner)
        with override_settings(SITE_VERSIONS=BEHIND):
            for path in ('/loadprojects/', '/retro/loadprojects/'):
                self.assertEqual(['/%s/loadprojects/' % beta for beta in BETAS], self._links(path))
            self.assertEqual(['/%s/loadprojects/' % beta for beta in BETAS[1:]],
                             self._links('/%s/loadprojects/' % BETAS[0]))
            self.assertIn('Mine', self.client.get('/%s/loadprojects/' % BETAS[0]).content.decode('utf-8'))
        with override_settings(SITE_VERSIONS=AHEAD):
            self.assertEqual([], self._links())

    def test_a_guest_finds_theirs(self):
        char = self._build(BETAS[0])
        session = self.client.session
        session[SESSION_KEY] = {BETAS[0]: char.pk}
        session.save()
        with override_settings(SITE_VERSIONS=BEHIND):
            self.assertEqual(['/%s/loadprojects/' % BETAS[0]], self._links())

    def test_a_deleted_build_and_the_build_of_another_leave_no_link(self):
        self._build(BETAS[0], self.owner, deleted=True)
        self._build(BETAS[0], User.objects.create_user('other', password='x'))
        self.client.force_login(self.owner)
        with override_settings(SITE_VERSIONS=BEHIND):
            self.assertEqual([], self._links())

    def test_the_build_opens_for_its_owner_whatever_the_stamps(self):
        self.client.force_login(self.owner)
        for beta in BETAS:
            char = self._build(beta, self.owner)
            for versions in (BEHIND, EQUAL, AHEAD):
                with self.subTest(beta=beta), override_settings(SITE_VERSIONS=versions):
                    response = self.client.get('/%s/setup/%d/' % (beta, char.pk), follow=True)
                    self.assertEqual(200, response.status_code)
                    self.assertTrue(response.redirect_chain[-1][0].startswith('/%s/' % beta), response.redirect_chain)
                    self.assertIn(str(char.pk), response.redirect_chain[-1][0])

    def test_the_link_is_written_in_every_language(self):
        self._build(BETAS[0], self.owner)
        self.client.force_login(self.owner)
        texts = set()
        with override_settings(SITE_VERSIONS=BEHIND):
            for prefix in ('', '/fr', '/es', '/pt', '/de'):
                page = self.client.get(prefix + '/loadprojects/', follow=True).content.decode('utf-8')
                texts.add(re.search(r'unlisted-builds[^>]*>\s*<a [^>]*>(.*?)</a>', page, re.S).group(1))
        self.assertEqual(5, len(texts), texts)

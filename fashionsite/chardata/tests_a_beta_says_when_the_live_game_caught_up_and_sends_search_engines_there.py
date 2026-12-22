# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A beta whose data is not newer than the live game's says so, links to it and hands it the search engines; a beta ahead does neither."""
import re
import sqlite3

from django.conf import settings
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import translation

from chardata.borrowed_data import BORROWERS, lender
from chardata.context_processors import caught_up_note, switcher_member
from chardata.data_versions import indexed_versions, live_caught_up_with, steps_aside
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.game_versions import is_beta, main_of, version_keys
from fashionsite import urls

BETAS = tuple(key for key in version_keys() if steps_aside(key))
SITE = 'https://dofusfashionista.gg'
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


def stamps(beta, beta_stamp, live_stamp):
    return dict(settings.SITE_VERSIONS, **{beta: beta_stamp, main_of(beta): live_stamp})


def behind():
    """Every beta one patch behind its live game."""
    return dict(settings.SITE_VERSIONS, **{key: '1.9.0' for key in BETAS},
                **{main_of(key): '1.10.0' for key in BETAS})


def ahead():
    return dict(settings.SITE_VERSIONS, **{key: '1.10.0' for key in BETAS},
                **{main_of(key): '1.9.0' for key in BETAS})


def rows(version, query):
    connection = sqlite3.connect(get_items_db_path(version))
    try:
        return connection.execute(query).fetchall()
    finally:
        connection.close()


class TheTwoStampsDecideTests(SimpleTestCase):

    def test_a_beta_is_caught_up_when_its_stamp_is_not_above_the_live_one(self):
        for beta in BETAS:
            for beta_stamp, live_stamp, caught in (
                    ('1.75.0', '1.75.2', True), ('1.75.2', '1.75.2', True), ('1.9.9', '1.10.0', True),
                    ('1.75.3', '1.75.2', False), ('1.10.0', '1.9.9', False), ('3.8.8.17', '3.8.4.9', False),
                    ('1.76', '1.75.2', False), ('1.76.0', '1.76', True), ('1.76', '1.76.0', True),
                    ('1.76.0.1', '1.76', False), ('', '1.75.2', False), ('1.75.0', '', False),
                    ('soon', '1.75.2', False)):
                with self.subTest(beta=beta, beta_stamp=beta_stamp, live_stamp=live_stamp), \
                        override_settings(SITE_VERSIONS=stamps(beta, beta_stamp, live_stamp)):
                    self.assertEqual(main_of(beta) if caught else None, live_caught_up_with(beta))

    def test_the_beta_of_dofus_3_never_steps_aside(self):
        with override_settings(SITE_VERSIONS=stamps('beta', '3.8.4.9', '3.8.4.9')):
            self.assertIsNone(live_caught_up_with('beta'))
            self.assertIn('beta', indexed_versions(version_keys()))
        self.assertEqual(('touchbeta', 'retrobeta'), BETAS)

    def test_a_live_version_is_never_caught_up(self):
        with override_settings(SITE_VERSIONS=behind()):
            for key in version_keys():
                if key not in BETAS:
                    self.assertIsNone(live_caught_up_with(key), key)


class ThePagesSayItTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def _page(self, url):
        response = self.client.get(url)
        self.assertEqual(200, response.status_code, url)
        return response.content.decode('utf-8')

    def test_a_beta_behind_shows_both_stamps_and_the_live_link_on_its_pages(self):
        with override_settings(SITE_VERSIONS=behind()):
            for beta in BETAS:
                live = '/' if main_of(beta) == 'dofus3' else '/%s/' % main_of(beta)
                for path in ('', 'setup/', 'encyclopedia/', 'sharedbuilds/', 'guides/', 'faq/'):
                    with self.subTest(beta=beta, path=path):
                        page = self._page('/%s/%s' % (beta, path))
                        note = re.search(r'<p class="caught-up-note".*?</p>', page, re.S)
                        self.assertIsNotNone(note)
                        self.assertIn('1.10.0', note.group(0))
                        self.assertIn('1.9.0', note.group(0))
                        self.assertIn('href="%s%s"' % (live, path), note.group(0))

    def test_a_beta_ahead_and_every_live_version_show_no_note(self):
        with override_settings(SITE_VERSIONS=ahead()):
            for key in version_keys():
                with self.subTest(version=key):
                    page = self._page('/' if key == 'dofus3' else '/%s/' % key)
                    self.assertNotIn('caught-up-note', page)
                    self.assertNotIn('version-caught-up', page)

    def test_a_switcher_that_keeps_them_marks_only_the_betas_behind(self):
        with override_settings(SITE_VERSIONS=behind(), HIDE_CAUGHT_UP_BETAS=False):
            page = self._page('/')
            marked = {key for key in version_keys() if switcher_member(key)['caught_up']}
            for key in version_keys():
                row = re.search(r'<a [^>]*data-version="%s"[^>]*>.*?</a>' % key, page, re.S).group(0)
                with self.subTest(version=key):
                    self.assertEqual(key in BETAS, 'version-caught-up' in row)
                    self.assertEqual(key in BETAS, 'the live game has caught up' in row)
        self.assertEqual(set(BETAS), marked)

    def test_the_note_is_written_in_every_language(self):
        seen = set()
        with override_settings(SITE_VERSIONS=behind()):
            for language in LANGUAGES:
                prefix = '' if language == 'en' else '/' + language
                page = self._page('%s/%s/' % (prefix, BETAS[-1]))
                note = re.search(r'<p class="caught-up-note"[^>]*>(.*?)<a', page, re.S).group(1)
                self.assertNotIn('\u2014', note)
                self.assertNotIn('\u2013', note)
                seen.add(note)
        self.assertEqual(len(LANGUAGES), len(seen))

    def test_the_note_names_the_live_game_in_the_page_language(self):
        with override_settings(SITE_VERSIONS=behind()), translation.override('fr'):
            for beta in BETAS:
                self.assertEqual(main_of(beta), caught_up_note(beta)['key'])
                self.assertTrue(caught_up_note(beta)['name'].startswith('Dofus'))


class SearchEnginesGoToTheLiveGameTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def _head(self, url, reader='en'):
        response = self.client.get(url, headers={'accept-language': reader})
        self.assertEqual(200, response.status_code, url)
        page = response.content.decode('utf-8')
        canonical = re.search(r'<link[^>]*rel="canonical"[^>]*>', page)
        robots = re.search(r'<meta[^>]*name="robots"[^>]*>', page)
        return (re.search(r'href="([^"]+)"', canonical.group(0)).group(1) if canonical else None,
                bool(robots and 'noindex' in robots.group(0)), 'hreflang="fr"' in page)

    def test_a_hub_of_a_beta_behind_names_the_live_hub(self):
        with override_settings(SITE_VERSIONS=behind()):
            for beta in BETAS:
                live = '' if main_of(beta) == 'dofus3' else '/' + main_of(beta)
                for language in ('', '/fr'):
                    for path in ('', 'setup/', 'encyclopedia/', 'encyclopedia/sets/', 'encyclopedia/monsters/',
                                 'sharedbuilds/', 'forgemagie/', 'import/text/'):
                        with self.subTest(beta=beta, language=language, path=path):
                            canonical, noindex, hreflang = self._head('%s/%s/%s' % (language, beta, path))
                            self.assertEqual('%s%s%s/%s' % (SITE, language, live, path), canonical)
                            self.assertFalse(noindex)
                            self.assertFalse(hreflang)

    def test_a_hub_of_a_beta_behind_names_the_live_hub_whatever_the_reader_language(self):
        with override_settings(SITE_VERSIONS=behind()):
            for beta in BETAS:
                for reader in ('fr', 'es', 'pt', 'de'):
                    for path in ('setup/', 'encyclopedia/sets/', 'sharedbuilds/'):
                        with self.subTest(beta=beta, reader=reader, path=path):
                            canonical, noindex, _hreflang = self._head('/%s/%s' % (beta, path), reader)
                            self.assertEqual('%s/%s/%s' % (SITE, main_of(beta), path), canonical)
                            self.assertFalse(noindex)

    def test_a_hub_of_a_beta_ahead_keeps_its_own_address(self):
        with override_settings(SITE_VERSIONS=ahead()):
            for beta in BETAS:
                for path in ('', 'encyclopedia/', 'sharedbuilds/'):
                    with self.subTest(beta=beta, path=path):
                        canonical, noindex, hreflang = self._head('/%s/%s' % (beta, path))
                        self.assertEqual('%s/%s/%s' % (SITE, beta, path), canonical)
                        self.assertFalse(noindex)
                        self.assertTrue(hreflang)

    def test_a_set_a_monster_and_an_item_of_a_beta_behind_name_a_page_outside_the_beta(self):
        with override_settings(SITE_VERSIONS=behind()):
            for beta in BETAS:
                item = rows(beta, "SELECT ankama_type, ankama_id FROM items WHERE COALESCE(removed, 0) = 0 "
                                  "AND ankama_type = 'equipment' AND ankama_id > 100 AND level > 20 ORDER BY id LIMIT 1")[0]
                set_id = rows(beta, 'SELECT item_set FROM items WHERE item_set IS NOT NULL AND COALESCE(removed, 0) = 0 '
                                    'ORDER BY id LIMIT 1')[0][0]
                monster = rows(beta, 'SELECT MIN(monster_ankama_id) FROM monster_names')[0][0]
                for path in ('item/%s/%d-x/' % item, 'set/%d-x/' % set_id, 'monster/%d-x/' % monster):
                    with self.subTest(beta=beta, path=path):
                        found = self.client.get('/%s/encyclopedia/%s' % (beta, path), follow=True)
                        url = found.redirect_chain[-1][0] if found.redirect_chain else '/%s/encyclopedia/%s' % (beta, path)
                        canonical, noindex, _hreflang = self._head(url)
                        self.assertFalse(noindex)
                        self.assertNotIn('/%s/' % beta, canonical)
                        self.assertIn('/encyclopedia/%s/' % path.split('/')[0], canonical)
                        self.assertEqual(200, self.client.get(canonical[len(SITE):]).status_code)

    def test_a_set_and_a_monster_shared_by_a_beta_ahead_and_its_live_game_name_the_live_page(self):
        with override_settings(SITE_VERSIONS=ahead()):
            for beta in BETAS:
                query = 'SELECT DISTINCT monster_ankama_id FROM monster_names ORDER BY 1'
                monster = min({row[0] for row in rows(beta, query)} & {row[0] for row in rows(main_of(beta), query)})
                query = 'SELECT DISTINCT item_set FROM items WHERE item_set IS NOT NULL AND COALESCE(removed, 0) = 0'
                set_id = min({row[0] for row in rows(beta, query)} & {row[0] for row in rows(main_of(beta), query)})
                for path in ('monster/%d-x/' % monster, 'set/%d-x/' % set_id):
                    with self.subTest(beta=beta, path=path):
                        url = '/%s/encyclopedia/%s' % (beta, path)
                        found = self.client.get(url, follow=True)
                        canonical, noindex, hreflang = self._head(
                            found.redirect_chain[-1][0] if found.redirect_chain else url)
                        self.assertTrue(canonical.startswith('%s/%s/encyclopedia/' % (SITE, main_of(beta))), canonical)
                        self.assertEqual((False, False), (noindex, hreflang))

    def test_a_piece_the_live_game_lacks_is_kept_out_of_the_index(self):
        with override_settings(SITE_VERSIONS=behind()):
            for beta in BETAS:
                live = {row[0] for row in rows(main_of(beta), "SELECT ankama_id FROM items WHERE ankama_type = 'equipment'")}
                own = [row[0] for row in rows(beta, "SELECT ankama_id FROM items WHERE ankama_type = 'equipment' "
                                                    "AND COALESCE(removed, 0) = 0") if row[0] not in live]
                for ankama_id in own[:2]:
                    with self.subTest(beta=beta, ankama_id=ankama_id):
                        url = '/%s/encyclopedia/item/equipment/%d-x/' % (beta, ankama_id)
                        found = self.client.get(url, follow=True)
                        if found.redirect_chain:
                            url = found.redirect_chain[-1][0]
                        canonical, noindex, _hreflang = self._head(url)
                        self.assertTrue(noindex or '/%s/' % beta not in canonical, (canonical, noindex))


class TheSitemapLeavesACaughtUpBetaOutTests(TestCase):

    def _built(self):
        saved, saved_items = dict(urls._SITEMAP_CACHES), dict(urls._SITEMAP_ITEM_CACHE)
        urls._SITEMAP_CACHES.clear()
        urls._SITEMAP_ITEM_CACHE.clear()
        try:
            return {name: build(urls.SITEMAP_BASE) for name, build in dict(urls.SITEMAP_SECTIONS).items()
                    if name in ('pages', 'items', 'sets', 'resources', 'monsters')}
        finally:
            for cached, kept in ((urls._SITEMAP_CACHES, saved), (urls._SITEMAP_ITEM_CACHE, saved_items)):
                cached.clear()
                cached.update(kept)

    def test_a_beta_ahead_is_listed_and_a_beta_behind_is_not(self):
        for versions, listed in ((behind(), False), (ahead(), True)):
            with override_settings(SITE_VERSIONS=versions):
                self.assertEqual(listed, set(BETAS) <= set(indexed_versions(version_keys())))
                built = self._built()
            for beta in BETAS:
                with self.subTest(beta=beta, listed=listed):
                    self.assertEqual(listed, any('/%s/' % beta in body for body in built.values()))
                    self.assertEqual(listed, '/%s/' % beta in built['pages'])
                    for catalogue in ('sets', 'resources', 'monsters'):
                        self.assertNotIn('/%s/' % beta, built[catalogue])
                    self.assertTrue(main_of(beta) == 'dofus3' or '/%s/' % main_of(beta) in built['pages'])


class BorrowedDataIsNamedTests(TestCase):

    def test_only_betas_borrow_and_always_from_their_live_game(self):
        for kind, borrowers in BORROWERS.items():
            for version in version_keys():
                with self.subTest(kind=kind, version=version):
                    self.assertEqual(main_of(version) if version in borrowers else None, lender(version, kind))
                    self.assertTrue(is_beta(version) or version not in borrowers)

    def test_a_borrowed_mount_drop_and_monster_name_their_source_and_the_live_page_does_not(self):
        dropped = rows('retrobeta', 'SELECT i.ankama_type, i.ankama_id FROM items i JOIN item_drops d '
                                    'ON d.item = i.id WHERE COALESCE(i.removed, 0) = 0 ORDER BY i.id LIMIT 1')[0]
        monster = rows('retrobeta', 'SELECT MIN(monster_ankama_id) FROM monster_grades')[0][0]
        mount = rows('touchbeta', "SELECT ankama_type, ankama_id FROM items WHERE ankama_type = 'mounts' "
                                  "AND COALESCE(removed, 0) = 0 ORDER BY id LIMIT 1")[0]
        for beta, path in (('retrobeta', 'item/%s/%d-x/' % dropped), ('retrobeta', 'monster/%d-x/' % monster),
                           ('touchbeta', 'item/%s/%d-x/' % mount)):
            for version in (beta, main_of(beta)):
                with self.subTest(version=version, path=path):
                    response = self.client.get('/%s/encyclopedia/%s' % (version, path), follow=True)
                    self.assertEqual(200, response.status_code)
                    page = response.content.decode('utf-8')
                    self.assertEqual(version == beta, 'class="borrowed-note"' in page)
                    if version == beta:
                        self.assertIn('Dofus %s' % ('Retro' if beta == 'retrobeta' else 'Touch'),
                                      re.search(r'<p class="borrowed-note">(.*?)</p>', page, re.S).group(1))

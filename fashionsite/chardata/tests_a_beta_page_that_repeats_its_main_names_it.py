# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import re
import sqlite3
from unittest import mock

from django.test import SimpleTestCase, TestCase

from chardata import version_content
from chardata.official_site import get_monster_link, get_resource_link, get_set_link
from chardata.version_content import _cached_page_digests, canonical_page_version
from fashionistapulp.fashionista_config import get_items_db_path
from fashionsite import urls

SITE = 'https://dofusfashionista.gg'


def _rows(version, query):
    conn = sqlite3.connect(get_items_db_path(version))
    try:
        return conn.execute(query).fetchall()
    finally:
        conn.close()


def _a_page(page):
    if page == 'set':
        set_id, name = _rows('beta', """
            SELECT s.id, s.name FROM sets s JOIN items i ON i.item_set = s.id
            WHERE COALESCE(i.removed, 0) = 0 GROUP BY s.id HAVING COUNT(*) > 2 ORDER BY 1 LIMIT 1""")[0]
        return set_id, get_set_link(set_id, name, 'beta')
    if page == 'monster':
        monster_id, name = _rows('beta', """
            SELECT n.monster_ankama_id, n.name FROM monster_names n
            JOIN resource_drops d ON d.monster_ankama_id = n.monster_ankama_id
            WHERE n.language = 'en' GROUP BY 1 HAVING COUNT(*) > 2 ORDER BY 1 LIMIT 1""")[0]
        return monster_id, get_monster_link(monster_id, name, 'beta')
    resource_id, name = _rows('beta', """
        SELECT n.ingredient_ankama_id, n.name FROM item_recipe_ingredient_names n
        JOIN item_recipes r ON r.ingredient_ankama_id = n.ingredient_ankama_id
                           AND r.ingredient_subtype = n.ingredient_subtype
        WHERE n.language = 'en' AND n.ingredient_subtype = 'resources'
        GROUP BY 1 HAVING COUNT(*) > 2 ORDER BY 1 LIMIT 1""")[0]
    return ('resources', resource_id), get_resource_link('resources', resource_id, name, 'beta')


class ABetaPageThatRepeatsItsMainNamesItTests(TestCase):

    def _digests(self, page, same):
        page_id = _a_page(page)[0]
        return mock.patch.object(
            version_content, '_cached_page_digests',
            side_effect=lambda version, _page: {page_id: 'a' if same or version == 'beta' else 'b'})

    def _head(self, path):
        answer = self.client.get(path, HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, answer.status_code, path)
        html = answer.content.decode('utf-8')
        canonical = re.search(r'<link[^>]*canonical[^>]*>', html).group(0)
        return re.search(r'href="([^"]*)"', canonical).group(1), 'hreflang=' in html

    def test_the_page_names_the_live_one_and_joins_no_language_group(self):
        for page in ('set', 'monster', 'resource'):
            with self.subTest(page=page), self._digests(page, same=True):
                path = _a_page(page)[1]
                self.assertEqual((SITE + path[len('/beta'):], False), self._head(path))

    def test_a_page_that_differs_stays_its_own(self):
        for page in ('set', 'monster', 'resource'):
            with self.subTest(page=page), self._digests(page, same=False):
                path = _a_page(page)[1]
                self.assertEqual((SITE + path, True), self._head(path))

    def test_only_the_page_that_differs_is_submitted(self):
        sections = {'set': 'sets', 'monster': 'monsters', 'resource': 'resources'}
        for page, section in sections.items():
            for same in (True, False):
                with self.subTest(page=page, same=same), self._digests(page, same), \
                        mock.patch.dict(urls._SITEMAP_CACHES, clear=True):
                    xml = self.client.get('/sitemap-%s.xml' % section).content.decode('utf-8')
                    path = _a_page(page)[1]
                    self.assertIn(SITE + path[len('/beta'):] + '<', xml)
                    self.assertEqual(not same, SITE + path + '<' in xml)


class WhatAPageShowsIsWhatIsComparedTests(SimpleTestCase):

    def test_two_reads_of_a_catalogue_agree(self):
        for page, digests in version_content._PAGE_DIGESTS.items():
            conn = sqlite3.connect(get_items_db_path('beta'))
            try:
                again = digests(conn.cursor())
            finally:
                conn.close()
            self.assertGreater(len(again), 500, page)
            self.assertEqual(_cached_page_digests('beta', page), again, page)

    def test_a_changed_row_changes_the_page_that_shows_it(self):
        def digests(page, change=None):
            conn = sqlite3.connect(':memory:')
            source = sqlite3.connect(get_items_db_path('dofus3'))
            try:
                source.backup(conn)
                if change:
                    self.assertGreater(conn.execute(change).rowcount, 0, change)
                return version_content._PAGE_DIGESTS[page](conn.cursor())
            finally:
                source.close()
                conn.close()

        monster_id, spell_id = _rows('dofus3', """
            SELECT s.monster_ankama_id, s.spell_ankama_id FROM monster_spells s
            JOIN monster_spell_damage d ON d.spell_ankama_id = s.spell_ankama_id
            JOIN resource_drops r ON r.monster_ankama_id = s.monster_ankama_id
            ORDER BY 1, 2 LIMIT 1""")[0]
        resource_id = _rows('dofus3', """
            SELECT r.ingredient_ankama_id FROM item_recipes r
            JOIN resource_drops d ON d.resource_ankama_id = r.ingredient_ankama_id
            WHERE r.ingredient_subtype = 'resources' ORDER BY 1 LIMIT 1""")[0][0]
        set_id, item_id = _rows('dofus3', """
            SELECT i.item_set, i.id FROM items i JOIN stats_of_item s ON s.item = i.id
            JOIN set_bonus b ON b.item_set = i.item_set
            WHERE COALESCE(i.removed, 0) = 0 ORDER BY 1, 2 LIMIT 1""")[0]
        changes = {
            ('monster', monster_id): (
                'UPDATE monster_spell_damage SET dice_num = dice_num + 1 WHERE spell_ankama_id = %d' % spell_id,
                'UPDATE monster_grades SET life_points = life_points + 1 WHERE monster_ankama_id = %d' % monster_id,
                'UPDATE resource_drops SET rate = rate + 1 WHERE monster_ankama_id = %d' % monster_id),
            ('resource', ('resources', resource_id)): (
                'UPDATE item_recipes SET quantity = quantity + 1 WHERE ingredient_ankama_id = %d' % resource_id,
                'UPDATE resource_drops SET rate = rate + 1 WHERE resource_ankama_id = %d' % resource_id),
            ('set', set_id): (
                'UPDATE set_bonus SET value = value + 1 WHERE item_set = %d' % set_id,
                'UPDATE stats_of_item SET value = value + 1 WHERE item = %d' % item_id),
        }
        for (page, page_id), queries in changes.items():
            before = digests(page)[page_id]
            for query in queries:
                with self.subTest(query=query):
                    self.assertNotEqual(before, digests(page, query)[page_id])

    def test_only_a_beta_is_compared(self):
        with mock.patch.object(version_content, '_cached_page_digests', return_value={7: 'a'}):
            self.assertEqual('dofus3', canonical_page_version('beta', 'monster', 7))
            for version in ('dofus3', 'dofus2', 'touch', 'retro'):
                self.assertEqual(version, canonical_page_version(version, 'monster', 7))

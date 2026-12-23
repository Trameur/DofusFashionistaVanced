# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A test or unfinished item of the game files has no page and no line on the site, while a build that wears it keeps it."""
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata.models import Char
from chardata.solution import get_solution, set_minimal_solution
from chardata.tests import itemscraper_module
from chardata.transcendence_card_fixtures import minimal_with
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.structure import get_structure, set_current_game_version
from fashionsite.urls import _sitemap_encyclopedia_items, _sitemap_encyclopedia_sets

PLACEHOLDERS = (8422, 12596, 18555, 18557, 18559, 19995, 21593)
PLACEHOLDER_SET = 415
CORRECTIONS = os.path.join(os.path.dirname(settings.BASE_DIR), 'itemscraper', 'item_corrections.json')


def _corrections():
    with open(CORRECTIONS, encoding='utf-8') as handle:
        return json.load(handle)


class ThePlaceholdersOfTouchBetaTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        cache.clear()
        self.structure = get_structure('touchbeta')
        self.items = [self.structure.get_item_by_ankama_id(ankama_id) for ankama_id in PLACEHOLDERS]

    def _page(self, item):
        type_name = self.structure.get_type_name_by_id(item.type)
        kind = 'pets' if type_name == 'Pet' else 'equipment'
        return '/touchbeta/encyclopedia/item/%s/%d-x/' % (kind, item.ankama_id)

    def test_each_is_kept_in_the_data_and_flagged(self):
        for item in self.items:
            self.assertTrue(item.removed, item.name)

    def test_the_corrections_name_each_of_them(self):
        hidden = {int(key) for key, fix in _corrections()['touchbeta'].items() if fix.get('hidden')}
        self.assertEqual(set(PLACEHOLDERS), hidden)

    def test_none_has_a_page_and_a_real_item_has(self):
        for item in self.items:
            self.assertEqual(404, self.client.get(self._page(item), follow=True).status_code, item.name)
        real = next(item for item in self.structure.get_available_items_list()
                    if self.structure.get_type_name_by_id(item.type) == 'Hat')
        self.assertEqual(200, self.client.get(self._page(real), follow=True).status_code)

    def test_the_set_of_placeholders_has_no_page_and_no_line(self):
        item_set = next(one for one in self.structure.get_sets_list() if one.ankama_id == PLACEHOLDER_SET)
        self.assertTrue(self.structure.is_hidden_set(item_set))
        self.assertEqual(404, self.client.get(
            '/touchbeta/encyclopedia/set/%d/' % PLACEHOLDER_SET, follow=True).status_code)
        self.assertNotIn(item_set.name, self.client.get(
            '/touchbeta/encyclopedia/sets/', {'search': 'Plantala'}).content.decode('utf-8'))

    def test_a_search_finds_none(self):
        for item in self.items:
            page = self.client.get('/touchbeta/encyclopedia/', {'search': item.name}).content.decode('utf-8')
            self.assertNotIn('/%d-' % item.ankama_id, page, item.name)

    def test_the_sitemap_lists_none(self):
        items = _sitemap_encyclopedia_items('https://x.test')
        for item in self.items:
            self.assertNotIn('/touchbeta/encyclopedia/item/equipment/%d-' % item.ankama_id, items)
        self.assertNotIn('/touchbeta/encyclopedia/set/%d' % PLACEHOLDER_SET,
                         _sitemap_encyclopedia_sets('https://x.test'))

    def test_the_forbid_page_and_the_solver_pool_offer_none(self):
        offered = set(self.structure.get_all_unique_items_ids_with_type())
        pool = {item.id for item in self.structure.get_available_items_list()}
        for item in self.items:
            self.assertNotIn(item.id, offered)
            self.assertNotIn(item.id, pool)

    def test_a_build_that_wears_one_still_shows_it_and_says_so(self):
        ring = next(item for item in self.items
                    if self.structure.get_type_name_by_id(item.type) not in ('Pet', 'Weapon'))
        slot = {'Ring': 'ring1', 'Dofus': 'dofus1'}.get(
            self.structure.get_type_name_by_id(ring.type),
            self.structure.get_type_name_by_id(ring.type).lower())
        owner = User.objects.create_user('wearer', 'w@x.test', 'pw-42-solid')
        set_current_game_version('touchbeta')
        char = Char.objects.create(owner=owner, name='Wears it', char_name='w', char_class='Cra', char_build='',
                                   level=200, game_version='touchbeta', link_shared=False, minimum_stats=b'',
                                   minimum_crits=b'', stats_weight=b'')
        set_minimal_solution(char, minimal_with({slot: ring.id}))
        worn = [one.name for one in get_solution(Char.objects.get(pk=char.pk)).item_list if one.item_added]
        self.assertEqual([ring.name], worn)
        self.client.force_login(owner)
        page = self.client.get('/touchbeta/solution/%d/' % char.id, HTTP_ACCEPT_LANGUAGE='en')
        self.assertContains(page, ring.name)


class TheHiddenCorrectionTests(SimpleTestCase):

    def setUp(self):
        self.module = itemscraper_module('store_item_corrections')

    def test_it_flags_the_item_once_and_touches_no_other(self):
        conn = sqlite3.connect(':memory:')
        self.addCleanup(conn.close)
        conn.executescript('CREATE TABLE stats (id INTEGER, key TEXT);'
                           'CREATE TABLE items (id INTEGER, ankama_id INTEGER, level INTEGER, removed INTEGER);'
                           'INSERT INTO items VALUES (1, 10, 5, NULL), (2, 11, 5, NULL), (3, 12, 5, 0);')
        fix = {'10': {'note': 'n', 'source': 's', 'hidden': True}, '12': {'note': 'n', 'source': 's', 'hidden': True}}
        self.assertEqual(2, self.module.apply_corrections(conn, fix))
        self.assertEqual([(1, 1), (2, None), (3, 1)],
                         conn.execute('SELECT id, removed FROM items ORDER BY id').fetchall())
        self.assertEqual(0, self.module.apply_corrections(conn, fix))

    def test_the_touch_corrections_hide_the_unfinished_item_of_the_live_game_on_any_of_its_data(self):
        corrections = _corrections()['touch']
        self.assertTrue(corrections['19995']['hidden'])
        with tempfile.TemporaryDirectory() as folder:
            path = shutil.copy(get_items_db_path('touch'), os.path.join(folder, 'touch.db'))
            with closing(sqlite3.connect(path)) as conn:
                self.module.apply_corrections(conn, corrections)
                self.assertEqual([(1,)], conn.execute(
                    'SELECT removed FROM items WHERE ankama_id = 19995').fetchall())

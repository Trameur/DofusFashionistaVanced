# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A pet and its fed forms are one drop on the monster list and on the monster page."""
import re
import sqlite3
from contextlib import closing

from django.test import TestCase

from chardata.encyclopedia_view import _build_monster_core, _get_monster_drop_previews
from fashionistapulp.fashionista_config import get_items_db_path


def _monsters_dropping_a_fed_pet(version):
    with closing(sqlite3.connect(get_items_db_path(version))) as connection:
        return connection.execute(
            'SELECT d.monster_ankama_id, MIN(i.id), i.ankama_id, COUNT(*) FROM item_drops d '
            'JOIN items i ON i.id = d.item WHERE COALESCE(i.removed, 0) = 0 '
            'GROUP BY d.monster_ankama_id, i.ankama_type, i.ankama_id '
            'HAVING COUNT(*) > 1').fetchall()


class FedPetDropTests(TestCase):

    def test_the_list_counts_and_previews_the_pet_once(self):
        for version in ('retro', 'touch'):
            core = {entry['id']: entry for entry in _build_monster_core(version)}
            cases = _monsters_dropping_a_fed_pet(version)
            self.assertTrue(cases)
            with closing(sqlite3.connect(get_items_db_path(version))) as connection:
                cursor = connection.cursor()
                for monster, base, _pet, _forms in cases:
                    with self.subTest(version=version, monster=monster):
                        items = cursor.execute(
                            'SELECT COUNT(DISTINCT i.ankama_type || i.ankama_id) FROM item_drops d '
                            'JOIN items i ON i.id = d.item WHERE d.monster_ankama_id = ? '
                            'AND COALESCE(i.removed, 0) = 0', (monster,)).fetchone()[0]
                        self.assertEqual(items, core[monster]['item_count'])
                        name = cursor.execute('SELECT name FROM items WHERE id = ?',
                                              (base,)).fetchone()[0]
                        previews = _get_monster_drop_previews(cursor, [monster], 'en', version,
                                                              limit=1000)[monster]
                        self.assertEqual(1, [drop['name'] for drop in previews].count(name))
                        self.assertEqual(len({drop['url'] for drop in previews if drop['url']}),
                                         len([drop for drop in previews if drop['url']]))

    def test_the_monster_page_links_the_pet_once(self):
        for version in ('retro', 'touch'):
            monster, _base, pet, _forms = _monsters_dropping_a_fed_pet(version)[-1]
            response = self.client.get('/%s/encyclopedia/monster/%d-pet/' % (version, monster), follow=True)
            self.assertEqual(200, response.status_code)
            links = [drop['url'] for drop in response.context['item_drops']
                     if re.search(r'/%d(?:-|/)' % pet, drop['url'] or '')]
            self.assertEqual(1, len(links), links)
            self.assertNotIn('(+', ' '.join(drop['name'] for drop in response.context['item_drops']))

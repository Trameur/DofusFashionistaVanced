# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Replays the kept item to skin decisions on a small catalogue and reads what each piece wears."""

import json
import os
import sqlite3
import sys
import tempfile
from contextlib import redirect_stdout
from io import StringIO
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

WORN = [
    (1697, 'Cloak', 'Small Gobbly Wool Bag', 1221),
    (1705, 'Cloak', 'Adventurer Bag', 646),
    (7232, 'Cloak', 'Feudala Cloak', 174),
    (17106, 'Cloak', 'Kongoku Cloak', 3270),
    (6500, 'Hat', 'Wabbit Ears', 248),
    (6930, 'Hat', 'Crackler Helmet', 266),
    (8628, 'Hat', 'Ukando Hat', 1102),
    (34746, 'Shield', 'Utu Psyche', 6191),
    (204, 'Weapon', "Kryst O'Ball", 701),
    (34748, 'Weapon', 'Utu Blade', 6202),
]
UNKNOWN = [(14501, 'Cloak', 'Wewe-Wabbit Cloak'), (32116, 'Weapon', "Menalt's Lightning Spear"),
           (619, 'Weapon', 'Gobball Master Staff')]
NUMBERED = (18674, 'Shield', 'Imp Shield 2', 54)
DOFUS2_ONLY = (7070, 'Shield', 'Scratched Imp Shield', 54)
RENUMBERED = (99999901, 'Cloak', 'Small Gobbly Wool Bag', 1221)


def _store():
    folder = os.path.join(os.path.dirname(settings.BASE_DIR), 'itemscraper')
    with mock.patch.object(sys, 'path', [folder] + sys.path):
        import store_item_skins
    return store_item_skins, folder


class APieceWearsTheArtItsIconShows(SimpleTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        store, folder = _store()
        with tempfile.TemporaryDirectory() as temporary:
            path = os.path.join(temporary, 'items.db')
            connection = sqlite3.connect(path)
            connection.execute('CREATE TABLE item_types (id INTEGER, name TEXT)')
            connection.execute('CREATE TABLE items (id INTEGER, ankama_id INTEGER, type INTEGER, name TEXT)')
            kinds = {name: number for number, name in enumerate(store.VISIBLE_TYPES, 1)}
            connection.executemany('INSERT INTO item_types VALUES (?, ?)',
                                   [(number, name) for name, number in kinds.items()])
            connection.executemany('INSERT INTO items VALUES (?, ?, ?, ?)', [
                (number, ankama_id, kinds[kind], name) for number, (ankama_id, kind, name)
                in enumerate([row[:3] for row in WORN + UNKNOWN + [NUMBERED, DOFUS2_ONLY, RENUMBERED]], 1)])
            connection.commit()
            connection.close()
            arguments = ['store_item_skins.py', '--game-version', 'beta',
                         '--input', os.path.join(folder, 'item_skins.json'),
                         '--names', os.path.join(folder, 'item_skins_by_name.json')]
            with mock.patch.object(store, 'get_items_db_path', lambda version: path), \
                    mock.patch.object(store, '_save_db_to_dump'), \
                    mock.patch.object(sys, 'argv', arguments), redirect_stdout(StringIO()):
                store.main()
            connection = sqlite3.connect(path)
            cls.skins = dict(connection.execute('SELECT ankama_id, skin FROM items'))
            connection.close()

    def test_a_piece_wears_the_skin_drawn_like_its_icon(self):
        self.assertEqual({row[0]: self.skins[row[0]] for row in WORN}, {row[0]: row[3] for row in WORN})

    def test_a_piece_whose_art_is_not_found_wears_none(self):
        self.assertEqual([self.skins[row[0]] for row in UNKNOWN], [None] * len(UNKNOWN))

    def test_a_repeated_name_keeps_its_piece_with_or_without_its_number(self):
        self.assertEqual(self.skins[NUMBERED[0]], NUMBERED[3])

    def test_a_piece_only_dofus2_has_wears_the_art_of_its_icon(self):
        self.assertEqual(self.skins[DOFUS2_ONLY[0]], DOFUS2_ONLY[3])

    def test_a_renumbered_piece_finds_it_by_its_name(self):
        self.assertEqual(self.skins[RENUMBERED[0]], RENUMBERED[3])

    def test_no_piece_brings_a_body_of_its_own(self):
        from chardata.character_assets import SKIN_FORMAT, cache_dir
        with open(os.path.join(_store()[1], 'item_skins.json'), encoding='utf-8') as handle:
            skins = {row['skin'] for row in json.load(handle).values() if row.get('skin')}
        read, bodies = 0, []
        for skin in sorted(skins):
            path = os.path.join(cache_dir(), 'parts', str(skin), 'parts-v%d.json' % SKIN_FORMAT)
            if os.path.exists(path):
                read += 1
                with open(path, encoding='utf-8') as handle:
                    if {'Thorax', 'Torse', 'Bassin'} & {part.split('_')[0] for part in json.load(handle)}:
                        bodies.append(skin)
        if not read:
            self.skipTest('nothing baked on this machine')
        self.assertEqual(bodies, [])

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
    (14501, 'Cloak', 'Wewe-Wabbit Cloak', 2886),
    (12852, 'Cloak', 'Kwismas Nightmare Cape', 1651),
    (8640, 'Cloak', 'Cape of Spades', 1070),
    (8162, 'Hat', 'Pumpkwin Head', 1231),
    (8844, 'Hat', 'Mopy King Sovereign Hood', 308),
    (619, 'Weapon', 'Gobball Master Staff', 659),
    (1083, 'Weapon', 'Pospodrol Hammer', 574),
    (7156, 'Weapon', 'Hammer Ican', 619),
    (32116, 'Weapon', "Menalt's Lightning Spear", 5711),
    (8639, 'Cloak', 'Cloak Orporal', 192),
    (13329, 'Weapon', 'Punkirake', 1999),
    (17449, 'Cloak', 'Fundamental Cape', 3339),
    (8444, 'Weapon', 'Black Rat Daggers', 891),
    (11624, 'Weapon', 'Sabre Aces', 1516),
    (2417, 'Weapon', 'Treestaff', 638),
    (8838, 'Weapon', 'Tynril Rhizome', 680),
    (6492, 'Weapon', 'Wobot Primitive Hedge-Trimmer', 666),
]
UNKNOWN = [(6504, 'Weapon', 'Fantal Hammer'), (15660, 'Weapon', 'Sacred Knives'),
           (8513, 'Weapon', "Bworknroll's Scalpel")]
NUMBERED = (18674, 'Shield', 'Imp Shield 2', 54)
DOFUS2_ONLY = (7070, 'Shield', 'Scratched Imp Shield', 54)
RENUMBERED = (99999901, 'Cloak', 'Small Gobbly Wool Bag', 1221)
OWN = {
    'touch': [(779, 'Cloak', "Maj'Hic Cloak", 208), (9706, 'Weapon', 'Sword Inary', 489),
              (11357, 'Weapon', "Grouillot's Daggers", 2915), (19624, 'Cloak', 'Caracape', 3233),
              (16185, 'Shield', "Trool Hunter's Shield", 3469), (16019, 'Hat', 'Looter Mask', 3139),
              (14577, 'Cloak', 'Celestial Gobball Bag', 'touch-3012'),
              (14647, 'Hat', 'Celestial Tofu Headgear', 'touch-3019'),
              (16150, 'Shield', 'Germ Shield', 'touch-3277'), (6492, 'Weapon', 'Wobot Staff', 666)],
    'dofus2': [(7092, 'Shield', 'Wonky Air Dial', 75), (18692, 'Shield', 'Precious Shield', 3560)],
    'beta': [(34721, 'Weapon', 'Salamuncher Hammer', 6308)],
}
OWN['touchbeta'] = OWN['touch']


def _store():
    folder = os.path.join(os.path.dirname(settings.BASE_DIR), 'itemscraper')
    with mock.patch.object(sys, 'path', [folder] + sys.path):
        import store_item_skins
    return store_item_skins, folder


def _worn(version, pieces):
    """The skin each (ankama id, type, name) piece gets from the kept decisions."""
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
            (number, ankama_id, kinds[kind], name)
            for number, (ankama_id, kind, name) in enumerate(pieces, 1)])
        connection.commit()
        connection.close()
        arguments = ['store_item_skins.py', '--game-version', version,
                     '--input', os.path.join(folder, 'item_skins.json'),
                     '--names', os.path.join(folder, 'item_skins_by_name.json')]
        with mock.patch.object(store, 'get_items_db_path', lambda version: path), \
                mock.patch.object(store, '_save_db_to_dump'), \
                mock.patch.object(sys, 'argv', arguments), redirect_stdout(StringIO()):
            store.main()
        connection = sqlite3.connect(path)
        skins = dict(connection.execute('SELECT ankama_id, skin FROM items'))
        connection.close()
    return skins


class APieceWearsTheArtItsIconShows(SimpleTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.skins = _worn('beta', [row[:3] for row in WORN + UNKNOWN + [NUMBERED, DOFUS2_ONLY, RENUMBERED]])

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

    def test_a_version_that_draws_a_piece_otherwise_keeps_its_own_art(self):
        for version, rows in OWN.items():
            with self.subTest(version=version):
                self.assertEqual(_worn(version, [row[:3] for row in rows]), {row[0]: row[3] for row in rows})

    def test_the_art_of_one_version_stays_out_of_the_others(self):
        self.assertEqual(_worn('beta', [row[:3] for row in OWN['touch']]),
                         {779: 96, 9706: None, 11357: None, 19624: 127, 16185: None, 16019: None,
                          14577: None, 14647: None, 16150: None, 6492: None})

    def test_another_piece_under_the_same_id_does_not_take_it(self):
        self.assertEqual(_worn('touch', [(9706, 'Weapon', 'Another Sword'), (779, 'Cloak', 'Another Cloak')]),
                         {9706: None, 779: None})

    def test_no_piece_brings_a_body_of_its_own(self):
        from chardata.character_assets import SKIN_FORMAT, cache_dir
        with open(os.path.join(_store()[1], 'item_skins.json'), encoding='utf-8') as handle:
            rows = list(json.load(handle).values())
        for version in OWN:
            rows += _store()[0].own_skins(version).values()
        skins = {row['skin'] for row in rows if row.get('skin')}
        read, bodies = 0, []
        for skin in sorted(skins, key=str):
            path = os.path.join(cache_dir(), 'parts', str(skin), 'parts-v%d.json' % SKIN_FORMAT)
            if os.path.exists(path):
                read += 1
                with open(path, encoding='utf-8') as handle:
                    if {'Thorax', 'Torse', 'Bassin'} & {part.split('_')[0] for part in json.load(handle)}:
                        bodies.append(skin)
        if not read:
            self.skipTest('nothing baked on this machine')
        self.assertEqual(bodies, [])

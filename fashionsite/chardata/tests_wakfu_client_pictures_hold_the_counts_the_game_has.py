import json
import sqlite3
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]
DATABASE = ROOT / 'fashionistapulp' / 'fashionistapulp' / 'items_wakfu.db'
CLIENTS = ROOT / 'itemscraper' / 'wakfu_client'
# family, id, picture
SPOT_VALUES = (
    ('item', 2021, '1202021'), ('spell', 548, '3'), ('spell', 4822, '604'),
    ('state', 21, '21'), ('state', 3, 'malus_portee'), ('monster', 4168, '143604168'),
    ('monster', 2, '100200002'), ('monster_family', 68, '68'), ('class', 10, '10'),
)


class TheWakfuClientPicturesHoldTheCountsTheGameHasTests(TestCase):
    """Guards on the real items_wakfu.db, skipped where it is not built."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.conn = None
        if DATABASE.exists():
            conn = sqlite3.connect('file:%s?mode=ro' % DATABASE.as_posix(), uri=True)
            try:
                filled = conn.execute('SELECT COUNT(*) FROM client_pictures').fetchone()[0]
            except sqlite3.DatabaseError:
                filled = 0
            if filled:
                cls.conn = conn
            else:
                conn.close()

    @classmethod
    def tearDownClass(cls):
        if cls.conn is not None:
            cls.conn.close()
        super().tearDownClass()

    def setUp(self):
        if self.conn is None:
            self.skipTest('items_wakfu.db is absent or has no client pictures')

    def client(self, name):
        """A json file of the decoded client the database was built from."""
        (client,) = self.conn.execute('SELECT client_version FROM data_version').fetchone()
        path = CLIENTS / (client or '') / name
        if not client or not path.exists():
            self.skipTest('the decoded client the database was built from is not here')
        return json.loads(path.read_text(encoding='utf-8'))

    def test_every_family_has_the_rows_and_the_distinct_pictures_the_client_gives(self):
        tables = self.client('tables.json')
        items = self.client('decoded.json')['items']
        pictures = {
            'item': [item['gfx'] for item in items.values() if item['gfx'] > 0] + [
                gfx for ident, gfx in self.conn.execute('SELECT item, gfx FROM item_picture')
                if str(ident) not in items],
            'spell': [spell['icon'] for spell in tables['spells']],
            'state': [state['bcw'] for state in tables['states'] if state['bcw']],
            'ability': [ability['cgI'] for ability in tables['abilities']],
            'monster': [monster['picture'] for monster in tables['monsters']
                        if monster['picture'] > 0],
            'monster_family': sorted({monster['family'] for monster in tables['monsters']}),
            'sidekick': [sidekick['id'] for sidekick in tables['sidekicks']],
            'class': [breed for (breed,) in self.conn.execute('SELECT id FROM breeds')],
        }
        expected = {family: (len(found), len({str(one) for one in found}))
                    for family, found in pictures.items()}
        found = {family: (rows, pictures) for family, rows, pictures in self.conn.execute(
            'SELECT family, COUNT(*), COUNT(DISTINCT picture) FROM client_pictures'
            ' GROUP BY family')}
        self.assertEqual(expected, found)

    def test_one_entry_per_family_is_the_picture_the_game_draws(self):
        for family, ident, picture in SPOT_VALUES:
            row = self.conn.execute(
                'SELECT picture FROM client_pictures WHERE family = ? AND id = ?',
                (family, ident)).fetchone()
            self.assertEqual((picture,), row, (family, ident))

    def test_item_picture_equals_the_client_on_every_item(self):
        (items,) = self.conn.execute('SELECT COUNT(*) FROM items').fetchone()
        self.assertEqual(
            (items, items), self.conn.execute(
                'SELECT COUNT(*), SUM(cp.picture = CAST(ip.gfx AS TEXT)) FROM item_picture ip'
                " JOIN client_pictures cp ON cp.family = 'item' AND cp.id = ip.item"
            ).fetchone())

    def test_class_spells_use_the_client_icons_and_every_state_key_is_the_states_own_key(self):
        icons = [spell['icon'] for spell in self.client('tables.json')['spells']
                 if spell['breed'] > 0]
        self.assertEqual((len(icons), len({str(icon) for icon in icons})), self.conn.execute(
            'SELECT COUNT(*), COUNT(DISTINCT cp.picture) FROM client_pictures cp'
            " JOIN client_spells s ON s.id = cp.id WHERE cp.family = 'spell' AND s.breed > 0"
        ).fetchone())
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM states WHERE key != ''").fetchone(),
            self.conn.execute(
                'SELECT COUNT(*) FROM client_pictures cp JOIN states s ON s.id = cp.id'
                " WHERE cp.family = 'state' AND cp.picture = s.key").fetchone())

    def test_no_picture_is_empty_and_the_monster_pictures_are_positive(self):
        self.assertEqual((0,), self.conn.execute(
            "SELECT COUNT(*) FROM client_pictures WHERE picture = ''").fetchone())
        self.assertEqual((0,), self.conn.execute(
            "SELECT COUNT(*) FROM client_pictures WHERE family IN ('monster', 'item')"
            ' AND CAST(picture AS INTEGER) <= 0').fetchone())

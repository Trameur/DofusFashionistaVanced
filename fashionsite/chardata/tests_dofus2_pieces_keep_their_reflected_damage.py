"""The Dofus 2 line "Reflects 11 to 25 damage"."""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from fashionistapulp.fashionista_config import get_items_db_path

SCRAPERS = Path(__file__).resolve().parents[2] / 'itemscraper'
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


def _effect(name, low, high, ignore_high=False, **more):
    return dict({'int_minimum': low, 'int_maximum': high, 'ignore_int_min': False, 'ignore_int_max': ignore_high,
                 'type': {'name': name, 'id': 1, 'is_meta': False, 'is_active': False}, 'formatted': name}, **more)


def _read(work):
    pages = {
        'all_equipment': {'items': [{
            'ankama_id': 999001, 'name': 'Invented Hat', 'level': 10, 'type': {'name': 'Hat'}, 'is_weapon': False,
            'effects': [_effect('Reflects damage', 11, 25)]}]},
        'all_sets': {'sets': [{
            'ankama_id': 999002, 'name': 'Invented Set', 'items': 2, 'level': 10,
            'effects': [[_effect('Reflects damage', 3, 0, True, item_combination=2)]]}]},
    }
    for page, content in pages.items():
        for language in LANGUAGES:
            (Path(work) / ('%s_%s.json' % (page, language))).write_text(json.dumps(content), encoding='utf-8')
    done = subprocess.run(
        [sys.executable, 'get_equipments2.py', '--work-dir', work, '--game-version', 'dofus2'],
        cwd=SCRAPERS, capture_output=True, text=True, encoding='utf-8', timeout=300,
        env=dict({key: value for key, value in os.environ.items() if key != 'PYTHONPATH'}, PYTHONIOENCODING='utf-8'))
    if done.returncode:
        raise AssertionError(done.stdout + done.stderr)
    return [json.loads((Path(work) / name).read_text(encoding='utf-8'))
            for name in ('transformed_equipment.json', 'transformed_sets.json')]


class TheReaderKnowsTheLabelTests(SimpleTestCase):

    def test_an_item_and_a_set_bonus_with_this_label_keep_it_as_a_stat(self):
        with tempfile.TemporaryDirectory() as work:
            [item], sets = _read(work)
        self.assertEqual([[11, 25, 'Reflects']], item['stats'])
        self.assertIn('[3, null, "Reflects"]', json.dumps(sets))
        self.assertNotIn('Reflects damage', json.dumps(sets))


class TheShippedPiecesReflectTests(SimpleTestCase):

    def rows(self, query):
        connection = sqlite3.connect('file:%s?mode=ro' % get_items_db_path('dofus2'), uri=True)
        try:
            return connection.execute(query).fetchall()
        finally:
            connection.close()

    def test_sulik_and_the_feathered_dragoturkey(self):
        self.assertEqual(
            [('Sulik', 25, 11, 25), ('Feathered Dragoturkey', 10, None, None)],
            self.rows("SELECT i.name, s.value, s.min_value, s.max_value FROM stats_of_item s"
                      " JOIN items i ON i.id = s.item JOIN stats st ON st.id = s.stat"
                      " WHERE st.key = 'ref' ORDER BY i.id"))

    def test_the_lektor_set(self):
        self.assertEqual([(2, 3), (3, 5)], self.rows(
            "SELECT b.num_pieces_used, b.value FROM set_bonus b JOIN stats st ON st.id = b.stat"
            " WHERE b.item_set = 147 AND st.key = 'ref' ORDER BY 1"))

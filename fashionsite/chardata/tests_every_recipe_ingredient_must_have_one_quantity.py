import json
from pathlib import Path
import sys
import tempfile

from django.test import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))
import client_items
import store_touch_recipes


class RecipeLengthsTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raw = Path(temp.name)

    def test_client_mapping_checks_the_unwrapped_arrays(self):
        for lang in client_items.LANGUAGES:
            (self.raw / (lang + '.json')).write_text('{"texts":{}}', encoding='utf-8')
        for table in ('effects', 'item_types', 'spells', 'items', 'item_sets'):
            (self.raw / (table + '.json')).write_text('[]', encoding='utf-8')
        path = self.raw / 'recipes.json'
        for quantities in ([5], [5, 6, 8]):
            row = {'resultId': 17, 'ingredientIds': {'Array': [2, 3]}, 'quantities': {'Array': quantities}}
            path.write_text(json.dumps([row]), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'recipes.json.*17.*ingredientIds.*quantities'):
                client_items.map_release(self.raw)
        row['quantities'] = [5, 6]
        path.write_text(json.dumps([row]), encoding='utf-8')
        self.assertEqual([{'item_id': 2, 'quantity': 5}, {'item_id': 3, 'quantity': 6}],
                         client_items.map_release(self.raw)['MAPPED_RECIPES.json'][0]['entries'])

    def test_touch_checks_both_lengths_before_skipping_an_empty_list(self):
        path = self.raw / 'Recipes_fr.json'
        for ids in ([2, 3], []):
            row = {'resultId': 17, 'ingredientIds': ids, 'quantities': [5]}
            path.write_text(json.dumps({'17': row}), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Recipes_fr.json.*17.*ingredientIds.*quantities'):
                store_touch_recipes._load_recipes(self.raw)

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json
from pathlib import Path
import sys
import tempfile
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))
import get_equipments_retro as retro  # noqa: E402
import get_retro_set_bonuses as decoder  # noqa: E402


class TheRetroSetReaderKeepsEveryStatTheDecoderNamesTests(TestCase):

    def load(self, entries):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'bonuses.json'
            path.write_text(json.dumps(entries), encoding='utf-8')
            return retro.load_set_bonuses(path)

    def test_every_numeric_effect_survives_the_round_trip(self):
        tier = ','.join('%x#1' % effect for effect in retro.EFFECT_MAP)
        entries, unmapped = decoder.decode_sets({'5': {'i': [1, 2], 'b': {'e2': tier}}}, {})
        self.assertEqual([], unmapped)
        effects = self.load(entries)[0][2][0]['effects']
        self.assertEqual([[int(line['value']), int(line['value']), line['type']]
                          for line in entries[0]['bonus'][1]], effects)
        self.assertIn([1, 1, 'Fire Damage'], effects)
        self.assertIn([1, 1, 'Air Resist in PVP'], effects)
        self.assertIn([1, 1, '% Air Resist in PVP'], effects)
        self.assertEqual('Strength', retro._map_set_stat('force'))

    def test_a_rejected_name_stops_the_import_and_identifies_the_tier(self):
        with self.assertRaisesRegex(ValueError, 'set 17, 2 pieces, unknown stat .*Focus'):
            self.load([{'ankama_id': 17, 'bonus': [[], [{'type': 'Focus', 'value': '4'}]]}])

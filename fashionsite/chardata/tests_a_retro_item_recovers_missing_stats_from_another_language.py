# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))
import get_equipments_retro as retro  # noqa: E402


class ARetroItemRecoversMissingStatsFromAnotherLanguageTests(TestCase):

    def test_stats_have_their_own_language_files_and_must_match_the_version(self):
        files = {
            'items_fr': {'I': {'u': {'7': {'n': 'Bow', 't': 2}, '8': {'n': 'Hat', 't': 16},
                                     '9': {'n': 'Ring', 't': 9}}}},
            'itemstats_fr': {'VERSION': 3, 'ISTA': {'8': '7d#1'}},
            'items_en': {'I': {'u': {'11': {'n': 'Belt', 't': 10}}}},
            'itemstats_en': {'VERSION': 2, 'ISTA': {'7': '63#1', '9': '7d#4', '11': '7d#6'}},
            'itemstats_es': {'VERSION': 3, 'ISTA': {'7': '63#5#6', '8': '7d#9'}},
            'items_pt': {'I': {'u': {'10': {'n': 'Cape', 't': 17}}}},
            'itemstats_de': {'VERSION': 3, 'ISTA': {'7': '63#8', '10': '7d#3'}},
            'itemsets_fr': {'VERSION': 12, 'IS': {}},
            'skills_fr': {'SK': {}},
        }
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, data in files.items():
                (root / (name + '.json')).write_text(json.dumps(data), encoding='utf-8')
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                retro.main(['--raw-dir', folder, '--out-dir', folder,
                            '--set-bonuses', str(root / 'absent.json')])
            items = json.loads((root / 'transformed_equipment.json').read_text(encoding='utf-8'))
        self.assertEqual([(7, [[5, 6, '(Fire damage)']]), (8, [[1, 1, 'Vitality']]),
                          (9, []), (11, []), (10, [[3, 3, 'Vitality']])],
                         [(item['ankama_id'], item['stats']) for item in items])
        self.assertIn('Warning: Retro item 7 took missing stats from itemstats_es.json', output.getvalue())
        self.assertIn('conflicting stats in itemstats_de.json', output.getvalue())
        self.assertIn('itemstats_en.json', output.getvalue())

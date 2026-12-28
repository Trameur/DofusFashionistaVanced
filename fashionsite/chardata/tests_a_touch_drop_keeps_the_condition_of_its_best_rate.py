import json
from pathlib import Path
import sys
import tempfile

from django.test import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'itemscraper'))
import get_monsters_touch


class TouchDropTests(TestCase):
    def test_the_highest_rate_keeps_its_condition_unless_a_free_drop_matches_it(self):
        for rate, expected in ((5, 'Qo=7'), (20, None), (25, None)):
            free = {'objectId': 42, 'percentDropForGrade1': rate, 'criteria': 'null'}
            gated = {'objectId': 42, 'percentDropForGrade3': 20, 'criteria': 'Qo=7'}
            for drops in ([free, gated], [gated, free]):
                with self.subTest(drops=drops), tempfile.TemporaryDirectory() as folder:
                    monster = {'id': 7, 'nameId': 'Ember', 'drops': drops}
                    (Path(folder) / 'Monsters_en.json').write_text(
                        json.dumps({'7': monster}), encoding='utf-8')
                    entry, = get_monsters_touch.build_drops_index(folder, ('en',))['42']
                    self.assertEqual((max(rate, 20), expected),
                                     (max(entry['rates']), entry['conditions']))

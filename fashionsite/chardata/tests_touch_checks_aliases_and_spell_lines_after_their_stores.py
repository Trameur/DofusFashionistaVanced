import json
import subprocess
import sys
from unittest import mock

from django.test import TestCase

from chardata.tests_only_a_complete_equipment_dump_replaces_the_previous_one import DumpFixture, SCRAPERS, hat
import update_data_touch as pipeline


class TouchStoreCountsTests(DumpFixture, TestCase):
    def test_both_channels_defer_only_the_two_tables_and_still_reject_a_loss(self):
        for channel in ('login', 'early'):
            with self.subTest(channel=channel):
                key = pipeline.touch_channels.game_version(channel)
                self.dump = self.work / ('item_db_dumped_%s.dump' % key)
                db = self.build([hat()])
                with self.dump.open('a', encoding='utf-8') as output:
                    output.write("INSERT INTO legacy_item_ids VALUES(321,123);\n"
                                 "INSERT INTO extra_lines VALUES(123,X'01','fr');\n")
                counts = self.work / (key + '.json')
                result = subprocess.run(
                    [sys.executable, '-I', 'get_equipments3.py', '--input-dir', str(self.work),
                     '--dump-output', str(self.dump), '--touch-counts', str(counts)],
                    cwd=SCRAPERS, capture_output=True, text=True, timeout=60)
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual({'extra_lines': 1, 'legacy_item_ids': 1},
                                 json.loads(counts.read_text(encoding='utf-8')))
                for table in ('legacy_item_ids', 'extra_lines'):
                    with self.assertRaisesRegex(ValueError, self.dump.name + '.*' + table + ' fell from 1 rows to 0'):
                        pipeline.touch_channels.check_count(db.cursor(), channel, counts, table)
                db.execute('INSERT INTO legacy_item_ids VALUES(321,123)')
                db.execute("INSERT INTO extra_lines VALUES(123,X'01','fr')")
                for table in ('legacy_item_ids', 'extra_lines'):
                    pipeline.touch_channels.check_count(db.cursor(), channel, counts, table)
                self.assertIn('items fell', self.build([], fails=True))

    def test_both_stores_receive_the_counts_saved_by_the_equipment_step(self):
        commands = {}

        def step(label, command, cwd=None):
            commands[label] = command
            return True, []

        with mock.patch.object(pipeline, 'run_step', step), mock.patch.object(sys, 'argv', ['pipeline']):
            pipeline.main()
        paths = []
        for label in ('items/dump', 'items/special-spells', 'pets/store-bonuses'):
            command = commands[label]
            paths.append(command[command.index('--touch-counts') + 1])
        self.assertEqual(1, len(set(paths)))

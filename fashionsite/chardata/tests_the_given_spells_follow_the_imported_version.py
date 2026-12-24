# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Dofus 3 and Beta updates store the worn effects of the version they import, and the undo covers them."""
import contextlib
import io
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'itemscraper')]
import client_data  # noqa: E402
import update_audit  # noqa: E402
import update_data  # noqa: E402
import update_data_beta  # noqa: E402

VERSION = '3.8.4.9'
PIPELINES = ((update_data, 'set_version', 'dofus3'), (update_data_beta, 'set_beta_version', 'beta'))
CLIENT, COMMUNITY = (), ('--community-sources',)


class TheGivenSpellsFollowTheImportedVersionTests(SimpleTestCase):

    def steps(self, root, module, setter, *argv):
        steps = {}

        def run_step(label, command, cwd=None):
            steps[label] = [str(part) for part in command]
            if label == 'client/download':
                out = Path(command[command.index('--out') + 1])
                (out / 'img' / 'item').mkdir(parents=True)
                for name in module.LOCAL_RAW_FILES + ('MAPPED_ITEMS.json', 'MAPPED_SETS.json', 'MAPPED_RECIPES.json'):
                    (out / name).write_text('[]', encoding='utf-8')
            return True, []
        with mock.patch.object(module, 'run_step', side_effect=run_step), \
                mock.patch.object(module, 'ITEMSCRAPER', root / 'itemscraper'), \
                mock.patch.object(module, setter, side_effect=lambda version: version), \
                mock.patch.object(sys, 'argv', ['pipeline', '--version', VERSION, *argv]), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            module.main()
        return steps

    def test_the_step_reads_the_raw_files_of_the_version_after_the_spells(self):
        for module, setter, key in PIPELINES:
            for argv in (CLIENT, COMMUNITY):
                with self.subTest(module=module.__name__, argv=argv), tempfile.TemporaryDirectory() as folder:
                    steps = self.steps(Path(folder), module, setter, *argv)
                    order = list(steps)
                    for label, script in (('spells/given', 'store_given_spells'),
                                          ('items/effect-rows', 'store_item_effect_rows')):
                        command = steps[label]
                        self.assertEqual(['-m', 'itemscraper.' + script, '--game-version', key, '--raw-dir'],
                                         command[1:-1])
                        self.assertEqual((Path(folder) / 'itemscraper' / 'raw' / VERSION).resolve(),
                                         Path(command[-1]).resolve())
                        for earlier in ('items/transform', 'spells/transform'):
                            self.assertLess(order.index(earlier), order.index(label))
                    self.assertEqual(argv == CLIENT, 'client/download' in steps)
                    if argv == COMMUNITY:
                        self.assertIn('item_sets.json', steps['data/download'])

    def test_the_sets_are_among_the_files_each_source_must_bring(self):
        self.assertIn('item_sets.json', client_data.TABLES)
        for module, _setter, _key in PIPELINES:
            with self.subTest(module=module.__name__):
                self.assertIn('item_sets.json', module.LOCAL_RAW_FILES)

    def test_the_undo_covers_the_tables(self):
        for _module, _setter, key in PIPELINES:
            with self.subTest(version=key):
                names = {update_audit.relative_name(path) for path in update_audit.version_files(key)}
                for folder in ('given_spell_tables', 'item_effect_rows'):
                    self.assertIn('fashionistapulp/fashionistapulp/%s/%s.json' % (folder, key), names)

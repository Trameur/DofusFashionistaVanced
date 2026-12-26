import contextlib
import io
from pathlib import Path
import tempfile
from unittest import mock

from django.test import TestCase

from chardata.tests_a_failed_wakfu_special_items_step_stops_the_update import orchestrator


@contextlib.contextmanager
def staged_steps(module, run_step):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        data = root / 'fashionistapulp' / 'fashionistapulp'
        data.mkdir(parents=True)

        def run(label, cmd, cwd=None):
            ok, lines = run_step(label, cmd, cwd)
            if ok and label in ('items/build-db', 'items/special'):
                flag = '--db' if label == 'items/build-db' else '--out'
                if flag in cmd:
                    Path(cmd[cmd.index(flag) + 1]).write_bytes(label.encode())
            return ok, lines

        with mock.patch.object(module, 'ROOT', root), mock.patch.object(module, 'run_step', run):
            yield data


class WakfuPublicationTests(TestCase):
    def test_a_failed_store_keeps_the_old_database_and_block_and_never_dumps(self):
        module = orchestrator()
        for broken in ('items/recipes', 'items/sublimations', 'items/spells', None):
            ran = {}

            def run(label, cmd, cwd=None):
                ran[label] = cmd
                if label == 'items/build-db' and '--db' in cmd:
                    self.assertEqual(b'old', Path(cmd[cmd.index('--db') + 1]).read_bytes())
                if label != 'items/dump':
                    self.assertEqual(b'old', database.read_bytes())
                    self.assertEqual(b'rules', block.read_bytes())
                return label != broken, []

            with self.subTest(broken=broken), staged_steps(module, run) as data, \
                    contextlib.redirect_stdout(io.StringIO()):
                database = data / 'items_wakfu.db'
                block = data / 'wakfu_special_items.py'
                database.write_bytes(b'old')
                block.write_bytes(b'rules')
                result = module.main(['--skip-client', '--skip-mirror', '--skip-sets',
                                      '--skip-spells', '--skip-images'])
                self.assertEqual(int(bool(broken)), result)
                self.assertEqual(not broken, 'items/dump' in ran)
                self.assertEqual(b'old' if broken else b'items/build-db', database.read_bytes())
                self.assertEqual(b'rules' if broken else b'items/special', block.read_bytes())
                for label in ('items/recipes', 'items/sublimations', 'items/spells'):
                    self.assertEqual(ran['items/build-db'][2:], ran[label][2:])

    def test_a_failed_download_still_installs_the_database_built_from_the_cached_files(self):
        module = orchestrator()
        ran = []

        def run(label, cmd, cwd=None):
            ran.append(label)
            return label != 'data/sets', []

        with staged_steps(module, run) as data, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(1, module.main(['--skip-client', '--skip-mirror',
                                             '--skip-spells', '--skip-images']))
            self.assertEqual(b'items/build-db', (data / 'items_wakfu.db').read_bytes())
            self.assertIn('items/dump', ran)

    def test_guided_restore_reverts_a_changed_block_and_removes_a_new_one(self):
        from chardata.tests_update_all import audit

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = root / 'fashionistapulp' / 'fashionistapulp'
            data.mkdir(parents=True)
            block = data / 'wakfu_special_items.py'
            with mock.patch.multiple(audit, ROOT=root, DATA=data):
                for before in (None, b'previous rules'):
                    backup = root / ('present' if before else 'absent')
                    if before:
                        block.write_bytes(before)
                    manifest = audit.backup_runtime(['wakfu'], False, backup, shared=False)
                    block.write_bytes(b'changed')
                    self.assertEqual([], audit.restore_runtime(manifest, backup))
                    self.assertEqual(before, block.read_bytes() if block.exists() else None)

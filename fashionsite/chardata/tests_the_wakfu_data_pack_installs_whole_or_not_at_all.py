# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""install_wakfu_data.sh puts a whole pack in place, or leaves the tree as it was."""

import hashlib
import io
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

SCRIPT = Path(__file__).resolve().parents[2] / 'scripts' / 'install_wakfu_data.sh'
ENGINE = 'fashionistapulp/fashionistapulp'
STATIC = 'fashionsite/chardata/static/chardata'
OLD = {ENGINE + '/items_wakfu.db': b'old database', STATIC + '/items/wakfu/1.png': b'old picture',
       STATIC + '/items/wakfu/9.png': b'gone in the pack'}
NEW = {ENGINE + '/items_wakfu.db': b'new database', ENGINE + '/wakfu_special_items.py': b'A = 1\n',
       STATIC + '/items/wakfu/1.png': b'new picture', STATIC + '/states/wakfu/2.png': b'state'}


def _bash():
    if os.name != 'nt':
        return shutil.which('bash')
    git = shutil.which('git')
    folders = Path(git).resolve().parents if git else ()
    return next((str(folder / 'bin' / 'bash.exe') for folder in folders
                 if (folder / 'bin' / 'bash.exe').is_file()), None)


BASH = _bash()


def _posix(path):
    """The path without the drive colon, which tar reads as a host name."""
    path = Path(path)
    return '/%s/%s' % (path.drive[0].lower(), path.as_posix()[3:]) if path.drive else str(path)


def _digest(body):
    return hashlib.sha256(body).hexdigest()


class TheWakfuDataPackInstallsWholeOrNotAtAllTests(SimpleTestCase):
    def setUp(self):
        if BASH is None:
            self.skipTest('no bash here')
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.app = self.root / 'app'
        self.kept = self.root / 'kept'
        for path in (ENGINE, STATIC + '/items', STATIC + '/states'):
            (self.app / path).mkdir(parents=True)
        (self.app / ENGINE / 'structure.py').write_bytes(b'tracked')
        self._write(OLD)

    def _write(self, files):
        for path, body in files.items():
            target = self.app / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)

    def _held(self):
        return {path.relative_to(self.app).as_posix(): path.read_bytes()
                for path in self.app.rglob('*') if path.is_file() and path.name != 'structure.py'}

    def _pack(self, files=NEW, listed=None, name='pack.tar.gz'):
        listed = files if listed is None else listed
        sums = ''.join('%s  %s\n' % (_digest(body), path) for path, body in listed.items())
        pack = self.root / name
        with tarfile.open(pack, 'w:gz') as archive:
            for path, body in {'SHA256SUMS': sums.encode(), 'DATA_VERSION': b'1.2.3\n',
                               **files}.items():
                info = tarfile.TarInfo(path)
                info.size = len(body)
                archive.addfile(info, io.BytesIO(body))
        Path(str(pack) + '.sha256').write_text(
            '%s  %s\n' % (_digest(pack.read_bytes()), pack.name), newline='')
        return _posix(pack)

    def _run(self, argument, before=''):
        environment = dict(os.environ, APP_DIR=_posix(self.app),
                           WAKFU_DATA_DIR=_posix(self.kept))
        command = '%s\nset -- "%s"\nsource "%s"' % (before, argument, _posix(SCRIPT))
        done = subprocess.run([BASH, '-c', command], env=environment, cwd=self.app, capture_output=True,
                              text=True, encoding='utf-8', errors='replace', timeout=120)
        return done.returncode, done.stdout + done.stderr

    def _refused(self, argument, reason, **options):
        code, said = self._run(argument, **options)
        self.assertEqual(1, code, said)
        self.assertIn(reason, said)
        self.assertEqual(OLD, self._held())

    def test_a_pack_replaces_every_wakfu_file_and_nothing_else(self):
        code, said = self._run(self._pack())
        self.assertEqual(0, code, said)
        self.assertEqual(NEW, self._held())
        self.assertEqual(b'tracked', (self.app / ENGINE / 'structure.py').read_bytes())
        self.assertIn('4 files, data version 1.2.3', said)

    def test_the_rollback_gives_the_files_from_before_and_a_second_one_the_pack(self):
        self._run(self._pack())
        code, said = self._run('--rollback')
        self.assertEqual((0, OLD), (code, self._held()), said)
        code, said = self._run('--rollback')
        self.assertEqual((0, NEW), (code, self._held()), said)
        self.assertEqual(0, self._run('--check')[0])

    def test_a_second_pack_keeps_the_first_as_the_previous_copy(self):
        self._run(self._pack())
        second = {**NEW, ENGINE + '/items_wakfu.db': b'newer database'}
        code, said = self._run(self._pack(second, name='second.tar.gz'))
        self.assertEqual((0, second), (code, self._held()), said)
        code, said = self._run('--rollback')
        self.assertEqual((0, NEW), (code, self._held()), said)

    def test_a_damaged_pack_is_refused(self):
        pack = self._pack()
        body = (self.root / 'pack.tar.gz').read_bytes()
        (self.root / 'pack.tar.gz').write_bytes(body[:-20])
        self._refused(pack, 'is not the file that was packed')

    def test_a_file_that_does_not_match_its_sum_is_refused(self):
        listed = {**NEW, STATIC + '/items/wakfu/1.png': b'another picture'}
        self._refused(self._pack(listed=listed), 'is missing or changed')

    def test_a_missing_file_and_an_unlisted_one_are_refused(self):
        less = {path: body for path, body in NEW.items() if not path.endswith('2.png')}
        self._refused(self._pack(less, listed=NEW), 'is missing or changed')
        self._refused(self._pack(NEW, listed=less), 'its list does not name')

    def test_a_path_that_is_not_a_wakfu_file_is_refused(self):
        for path in (ENGINE + '/structure.py', STATIC + '/items/wakfu/../../x.png', '../out.py'):
            self._refused(self._pack({**NEW, path: b'x'}), 'not a Wakfu file')

    def test_a_swap_that_fails_midway_puts_the_old_files_back(self):
        for failing in ('items_wakfu.db', 'states/wakfu'):
            broken = ('mv() { case "$*" in *incoming*%s*) return 1 ;; esac; command mv "$@"; }'
                      % failing)
            self._refused(self._pack(), 'putting the files back', before=broken)

    def test_the_check_sees_a_file_changed_after_the_install(self):
        self._run(self._pack())
        self.assertEqual(0, self._run('--check')[0])
        (self.app / STATIC / 'items/wakfu/1.png').write_bytes(b'changed')
        self.assertEqual(1, self._run('--check')[0])

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The stamp an update writes is all a beta needs to enter the menus, and all its live game needs to send it back."""
import contextlib
import importlib.util
import io
import re
import shutil
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings

from chardata.data_versions import indexed_versions, listed_versions, patch_started, steps_aside
from fashionistapulp.game_versions import main_of, version_keys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import update_all  # noqa: E402

BETAS = tuple(key for key in version_keys() if steps_aside(key))
SETTING_OF = {key: name for key, name in update_all.METADATA.items()}


class AnUpdateShowsAndHidesTheBetaByItselfTests(TestCase):

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        shutil.copy(ROOT / 'fashionista_version.py', self.root)
        patcher = mock.patch.object(update_all, 'ROOT', self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        cache.clear()
        self.addCleanup(cache.clear)

    def _update(self, key, version):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            update_all.set_game_versions([{'key': key, 'available': version, 'images': False, 'source': {}}])
        self.assertNotIn('by hand', output.getvalue())
        spec = importlib.util.spec_from_file_location('stamped_version', self.root / 'fashionista_version.py')
        module = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, 'dont_write_bytecode', True):
            spec.loader.exec_module(module)
        return module, {name: getattr(module, SETTING_OF[name]) if name in SETTING_OF else stamp
                        for name, stamp in settings.SITE_VERSIONS.items()}

    def _switcher(self, path):
        cache.clear()
        return set(re.findall(r'<a [^>]*data-version="(\w+)"', self.client.get(path).content.decode('utf-8')))

    def test_touch_beta_1_75_0_stays_hidden_behind_dofus_touch_1_75_3(self):
        for touch, listed in (('1.75.3', False), ('1.75.0', False), ('1.74.9', True)):
            _module, stamps = self._update('touch', touch)
            stamps['touchbeta'] = '1.75.0'
            with self.subTest(touch=touch), override_settings(SITE_VERSIONS=stamps):
                self.assertEqual(listed, 'touchbeta' in listed_versions(version_keys()))
                self.assertEqual(listed, 'touchbeta' in indexed_versions(version_keys()))
                self.assertEqual(listed, 'touchbeta' in self._switcher('/touch/'))
                page = self.client.get('/touchbeta/').content.decode('utf-8')
                self.assertEqual(not listed, 'caught-up-note' in page)

    def test_a_beta_enters_the_menus_when_stamped_ahead_and_leaves_when_the_live_game_catches_up(self):
        for beta in BETAS:
            live = main_of(beta)
            major, minor = settings.SITE_VERSIONS[live].split('.')[:2]
            coming = '%s.%d.0' % (major, int(minor) + 1)
            for updated, version, listed in ((beta, coming, True), (live, coming, False),
                                             (beta, coming[:-1] + '1', True), (live, coming[:-1] + '2', False)):
                module, stamps = self._update(updated, version)
                with self.subTest(beta=beta, updated=updated, version=version), \
                        mock.patch('fashionista_version.PATCH_TIMELINE', module.PATCH_TIMELINE), \
                        override_settings(SITE_VERSIONS=stamps):
                    self.assertEqual(version, stamps[updated])
                    self.assertEqual(listed, beta in listed_versions(version_keys()))
                    self.assertEqual(listed, beta in indexed_versions(version_keys()))
                    self.assertEqual(listed, beta in self._switcher('/%s/' % live))
                    self.assertIsNotNone(patch_started(updated))
                    page = self.client.get('/%s/' % beta).content.decode('utf-8')
                    self.assertEqual(not listed, 'caught-up-note' in page)

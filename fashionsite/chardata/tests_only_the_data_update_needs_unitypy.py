# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""UnityPy reads the Dofus 3 client for the data updates; the web server runs without it."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'itemscraper')]
import client_data  # noqa: E402
import update_all as updater  # noqa: E402

CATALOG = {'games': {'dofus': {'platforms': {'windows': {'dofus3': '6.0_3.8.4.9', 'main': '6.0_2.73.3.14'}}}}}
START_THE_SITE = """
import sys
sys.modules['UnityPy'] = None
import django
django.setup()
from django.urls import get_resolver
print(len(get_resolver().url_patterns))
"""


class OnlyTheDataUpdateNeedsUnityPyTests(SimpleTestCase):

    def test_the_reader_names_the_missing_package_before_any_download(self):
        asked = mock.Mock()
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(sys.modules, {'UnityPy': None}):
            with self.assertRaisesRegex(SystemExit, 'pip install UnityPy'):
                client_data.extract('dofus3', '3.8.4.9', Path(folder), download_manifest=asked, fetch_file=asked)
        asked.assert_not_called()

    def test_the_launcher_says_it_beside_the_version_and_dofus2_goes_on(self):
        with mock.patch.object(updater.importlib.util, 'find_spec', return_value=None):
            with self.assertRaisesRegex(ValueError, 'pip install UnityPy'):
                updater.probe_client_files('dofus3', {'current': '3.8.4.9'}, CATALOG)
            row = updater.probe_client_files('dofus2', {'current': '2.73.3.14'}, CATALOG)
        self.assertEqual('2.73.3.14', row['available'])

    def test_every_page_of_the_site_loads_without_it(self):
        # The nested package first: the outer folder has the same name
        folders = [str(ROOT / name) for name in ('fashionistapulp', 'fashionsite')] + [str(ROOT)]
        environment = dict(os.environ, DJANGO_SETTINGS_MODULE=settings.SETTINGS_MODULE,
                           PYTHONPATH=os.pathsep.join(folders))
        result = subprocess.run([sys.executable, '-c', START_THE_SITE], cwd=ROOT / 'fashionsite', env=environment,
                                capture_output=True, text=True, timeout=300)
        self.assertEqual(0, result.returncode, result.stderr[-1500:])
        self.assertGreater(int(result.stdout.split()[-1]), 0)

    def test_the_servers_package_lists_leave_it_out(self):
        for name in ('requirements.txt', 'requirements_aws.txt', 'requirements-docker.txt'):
            with self.subTest(file=name):
                self.assertNotIn('unitypy', (ROOT / name).read_text(encoding='utf-8', errors='replace').lower())

    def test_the_update_guide_lists_it(self):
        guide = (ROOT / 'UPDATE_DATA.md').read_text(encoding='utf-8')
        self.assertIn('UnityPy', guide.split('## Requirements and concurrency', 1)[1])

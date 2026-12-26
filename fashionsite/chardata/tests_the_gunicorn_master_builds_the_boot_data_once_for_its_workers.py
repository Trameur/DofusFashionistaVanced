# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Under --preload the master builds the read-only boot data and forks the workers from a single thread with no connection open."""
import json
import os
import re
import subprocess
import sys
import threading
from unittest import mock

from django.test import SimpleTestCase

from fashionsite import preload

_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENTRYPOINT = os.path.join(_REPO, 'docker-entrypoint.sh')

_PROBE = r'''
import gc, json, threading
import django
django.setup()
from django.db import connections
from fashionsite.preload import preload
preload()
from chardata import encyclopedia_view as view
from chardata.context_processors import listed_game_versions
from fashionistapulp.structure import get_structure
versions = [version for version, _label in listed_game_versions()]
print(json.dumps({
    'threads': [thread.name for thread in threading.enumerate()],
    'frozen': gc.get_freeze_count(),
    'open': [c.alias for c in connections.all() if c.connection is not None],
    'versions': versions,
    'light_core': [v for v in versions if id(get_structure(v)) in view._light_core_cache],
    'monsters': [v for v in versions if v in view._monster_core_by_id_cache],
    'item_keys': [v for v in versions if v in view._version_item_keys_cache],
}))
'''


class ThePreloadedMasterIsSafeToForkTests(SimpleTestCase):

    def test_the_master_ends_on_one_thread_with_frozen_warm_caches_and_no_connection(self):
        env = dict(os.environ, DJANGO_SETTINGS_MODULE='fashionsite.settings_test',
                   PYTHONPATH=os.pathsep.join(path for path in sys.path if path))
        done = subprocess.run([sys.executable, '-c', _PROBE], cwd=os.path.join(_REPO, 'fashionsite'),
                              capture_output=True, text=True, timeout=900, env=env)
        self.assertEqual(0, done.returncode, done.stderr[-3000:])
        state = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertEqual(['MainThread'], state['threads'])
        self.assertGreater(state['frozen'], 0)
        self.assertEqual([], state['open'])
        self.assertTrue(state['versions'])
        for cache in ('light_core', 'monsters', 'item_keys'):
            self.assertEqual(state['versions'], state[cache], cache)


class WithoutPreloadTheCachesWarmInAThreadTests(SimpleTestCase):

    def test_the_dev_path_warms_in_a_thread_and_does_not_preload(self):
        release = threading.Event()
        with mock.patch.object(preload, 'warm_encyclopedia_caches', release.wait), \
                mock.patch.object(preload, 'preload') as preloaded:
            preload.start(False)
            try:
                names = [thread.name for thread in threading.enumerate()]
                self.assertIn('encyclopedia-warmup', names)
            finally:
                release.set()
        preloaded.assert_not_called()

    def test_the_preloaded_path_starts_no_thread(self):
        before = set(threading.enumerate())
        with mock.patch.object(preload, 'preload') as preloaded, \
                mock.patch.object(preload, 'warm_encyclopedia_caches') as warmed:
            preload.start(True)
        preloaded.assert_called_once_with()
        warmed.assert_not_called()
        self.assertEqual(before, set(threading.enumerate()))


class TheContainerPreloadsGunicornTests(SimpleTestCase):

    def test_the_exec_line_carries_preload_and_the_supervisor_sets_the_flag(self):
        with open(ENTRYPOINT, encoding='utf-8') as handle:
            script = handle.read()
        command = re.search(r'^exec python supervise_web.py .* gunicorn (?:.*\\\n)*.*$', script, re.MULTILINE)
        self.assertIsNotNone(command)
        self.assertIn('--preload', command.group(0).split())
        supervisor = os.path.join(os.path.dirname(ENTRYPOINT), 'fashionsite', 'supervise_web.py')
        with open(supervisor, encoding='utf-8') as handle:
            self.assertIn("FASHIONISTA_PRELOAD='1'", handle.read())

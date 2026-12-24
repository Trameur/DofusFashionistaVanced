"""A worker loads its pages on its first request, whichever game that request is for."""
import os
import subprocess
import sys
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

LOAD = """
import sys
from unittest import mock
import django
django.setup()
from django.conf import settings
from fashionistapulp import model_pool
from fashionistapulp.structure import set_current_game_version
settings.DEBUG = False
set_current_game_version(sys.argv[1])
with mock.patch.object(model_pool, 'Model') as built:
    import chardata.fashion_action
print('built', built.call_count)
"""


class TheFirstRequestOfAWorkerMayBeAWakfuPageTests(SimpleTestCase):
    def built_on_load(self, version):
        paths = os.pathsep.join(path for path in sys.path if path)
        with mock.patch.dict(os.environ, {
                'PYTHONPATH': paths, 'DJANGO_SETTINGS_MODULE': os.environ['DJANGO_SETTINGS_MODULE'],
                'FASHIONISTA_WAKFU': '1'}):
            done = subprocess.run([sys.executable, '-c', LOAD, version], cwd=settings.BASE_DIR,
                                  capture_output=True, text=True, timeout=120)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        return done.stdout.splitlines()[-1]

    def test_a_wakfu_first_request_builds_no_dofus_model(self):
        self.assertEqual('built 0', self.built_on_load('wakfu'))

    def test_a_dofus_first_request_builds_the_model_of_its_version(self):
        self.assertEqual('built 1', self.built_on_load('dofus3'))

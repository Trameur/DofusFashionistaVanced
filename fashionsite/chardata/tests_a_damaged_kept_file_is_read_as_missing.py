# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A damaged file of the shared answers counts as none, and the next answer kept takes its place."""
import os
import tempfile

from django.conf import settings
from django.core.cache import caches
from django.test import SimpleTestCase, override_settings

from chardata import turn_limits

FILES = 'django.core.cache.backends.filebased.FileBasedCache'


class ADamagedFileTests(SimpleTestCase):

    def test_it_is_left_out_then_replaced(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        kept = {'BACKEND': FILES, 'LOCATION': folder.name}
        with override_settings(CACHES=dict(settings.CACHES, fights=kept)):
            turn_limits.keep_shared('answer', {1: 2}, 60)
            path = os.path.join(folder.name, os.listdir(folder.name)[0])
            with open(path, 'rb') as file:
                whole = file.read()
            for damaged in (b'', b'junk', whole[:len(whole) // 2], whole[:-3], whole[:-1]):
                with self.subTest(length=len(damaged)):
                    caches['best_turn'].clear()
                    with open(path, 'wb') as file:
                        file.write(damaged)
                    self.assertEqual({}, turn_limits.read_shared(['answer']))
                    turn_limits.keep_shared('answer', {1: 3}, 60)
                    self.assertEqual({'answer': {1: 3}}, turn_limits.read_shared(['answer']))

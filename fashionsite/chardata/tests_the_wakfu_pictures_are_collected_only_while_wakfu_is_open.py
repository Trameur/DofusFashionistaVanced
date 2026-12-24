# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A start with Wakfu closed collects none of its pictures, and a start with it open collects them all."""

import json
import os
import tempfile
from unittest import mock

from django.apps import apps
from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.files.storage import FileSystemStorage
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from fashionistapulp import wakfu_data

PICTURES = ('chardata/items/wakfu/64/1.webp', 'chardata/monsters/wakfu/families/2.webp')
OTHERS = ('chardata/items/60x60/1.webp', 'chardata/spells/Wakfu Ray.png', 'chardata/wakfu-home.css')


class TheWakfuPicturesAreCollectedOnlyWhileWakfuIsOpenTests(SimpleTestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = os.path.join(folder.name, 'source')
        self.root = os.path.join(folder.name, 'collected')
        for name in PICTURES + OTHERS:
            path = os.path.join(self.source, *name.split('/'))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'wb') as handle:
                handle.write(name.encode())

    def _start(self, flag, problems=()):
        """The names in the manifest of one start on the kept folder."""
        finder = mock.Mock()
        finder.list = lambda ignored: (
            (path, FileSystemStorage(self.source)) for path in finders.utils.get_files(
                FileSystemStorage(self.source), ignored))
        staticfiles = apps.get_app_config('staticfiles')
        storages = dict(settings.STORAGES, staticfiles={
            'BACKEND': 'fashionsite.storage.LenientManifestStaticFilesStorage'})
        with override_settings(EXPERIMENTS=dict(settings.EXPERIMENTS, WAKFU=flag),
                               STATIC_ROOT=self.root, STORAGES=storages), \
                mock.patch.object(staticfiles, 'ignore_patterns', ['CVS', '.*', '*~']), \
                mock.patch.object(wakfu_data, 'problems', return_value=list(problems)), \
                mock.patch('sys.stderr'), \
                mock.patch('django.contrib.staticfiles.management.commands.collectstatic.get_finders',
                           return_value=[finder]):
            apps.get_app_config('chardata').ready()
            call_command('collectstatic', interactive=False, verbosity=0)
        with open(os.path.join(self.root, 'staticfiles.json'), encoding='utf-8') as manifest:
            return set(json.load(manifest)['paths'])

    def test_a_closed_start_leaves_out_the_wakfu_folders_and_nothing_else(self):
        self.assertEqual(set(OTHERS), self._start(False))
        self.assertFalse(os.path.exists(os.path.join(self.root, 'chardata', 'items', 'wakfu')))

    def test_opening_wakfu_collects_its_pictures_at_the_next_start(self):
        self._start(False)
        self.assertEqual(set(OTHERS + PICTURES), self._start(True))

    def test_closing_wakfu_again_keeps_the_files_already_served(self):
        self._start(True)
        self.assertEqual(set(OTHERS), self._start(False))
        self.assertTrue(os.path.exists(os.path.join(self.root, *PICTURES[0].split('/'))))

    def test_wakfu_closed_by_its_own_check_leaves_its_pictures_out(self):
        self.assertEqual(set(OTHERS), self._start(True, ['items_wakfu.db is missing']))

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A search lane asks the kernel to end it before the site when memory runs out, and runs its searches when it cannot ask."""
import io
import os
import shutil
import tempfile
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase

from chardata.management.commands import long_search_worker


class TheLaneIsEndedBeforeTheSiteTests(SimpleTestCase):

    def setUp(self):
        super().setUp()
        directory = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, directory, True)
        self.path = os.path.join(directory, 'oom_score_adj')
        self.score_while_searching = []
        for patch in (mock.patch.object(long_search_worker, 'OOM_SCORE_PATH', self.path),
                      mock.patch.object(long_search_worker, 'work_once', side_effect=self.search),
                      mock.patch.object(long_search_worker, 'release'),
                      mock.patch.object(long_search_worker, 'boot'),
                      mock.patch.object(long_search_worker.signal, 'signal')):
            patch.start()
            self.addCleanup(patch.stop)

    def score(self):
        if not os.path.exists(self.path):
            return None
        with open(self.path) as handle:
            return int(handle.read())

    def search(self, *_args, **_kwargs):
        self.score_while_searching.append(self.score())
        return True

    def command(self, *arguments):
        call_command('long_search_worker', *arguments, stdout=io.StringIO())

    def test_the_score_is_raised_before_the_first_search(self):
        self.command('--once')
        self.assertEqual(1, len(self.score_while_searching))
        self.assertGreater(self.score_while_searching[0], 0)

    def test_a_system_without_the_score_still_runs_the_search(self):
        with mock.patch.object(long_search_worker, 'OOM_SCORE_PATH',
                               os.path.join(self.path, 'missing')):
            self.command('--once')
        self.assertEqual([None], self.score_while_searching)

    def test_the_boot_and_the_lane_count_leave_the_score_alone(self):
        self.command('--boot')
        self.command('--lane-count')
        self.assertIsNone(self.score())

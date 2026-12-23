# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A craft or its undo goes out only once the counts typed before it are saved."""

import os
import re

from django.conf import settings
from django.test import SimpleTestCase

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'chardata', 'workshop.js')


class CraftWaitsForTheSaveTests(SimpleTestCase):

    def setUp(self):
        with open(SCRIPT, encoding='utf-8') as handle:
            self.source = handle.read()

    def test_the_craft_and_its_undo_wait_for_the_saves(self):
        for call in (r'return postForm\(cfg\.craftUrlBase', r'return undoCraft\('):
            with self.subTest(call=call):
                self.assertRegex(self.source, r'afterSaves\(function \(\) \{\s*' + call)

    def test_a_waiting_craft_is_dropped_when_the_save_fails(self):
        failed = re.search(r'function saveFailed\(.*?\n    \}', self.source, re.S).group(0)
        self.assertIn('dropWaiting();', failed)

    def test_a_craft_is_not_given_up_while_the_server_may_still_do_it(self):
        post = re.search(r'function postForm\(.*?\n    \}', self.source, re.S).group(0)
        self.assertIn('sendForm(url, data, onceSignal)', post)
        self.assertGreater(int(re.search(r'ONCE_TIMEOUT_MS = (\d+);', self.source).group(1)),
                           1000 * self._server_seconds())

    def _server_seconds(self):
        entry = os.path.join(settings.BASE_DIR, os.pardir, 'docker-entrypoint.sh')
        with open(entry, encoding='utf-8') as handle:
            return int(re.search(r'--timeout (\d+)', handle.read()).group(1))

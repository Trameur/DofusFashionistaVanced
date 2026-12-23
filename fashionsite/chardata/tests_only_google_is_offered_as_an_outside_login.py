# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Google is the only outside sign-in the site answers."""

import re
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import TestCase


class OnlyGoogleIsOffered(TestCase):

    def test_the_twitter_address_does_not_exist_and_calls_nobody(self):
        with mock.patch('requests.sessions.Session.request') as call:
            response = self.client.post('/login/twitter/')
        self.assertEqual(404, response.status_code)
        call.assert_not_called()

    def test_every_settings_file_names_google_alone(self):
        folder = Path(settings.BASE_DIR) / 'fashionsite'
        for name in ('settings.py', 'settings_dev.py'):
            with self.subTest(name=name):
                source = (folder / name).read_text(encoding='utf-8')
                self.assertEqual(['google'], re.findall(r'social_core\.backends\.(\w+)\.', source))

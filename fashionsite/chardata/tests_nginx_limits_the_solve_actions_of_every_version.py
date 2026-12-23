# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The per-address limit nginx puts on a solve holds under the prefix of every version."""

import re

from django.conf import settings
from django.test import SimpleTestCase

from fashionistapulp.fashionista_config import get_fashionista_path
from fashionistapulp.game_versions import GAME_VERSIONS


class EveryVersionIsLimited(SimpleTestCase):

    def test_each_language_and_version_prefix_matches(self):
        with open('%s/docker/nginx.conf' % get_fashionista_path(), encoding='utf-8') as config:
            blocks = re.findall(r'location ~ (\S+) \{([^}]*)', config.read())
        limited = [re.compile(route) for route, body in blocks if 'zone=solver' in body]
        self.assertEqual(1, len(limited))
        languages = [''] + ['/%s' % code for code, _name in settings.LANGUAGES
                            if code != settings.LANGUAGE_CODE]
        for language in languages:
            for version in GAME_VERSIONS.values():
                prefix = '/%s' % version.prefix if version.prefix else ''
                for action in ('fashion', 'continuesearch', 'searchagain', 'closestset'):
                    path = '%s%s/%s/12/' % (language, prefix, action)
                    with self.subTest(path=path):
                        self.assertTrue(limited[0].search(path))

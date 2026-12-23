# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The screenshots an import may carry fit in what nginx lets through, and a larger one stays in the browser."""

import re

from django.template.loader import get_template
from django.test import SimpleTestCase

from chardata.import_capture import MAX_IMAGE_UPLOAD, MAX_IMAGES
from fashionistapulp.fashionista_config import get_fashionista_path
from fashionistapulp.game_versions import GAME_VERSIONS


class AnImportWithScreenshotsPasses(SimpleTestCase):

    def test_nginx_takes_the_largest_import_under_every_version(self):
        with open('%s/docker/nginx.conf' % get_fashionista_path(), encoding='utf-8') as config:
            blocks = re.findall(r'location ~ (\S+) \{([^}]*)', config.read())
        sized = [(re.compile(route), int(size.group(1))) for route, body in blocks
                 for size in [re.search(r'client_max_body_size (\d+)m;', body)] if size]
        self.assertEqual(1, len(sized))
        route, megabytes = sized[0]
        self.assertGreater(megabytes * 1024 * 1024, MAX_IMAGES * MAX_IMAGE_UPLOAD + 1024 * 1024)
        for language in ('', '/fr', '/de'):
            for version in GAME_VERSIONS.values():
                prefix = '/%s' % version.prefix if version.prefix else ''
                self.assertTrue(route.search('%s%s/import/text/' % (language, prefix)), prefix)
        self.assertIsNone(route.search('/fr/import/build/'))

    def test_the_page_sends_no_file_the_server_would_drop(self):
        source = get_template('chardata/text_build.html').template.source
        self.assertIn('var MAX_SENT_BYTES = %d;' % MAX_IMAGE_UPLOAD, source)
        self.assertIn('shot.size <= MAX_SENT_BYTES', source)

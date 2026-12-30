# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The front server compresses style sheets and scripts, and sends them with one cache rule that lets a proxy compress too."""
import re

from django.test import SimpleTestCase

from fashionistapulp.fashionista_config import get_fashionista_path


class StaticTextFilesLeaveCompressedTests(SimpleTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with open('%s/docker/nginx.conf' % get_fashionista_path(), encoding='utf-8') as config:
            cls.config = re.sub(r'(?m)^\s*#.*$', '', config.read())

    def test_compression_covers_the_types_of_css_and_js_for_proxied_requests(self):
        http = self.config[:self.config.index('server {')]
        self.assertRegex(http, r'\bgzip on;')
        self.assertRegex(http, r'\bgzip_vary on;')
        self.assertRegex(http, r'\bgzip_proxied any;')
        types = re.search(r'\bgzip_types ([^;]+);', http).group(1).split()
        for kind in ('text/css', 'application/javascript', 'text/javascript'):
            with self.subTest(kind=kind):
                self.assertIn(kind, types)

    def test_static_files_carry_one_cache_rule_without_a_ban_on_compression(self):
        block = re.search(r'location /static/ \{([^}]*)\}', self.config).group(1)
        self.assertEqual(['"public, max-age=2592000"'], re.findall(r'add_header Cache-Control ([^;]+);', block))
        self.assertNotRegex(block, r'\bexpires\b')

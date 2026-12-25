# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Guide links keep the version, and structured data names each guide's canonical."""
from html import unescape
import json
import re

from django.test import TestCase
from django.utils.translation import gettext, override

from chardata.url_language import SITE_URL


class TheGuidesKeepTheVersionTheReaderChoseTests(TestCase):
    def test_each_home_invitation_opens_the_guides_in_the_same_language_and_version(self):
        for language, version in (('fr', 'touch'), ('en', 'retro'), ('es', 'dofus2')):
            prefix = '' if language == 'en' else '/' + language
            path = '%s/%s/' % (prefix, version)
            with override(language):
                words = gettext('Read the guides')
            page = unescape(self.client.get(path, HTTP_ACCEPT_LANGUAGE=language).content.decode())
            links = re.findall(r'<a\b([^>]*)>\s*' + re.escape(words) + r'\s*</a>', page)
            self.assertEqual([path + 'guides/'] * 3,
                             [re.search(r'href="([^"]+)"', tag).group(1) for tag in links])

    def test_the_item_list_distinguishes_a_touch_guide_from_a_global_one(self):
        html = self.client.get('/touch/guides/', HTTP_ACCEPT_LANGUAGE='en').content.decode()
        scripts = re.findall(r'<script\b[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
                             html, re.S)
        items = next(block['itemListElement'] for block in map(json.loads, scripts)
                     if block.get('@type') == 'ItemList')
        urls = [item['url'] for item in items]
        self.assertIn('href="/touch/guides/lock-and-dodge/"', html)
        self.assertIn(SITE_URL + '/touch/guides/lock-and-dodge/', urls)
        self.assertNotIn(SITE_URL + '/guides/lock-and-dodge/', urls)
        self.assertIn(SITE_URL + '/guides/getting-started/', urls)

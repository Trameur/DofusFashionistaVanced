# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import re
from collections import defaultdict
from html import unescape

from django.test import SimpleTestCase, TestCase

from chardata import guides_content
from chardata.templatetags.head_title import TITLE_LIMIT
from fashionistapulp.game_versions import version_keys

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


class ALongGuideTitleTests(SimpleTestCase):

    def _titles(self):
        for version in version_keys():
            for key in guides_content.GUIDES:
                canonical = guides_content.guide_canonical_version(key, version)
                for language in LANGUAGES:
                    full = guides_content.head_title_and_desc(key, language, version, canonical)[0]
                    yield version, key, language, canonical, full

    def test_every_guide_title_fits(self):
        shortened = 0
        for version, key, language, _canonical, full in self._titles():
            with self.subTest(version=version, key=key, language=language):
                title = guides_content.results_title(full, version)
                self.assertLessEqual(len(title), TITLE_LIMIT, title)
                if len(full) <= TITLE_LIMIT:
                    self.assertEqual(full, title)
                    continue
                shortened += 1
                self.assertIn(guides_content._version_name(version, language), title)
        self.assertGreater(shortened, 0)

    def test_two_pages_canonical_on_their_own_never_share_a_title(self):
        owners = defaultdict(set)
        for version, key, language, canonical, full in self._titles():
            if canonical == version:
                owners[language, guides_content.results_title(full, version)].add((version, key))
        self.assertEqual({}, {title: pages for title, pages in owners.items() if len(pages) > 1})

    def test_a_beta_replaces_the_name_of_its_main(self):
        self.assertEqual('Pets on Dofus Touch Beta',
                         guides_content.results_title('Pets on Dofus Touch: ' + 'n' * 60, 'touchbeta'))

    def test_a_title_without_a_colon_is_kept(self):
        self.assertEqual('N' * 80, guides_content.results_title('N' * 80))


class TheGuidePageTests(TestCase):

    def test_the_results_title_is_short_and_the_preview_stays_whole(self):
        slug = guides_content.slug_for('pvp-resistance', 'fr')
        page = self.client.get('/fr/retro/guides/%s/' % slug).content.decode('utf-8')
        title = unescape(re.search(r'<title>(.*?)</title>', page, re.S).group(1)).strip()
        self.assertTrue(title.startswith('La résistance PvP en Dofus Retro'), title)
        self.assertLessEqual(len(title), TITLE_LIMIT)
        preview = next(tag for tag in re.findall(r'<meta[^>]*>', page) if 'og:title' in tag)
        self.assertIn(' : ', unescape(preview))

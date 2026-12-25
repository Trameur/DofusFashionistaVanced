# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import re
from html import unescape

from django.template import Context, Template
from django.test import SimpleTestCase, TestCase

from chardata.templatetags.head_title import TITLE_LIMIT

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')


def _title(subject, *details):
    names = ' '.join('d%d' % i for i in range(len(details)))
    context = {'d%d' % i: detail for i, detail in enumerate(details)}
    return Template('{% load head_title %}{% head_title s ' + names + ' %}').render(
        Context(dict(context, s=subject)))


class TheTitleGivesUpItsTailFirstTests(SimpleTestCase):

    def test_a_short_title_keeps_everything(self):
        self.assertEqual('Gelano (Dofus 2) - Ring, level 60 · The Dofus Fashionista',
                         _title('Gelano (Dofus 2)', 'Ring, level 60'))

    def test_the_brand_goes_first_then_the_last_detail(self):
        subject = 'N' * 40
        self.assertEqual(subject + ' - Level 12', _title(subject, 'Level 12'))
        self.assertEqual(subject + ' - Level 12', _title(subject, 'Level 12', 'Monster'))

    def test_the_subject_is_never_cut(self):
        self.assertEqual('N' * 80, _title('N' * 80, 'Level 12'))

    def test_an_empty_detail_leaves_no_separator(self):
        self.assertEqual('A · The Dofus Fashionista', _title('A', '', None))

    def test_an_escaped_character_counts_for_one_and_is_escaped_once(self):
        name = "D'" + 'n' * 34
        self.assertEqual("D&#x27;" + 'n' * 34 + ' · The Dofus Fashionista', _title(name))


class SearchTitlesTests(TestCase):

    def _page(self, path):
        response = self.client.get(path)
        self.assertEqual(200, response.status_code, path)
        return response.content.decode('utf-8')

    def _head(self, path):
        page = self._page(path)
        title = unescape(re.search(r'<title>(.*?)</title>', page, re.S).group(1)).strip()
        tag = [t for t in re.findall(r'<meta[^>]*>', page) if 'og:title' in t]
        self.assertEqual(1, len(tag), path)
        return title, unescape(re.search(r'content="([^"]*)"', tag[0]).group(1)).strip()

    def _entities(self):
        for version in ('', '/retro'):
            for listing, kind in (('sets', 'set'), ('monsters', 'monster')):
                page = self._page('%s/encyclopedia/%s/' % (version, listing))
                paths = re.findall(r'href="?(%s/encyclopedia/%s/[^"\s>]+)' % (version, kind), page)
                self.assertTrue(paths, (version, listing))
                for path in list(dict.fromkeys(paths))[:4]:
                    yield version, path
            page = self._page('%s/encyclopedia/' % version)
            paths = re.findall(r'href="?(%s/encyclopedia/item/[^"\s>]+)' % version, page)
            self.assertTrue(paths, version)
            for path in list(dict.fromkeys(paths))[:4]:
                yield version, path

    def test_an_entity_page_names_its_version_and_fits(self):
        for version, path in self._entities():
            with self.subTest(path=path):
                title, preview = self._head(path)
                self.assertEqual(['(Dofus Retro)' if version else '(Dofus 3)'], re.findall(r'\(Dofus[^)]*\)', title))
                self.assertLessEqual(len(title), TITLE_LIMIT, title)
                self.assertTrue(re.search(r'(?i)level \d', title) or len(title) > 36, title)
                self.assertEqual(title, preview)

    def test_the_lists_and_the_most_used_page_fit(self):
        for language in LANGUAGES:
            prefix = '' if language == 'en' else '/' + language
            for version in ('', '/retro', '/touch'):
                for page in ('sets/', 'monsters/', 'monsters/?page=2'):
                    path = '%s%s/encyclopedia/%s' % (prefix, version, page)
                    with self.subTest(path=path):
                        title = self._head(path)[0]
                        self.assertLessEqual(len(title), TITLE_LIMIT, title)

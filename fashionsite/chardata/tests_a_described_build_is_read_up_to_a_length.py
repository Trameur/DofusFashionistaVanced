# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A described build reads the same level whatever separates the word from its number, and both pages that read one keep 500 characters."""
import itertools
import re

from django.test import SimpleTestCase, TestCase

from chardata import nl_parser

FORMER = re.compile(r'(?:niveau|level|nivel|lvl|niv|stufe)\s*[:.]?\s*(\d{1,3})')


class ADescribedBuildIsReadUpToALengthTests(SimpleTestCase):

    def test_every_separator_gives_the_level_it_gave(self):
        for parts in itertools.product(('level', 'niv', 'lvl x'), ('', ' ', '\n ', ':', '.', '-'),
                                       ('', ' ', ':', '.'), ('', '  '), ('7', '1999', 'x')):
            text = ''.join(parts)
            with self.subTest(text=text):
                former, now = FORMER.search(text), nl_parser._NIVEAU_ANNONCE.search(text)
                self.assertEqual(former and (former.span(), former.groups()),
                                 now and (now.span(), now.groups()))

    def test_a_run_of_spaces_is_read_once(self):
        self.assertNotRegex(nl_parser._NIVEAU_ANNONCE.pattern, r'\\s\*\[[^]]*\]\?\\s\*')


class TheDescriptionPageReadsAShortTextTests(TestCase):

    def test_the_page_keeps_the_first_500_characters(self):
        page = self.client.post('/smartbuild/', {'q': 'iop 150 ' + 'a' * 5000})
        self.assertEqual(200, page.status_code)
        self.assertEqual(500, len(page.context['query']))
        self.assertEqual(150, page.context['interpretation']['level'])

    def test_the_boxes_follow_the_first_500_characters(self):
        for before, read in ((0, True), (600, False)):
            with self.subTest(before=before):
                boxes = self.client.post('/understandbuild/', {'build_line': ' ' * before + 'tank'}).json()
                self.assertIs(read, boxes['vit'])

# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The strings of the Wakfu encyclopedia pages, read in the five catalogues."""
import collections
import os
import re

from django.conf import settings
from django.test import SimpleTestCase

LANGUAGES = ('fr', 'en', 'es', 'pt', 'de')
ENTRY = re.compile(r'^(msgctxt "(?:.*)"\n)?msgid ((?:"(?:.*)"\n)+)', re.M)
FIRST, LAST = 'At level %(level)s', 'Sublimation scrolls'
# Words the language writes as English does
SAME_WORD = {
    'fr': {'Runes', 'Sublimations'},
    'es': set(),
    'pt': set(),
    'de': set(),
}


def catalogue(language):
    path = os.path.join(settings.BASE_DIR, 'locale', language, 'LC_MESSAGES', 'django.po')
    with open(path, encoding='utf-8') as source:
        return source.read()


def entries(text):
    """(context, msgid) of every live entry, in order."""
    return [(found.group(1) or '', ''.join(re.findall(r'"(.*)"', found.group(2))))
            for found in ENTRY.finditer(text)]


class WakfuEncyclopediaStringsAreInFiveCataloguesOnceTests(SimpleTestCase):
    def test_no_catalogue_holds_a_msgid_twice(self):
        for language in LANGUAGES:
            counts = collections.Counter(entries(catalogue(language)))
            self.assertGreater(len(counts), 1000)
            self.assertEqual([], [one for one, count in counts.items() if count > 1], language)

    def test_the_encyclopedia_strings_are_the_same_in_every_catalogue_and_translated(self):
        blocks = {}
        for language in LANGUAGES:
            text = catalogue(language)
            start, end = (text.index('msgid "%s"' % one) for one in (FIRST, LAST))
            held = re.findall(r'^msgid "(.+)"\n(?:msgid_plural ".+"\n)?msgstr(?:\[0\])? "(.*)"$',
                              text[start:text.index('\n\n', end)], re.M)
            blocks[language] = dict(held)
        self.assertGreater(len(blocks['fr']), 45)
        for language in LANGUAGES:
            self.assertEqual(set(blocks['fr']), set(blocks[language]), language)
            for msgid, translated in blocks[language].items():
                self.assertTrue(translated, (language, msgid))
                self.assertEqual(set(re.findall(r'%\(\w+\)s', msgid)),
                                 set(re.findall(r'%\(\w+\)s', translated)), msgid)
            if language != 'en':
                self.assertEqual(SAME_WORD[language], {
                    msgid for msgid, translated in blocks[language].items()
                    if msgid == translated}, language)

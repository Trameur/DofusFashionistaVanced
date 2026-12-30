# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A piece that misses a minimum of the build says so in a correct sentence in every language."""
import os
import re

from django.test import SimpleTestCase
from django.utils import translation

LOCALE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'locale')
SAID = {
    'en': "Violates your build's condition:",
    'de': 'Verst\u00f6\u00dft gegen die Bedingung von deinem Build:',
    'es': 'No cumple la condici\u00f3n de tu build:',
    'fr': 'Condition non remplie (ton build)\u00a0:',
    'pt': 'Viola a condi\u00e7\u00e3o de seu build:',
}


class MissedMinimumTests(SimpleTestCase):

    def test_the_sentence_reads_well(self):
        for language, said in SAID.items():
            with self.subTest(language=language), translation.override(language):
                sentence = "Violates %(item)s's condition:"
                with open(os.path.join(LOCALE, language, 'LC_MESSAGES', 'djangojs.po'), encoding='utf-8') as handle:
                    found = re.search('msgid "%s"\\s+msgstr "(.*)"' % re.escape(sentence), handle.read())
                template = found.group(1) if found and found.group(1) else sentence
                self.assertEqual(said.replace('\u00a0', ' '),
                                 (template % {'item': translation.gettext('project')}).replace('\u00a0', ' '))

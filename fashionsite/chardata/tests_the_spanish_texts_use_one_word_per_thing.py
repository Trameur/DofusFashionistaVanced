# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Spanish texts call one thing by one word on every page."""
import os
import re

import polib
from django.test import SimpleTestCase

LOCALE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'locale', 'es', 'LC_MESSAGES')
FORBIDDEN = {
    'the site name takes no article': r'\b(?:[Ee]l|[Ll]a|[Aa]l|[Dd]el) (?:Dofus )?Fashionista\b',
    'a set is a set': r'\b[Cc]onjuntos?\b|\bpanoplia\b',
    'a build is masculine': r'\b(?:una|la|las) builds?\b|\bBuilds guardadas\b',
    'a build score is the score of the build': r'[Pp]untuación del set',
    'an imported build is imported': r'\b(?:[Tt]raer este build|[Tt]rae tu build)\b',
    'an empty slot is secured like an item': r'\b[Bb]loque(?:a|ar) (?:una ranura )?vac',
    'base damage is daños básicos': r'\b[Dd]años? (?:de )?base\b',
    'a build is no equipo': r'optimizar tus equipos',
    'a lock is not a bloqueo': r'este bloqueo',
    'the reader owns the builds': r'encontrar sus builds',
    'a bonus stays bonus': r'\bbonos\b|\b[Bb]onificaci',
    'the texts stay plain': r'[Ee]nchul|Chanfle|porfis|vecindad|Qué rayos',
}
PAGE_TITLES = {
    'Set Builder and Optimizer', 'Dofus Set Builder', 'Your Saved Dofus Sets', 'Build a Dofus Set in 3 Clicks',
}
PAGE_DESCRIPTIONS = (
    'Free Dofus ', 'Tell the optimizer your class', 'Find the Dofus sets you have already built',
)


def texts(name):
    for item in polib.pofile(os.path.join(LOCALE, name)):
        if not item.obsolete:
            for text in [item.msgstr] + list(item.msgstr_plural.values()):
                yield item.msgid, re.sub(r'<[^>]*>|%\(set\)s', '', text)


class TheSpanishTextsUseOneWordPerThingTests(SimpleTestCase):

    def test_no_text_uses_a_second_word(self):
        for name in ('django.po', 'djangojs.po'):
            found = [(why, msgid) for msgid, text in texts(name)
                     for why, pattern in FORBIDDEN.items() if re.search(pattern, text)
                     and msgid not in PAGE_TITLES and not msgid.startswith(PAGE_DESCRIPTIONS)]
            with self.subTest(catalogue=name):
                self.assertEqual([], found)

    def test_the_game_lines_use_the_words_of_the_game(self):
        catalogue = dict(texts('django.po'))
        self.assertEqual('Lanza', catalogue['Lance'])
        self.assertEqual('Ligado a un personaje', catalogue['Linked to the character'])

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The French texts call one thing by one word on every page."""
import os
import re

import polib
from django.test import SimpleTestCase

LOCALE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'locale', 'fr', 'LC_MESSAGES')
FORBIDDEN = {
    'the site name takes no article': r'\b(?:[Ll][ae]|[Dd]u|[Aa]u) (?:Dofus )?Fashionista\b',
    'a set is a panoplie, a result is an équipement': r'\b[Ss]ets?\b',
    'a shared build is a build': r'[Ss]tuffs? [Pp]artagé|score du stuff',
    'an imported build is imported': r'[Rr]apatri',
    'base damage is dommages de base': r'dégâts de base',
    'a value is indiquée': r'non donné',
    'the reader owns the builds': r'retrouver ses builds',
    'an email is an email': r'\b[Ee]-mails?\b|\bcourriels?\b',
    'an account has a nom d’utilisateur': r'[Nn]om de compte',
    'a spell buff is a buff': r'\b[Bb]oosts d.allié|tous les boosts|les boosts\b',
}


def texts(name):
    for item in polib.pofile(os.path.join(LOCALE, name)):
        if not item.obsolete:
            for text in [item.msgstr] + list(item.msgstr_plural.values()):
                yield item.msgid, re.sub(r'<[^>]*>|%\(set\)s', '', text)


class TheFrenchTextsUseOneWordPerThingTests(SimpleTestCase):

    def test_no_text_uses_a_second_word(self):
        for name in ('django.po', 'djangojs.po'):
            found = [(why, msgid) for msgid, text in texts(name)
                     for why, pattern in FORBIDDEN.items() if re.search(pattern, text)]
            with self.subTest(catalogue=name):
                self.assertEqual([], found)

    def test_the_game_lines_use_the_words_of_the_game(self):
        catalogue = dict(texts('django.po'))
        self.assertEqual('Fabrication coopérative impossible', catalogue['Cooperative crafting impossible'])
        self.assertEqual('Attitude', catalogue['Emote'])

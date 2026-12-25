# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The lines shown during a search name the game's things as its players read them."""
import os
import re

from django.test import SimpleTestCase

from chardata.forgemagie_view import _rune_shown_name
from fashionistapulp.structure import get_structure

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'chardata', 'loading.js')
MOUNT = 'Karmeleon'
OTHER_WORDS = {
    'en': r'Explaning|swimming suits|dofuses',
    'fr': r'\b(?:ton|différents|ancien) ensembles?\b|Brakmar|Ra Vits|[ÉE]craser|agriculture|attributs|[Dd]ébattre|Kralove|Envisager|chapeaux',
    'es': r'[Cc]onjuntos?\b(?! de ropa)|Aldea|[Pp]oción|Ra Vits|[Dd]esmenuzando|Cosechando|atributos|Kralove|\buna arma\b',
}


def lines(language):
    with open(SCRIPT, encoding='utf-8') as handle:
        body = re.search(r'var cars%s = \[(.*?)\n\];' % language, handle.read(), re.S).group(1)
    return re.findall(r'^\s*["\'](.+?)["\'],?\s*$', body, re.M)


class TheLoadingLinesUseTheNamesOfTheGameTests(SimpleTestCase):

    def test_no_line_uses_another_word(self):
        for language, pattern in OTHER_WORDS.items():
            with self.subTest(language=language):
                self.assertEqual([], [line for line in lines(language) if re.search(pattern, line)])

    def test_the_rune_and_the_mount_carry_their_name(self):
        mount = get_structure('dofus3').get_item_by_name(MOUNT)
        for language in OTHER_WORDS:
            with self.subTest(language=language):
                said = '\n'.join(lines(language))
                self.assertIn(mount.localized_names.get(language, MOUNT), said)
                self.assertIn(re.sub(r'\bRun[ea]\b', '', _rune_shown_name('dofus3', 'Vi', 'Ra', language)).strip(), said)

    def test_a_wakfu_search_shows_no_line_about_a_thing_of_dofus(self):
        with open(SCRIPT, encoding='utf-8') as handle:
            source = re.search(r'const DOFUS_ONLY = /(.+)/i;', handle.read()).group(1)
        dofus_only = re.compile(source, re.I)
        things = r'Dofus|Kits[ou]|Kramkram|Karmeleon|Chamcham|[Ll][eé]opardo|Feuerfuxe|Kral|Kolo|1/2|12 (?:AP|PA)'
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            with self.subTest(language=language):
                kept = [line for line in lines(language) if not dofus_only.search(line)]
                self.assertEqual([], [line for line in kept if re.search(things, line)])
                self.assertGreater(len(kept), 90)

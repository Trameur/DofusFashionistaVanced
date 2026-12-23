# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The English, French and Spanish guides use the words of the menus and name the versions as the menus do."""
import re

from django.test import SimpleTestCase

from chardata.tests_the_german_and_portuguese_guides_use_the_words_of_the_site import _guides

FRENCH = {
    'a whole gear is a stuff': r'(?<!panoplie \()\b[Ss]ets?\b',
    'the button says Créer un nouvel équipement': r'\bTailler\b',
    'the version is Dofus Retro': r'\b[Rr]étro\b',
    'the version is Dofus 3 Beta': r'\bBêta\b',
    'the site has no article': r'(?i)\b(la|le) Fashionista\b',
    'a mount family takes a capital': r'\bdragodindes?\b',
}
SPANISH = {
    'a set is a set': r'(?i)\bconjuntos?\b(?! de (objetos|datos|oficios|números)\b)(?<!forma de ese conjunto)(?<!: el conjunto)',
    'the gloss is the only panoplia': r'(?i)(?<!set \()\bpanoplias?\b',
    'a stat is a característica': r'(?i)\bestadísticas?\b|\bstats?\b',
    'a bonus is a bonus': r'\b[Bb]onos?\b',
    'the solver keeps its name': r'(?i)\bsolucionador',
    'an item is an objeto': r'(?i)\bítems?\b',
    'health is PdV': r'\bPV\b',
    'transcendence is trascendencia': r'(?i)transcend',
    'a build is masculine': r'(?i)\b(la|las|una|esta|esa|tu propia) builds?\b',
    'a slot is a ranura': r'(?i)\bhuecos\b|\bcasillas\b|\bcasilla de (mascota|escudo)',
    'the button says Asegurar': r'(?i)\bbloquea(r|rlo|ste)?</strong>|\bbloquea (lo que|una pieza|las)\b',
    'the site has no article': r'(?i)\b(la|el|al|del) Fashionista\b',
    'a mount family takes a capital': r'\bdragopavos?\b',
}


class TheGuidesUseTheWordsOfTheSiteTests(SimpleTestCase):

    def _check(self, language, faults):
        texts = list(_guides(language))
        self.assertGreater(len(texts), 150)
        for where, text in texts:
            text = re.sub(r'\[\[[^\]]*\]\]', '', text)
            for reason, pattern in faults.items():
                found = re.search(pattern, text)
                with self.subTest(where=where, reason=reason):
                    self.assertIsNone(found, text[max(0, found.start() - 40):found.end() + 40] if found else '')

    def test_english(self):
        self._check('en', {'a set is a set': r'\bstuffs\b'})

    def test_french(self):
        self._check('fr', FRENCH)

    def test_spanish(self):
        self._check('es', SPANISH)

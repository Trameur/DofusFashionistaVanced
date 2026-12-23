# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The encyclopedia, the inventory and the smithmagic page keep their texts in the code, out of the
catalogues: they use the same words as the rest of the site."""
import re

from django.test import SimpleTestCase
from django.utils import translation

from chardata import encyclopedia_view, forgemagie_view, inventory_view

OTHER_WORDS = {
    'en': r'this version encyclopedia',
    'fr': r'\bBêta\b|\bRétro\b|\broll\b|Toutes faiblesses',
    'es': r'[Cc]onjunto|[Ee]stadística|\bNv\.|[Aa]gregar|\b[Bb]onos?\b|[Bb]onificaci|[Ff]racaso|reliquia|'
          r'forja mágica|\bGelano\b|\bPegue\b|\bescríbalas\b|\bCompruebe\b|casillas Ahora',
}


def texts(value, language):
    """Every text a module keeps for one language, whatever the depth of its tables."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for inner in value.values():
            yield from texts(inner, language)
    elif isinstance(value, (list, tuple)):
        for inner in value:
            yield from texts(inner, language)


class TheTextsInTheCodeUseTheWordsOfTheSiteTests(SimpleTestCase):

    def test_no_text_uses_another_word(self):
        for module in (encyclopedia_view, forgemagie_view, inventory_view):
            tables = [table for table in vars(module).values()
                      if isinstance(table, dict) and {'en', 'fr', 'es'} <= set(table)]
            self.assertTrue(tables)
            for language, pattern in OTHER_WORDS.items():
                with self.subTest(module=module.__name__, language=language):
                    self.assertEqual([], [text for table in tables for text in texts(table[language], language)
                                          if re.search(pattern, text)])

    def test_the_inventory_names_the_option_as_the_options_page_does(self):
        for language in ('en', 'fr', 'es', 'de', 'pt'):
            with self.subTest(language=language), translation.override(language):
                self.assertIn(translation.gettext('Only items from my inventory'),
                              inventory_view._ui_text()['solver_hint'])

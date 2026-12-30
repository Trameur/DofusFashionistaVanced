# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The placeholders of the header search and of the workshop search are short enough for the narrowest field they are shown in."""

from django.test import SimpleTestCase
from django.utils.translation import gettext, override

LONGEST = {'Item, set': 15, 'Type an item name (example: Gelano)': 38}
LONGEST_BY_LANGUAGE = {('de', 'Item, set'): 11, ('de', 'Type an item name (example: Gelano)'): 31,
                       ('fr', 'Type an item name (example: Gelano)'): 28}


class ThePlaceholdersTests(SimpleTestCase):

    def test_each_language_stays_under_the_length_its_field_shows(self):
        for language in ('de', 'es', 'fr', 'pt'):
            for text, longest in LONGEST.items():
                with self.subTest(language=language, text=text), override(language):
                    shown = gettext(text)
                    self.assertNotEqual(text, shown)
                    self.assertLessEqual(len(shown), LONGEST_BY_LANGUAGE.get((language, text), longest))

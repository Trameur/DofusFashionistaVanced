# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The example descriptions of the smart build page name each class as the Spanish game does."""
from django.test import SimpleTestCase
from django.utils import translation

from chardata.nl_build_view import EXAMPLE_QUERIES_BY_LANG


class ExampleClassTests(SimpleTestCase):

    def test_the_spanish_examples_use_the_spanish_names(self):
        english = [example.split()[0] for example in EXAMPLE_QUERIES_BY_LANG['en']]
        with translation.override('es'):
            named = [translation.gettext(name) for name in english]
        self.assertEqual(named, [example.split()[0] for example in EXAMPLE_QUERIES_BY_LANG['es']])

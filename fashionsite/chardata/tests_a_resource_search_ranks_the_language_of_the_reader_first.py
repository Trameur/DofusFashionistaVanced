# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A resource search lists the exact name, then the names that start with it in the language of the reader, then the other languages."""
from unittest import mock

from django.test import SimpleTestCase

from chardata import encyclopedia_view

NAMES = [
    {'en': 'Ferret Hide', 'fr': 'Cuir de Furet'},
    {'en': 'Zipper', 'fr': 'Fermoir'},
    {'en': 'Iron', 'fr': 'Fer'},
    {'en': 'Angel Iron', 'fr': 'Ange de Fer'},
    {'en': 'Ferrite'},
]


def entries():
    made = []
    for number, names in enumerate(NAMES, 1):
        normalized = {lang: name.lower() for lang, name in names.items()}
        made.append({'ankama_id': number, 'subtype': 'resources', 'names': names,
                     'normalized_names': normalized, 'search_blob': ' '.join(normalized.values())})
    return made


class ResourceRankTests(SimpleTestCase):

    def names(self, text, language):
        with mock.patch.object(encyclopedia_view, '_get_resource_search_index', lambda version: entries()):
            return [hit['name'] for hit in encyclopedia_view._search_resources('dofus3', text, language)[0]]

    def test_the_reader_s_language_comes_first(self):
        self.assertEqual(['Fer', 'Fermoir', 'Ferrite', 'Cuir de Furet', 'Ange de Fer'], self.names('fer', 'fr'))
        self.assertEqual(['Ferret Hide', 'Ferrite', 'Iron', 'Zipper', 'Angel Iron'], self.names('fer', 'en'))

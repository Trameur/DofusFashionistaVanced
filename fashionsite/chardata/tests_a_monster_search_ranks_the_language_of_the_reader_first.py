# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The encyclopedia search lists the monster of the exact name, then the names that start with it in the language of the reader, then the other languages."""
from unittest import mock

from django.test import SimpleTestCase

from chardata import encyclopedia_view

MONSTERS = [
    {'en': 'Tofu Plushie', 'fr': 'Peluche Tofu'},
    {'en': 'Tofurby', 'fr': 'Tofurby'},
    {'en': 'Tofu', 'fr': 'Tofu'},
    {'en': 'Black Tofu', 'fr': 'Tofu Noir'},
]


def index(version, language):
    made = []
    for names in MONSTERS:
        aliases = sorted({name.lower() for name in names.values()})
        made.append({'name': names[language], 'name_aliases': aliases, 'search_blob': ' '.join(aliases), 'url': '/'})
    return made


class MonsterRankTests(SimpleTestCase):

    def names(self, language):
        with mock.patch.object(encyclopedia_view, '_get_monster_index', index):
            return [hit['name'] for hit in encyclopedia_view._search_monsters('dofus3', 'tofu', language)[0]]

    def test_the_reader_s_language_comes_first(self):
        self.assertEqual(['Tofu', 'Tofu Noir', 'Tofurby', 'Peluche Tofu'], self.names('fr'))
        self.assertEqual(['Tofu', 'Tofu Plushie', 'Tofurby', 'Black Tofu'], self.names('en'))

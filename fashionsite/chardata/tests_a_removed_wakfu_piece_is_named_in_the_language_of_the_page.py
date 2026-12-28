# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Wakfu piece the game removed is named in the language of the page in the enchantment editor and in an import."""

import contextlib
from types import SimpleNamespace

from django.test import TestCase
from django.utils import translation

from chardata import wakfu_enchant_view, wakfu_encyclopedia_data as data, wakfu_outside_build
from fashionistapulp.structure import get_structure

LANGUAGES = ('en', 'fr', 'es', 'pt')


class ARemovedPieceIsNamedInTheLanguageOfThePageTests(TestCase):

    def setUp(self):
        with contextlib.closing(data.connect()) as conn:
            self.item, *names = conn.execute(
                'SELECT i.id, e.name, f.name, s.name, p.name FROM items i'
                " JOIN item_names e ON e.item = i.id AND e.language = 'en'"
                " JOIN item_names f ON f.item = i.id AND f.language = 'fr'"
                " JOIN item_names s ON s.item = i.id AND s.language = 'es'"
                " JOIN item_names p ON p.item = i.id AND p.language = 'pt'"
                ' WHERE i.removed = 1 AND e.name NOT IN (f.name, s.name, p.name) ORDER BY i.id').fetchone()
        self.names = dict(zip(LANGUAGES, names), de=names[0])

    def test_the_enchantment_editor_names_the_worn_piece(self):
        structure = get_structure('wakfu')
        for language, name in self.names.items():
            with self.subTest(language=language), translation.override(language):
                self.assertEqual({'HEAD': name}, wakfu_enchant_view._worn_names(
                    structure, {'worn': {'HEAD': self.item}}))

    def test_an_import_names_the_piece_it_leaves_out(self):
        for language, name in self.names.items():
            with self.subTest(language=language), translation.override(language):
                assembler = wakfu_outside_build._Assembler(SimpleNamespace(left=[]), None)
                self.assertEqual(name, assembler.item_name(self.item))

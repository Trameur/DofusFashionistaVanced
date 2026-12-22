# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The client writes a spell's name inside a text as a {spell,id,rank::name} link: every text the site shows keeps the name alone."""
import json
import os
import re
import sqlite3

from django.test import SimpleTestCase

from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.game_versions import dofus_versions
from fashionistapulp.spell_text import clean_text, fold_spell_blocks
from fashionistapulp.structure import get_structure, set_current_game_version

HERE = os.path.dirname(os.path.abspath(__file__))
LANGUAGES = {'fr', 'en', 'es', 'pt', 'de'}
LINK = re.compile(r'\{\{?\s*[a-z]+\s*,[^{}]*::|::[^{}]*\}')
TAG = re.compile(r'</?[a-z]+\b[^<>]*>', re.I)


def _texts(value):
    if isinstance(value, dict):
        for key, inner in value.items():
            if key in LANGUAGES and isinstance(inner, str):
                yield key, inner
            else:
                yield from _texts(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _texts(inner)


def _read(folder, version):
    with open(os.path.join(HERE, folder, '%s.json' % version), encoding='utf-8') as handle:
        return json.load(handle)


class NoTextKeepsALinkTests(SimpleTestCase):

    def test_no_spell_or_state_text_of_any_version_keeps_one(self):
        for folder in ('spell_reference', 'spell_states'):
            for version in dofus_versions():
                if not os.path.exists(os.path.join(HERE, folder, '%s.json' % version)):
                    continue
                texts = list(_texts(_read(folder, version)))
                with self.subTest(folder=folder, version=version):
                    self.assertTrue(texts)
                    self.assertEqual([], [text for text in texts if LINK.search(text[1])])

    def test_no_plain_text_of_any_item_database_keeps_one(self):
        for version in dofus_versions():
            connection = sqlite3.connect('file:%s?mode=ro' % get_items_db_path(version).replace('\\', '/'), uri=True)
            self.addCleanup(connection.close)
            tables = [name for name, in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
            found = [(table, value) for table in tables for row in connection.execute('SELECT * FROM "%s"' % table)
                     for value in row if isinstance(value, str) and LINK.search(value)]
            with self.subTest(version=version):
                self.assertIn('items', tables)
                self.assertEqual([], found)

    def test_no_item_or_set_line_or_spell_card_keeps_a_link_or_a_tag(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        for version in dofus_versions():
            set_current_game_version(version)
            structure = get_structure(version)
            blocks = [lines for item in structure.get_items_list() for lines in item.localized_extras.values()]
            blocks += [lines for item_set in structure.get_sets_list()
                       for by_language in item_set.localized_extras.values() for lines in by_language.values()]
            texts = [text for item in structure.get_items_list() for cards in item.spell_tooltips.values()
                     for card in cards.items() for text in card]
            with self.subTest(version=version):
                self.assertTrue(texts)
                for lines in blocks:
                    kept, cards = fold_spell_blocks(lines)
                    texts += [str(line) for line in kept] + list(cards) + list(cards.values())
                self.assertEqual([], [text for text in texts if LINK.search(text) or TAG.search(text)])

    def test_a_dofus2_description_names_the_spell_it_links_to_in_each_language(self):
        rune = next(spell for spells in _read('spell_reference', 'dofus2').values() for spell in spells
                    if spell['id'] == 13669)
        for language, said in {'fr': 'Peut générer des combinaisons élémentaires.',
                               'en': 'Can generate elemental combinations.',
                               'es': 'Puede generar combinaciones elementales.',
                               'pt': 'Pode gerar combinações elementares.',
                               'de': 'Kann Elementar-Kombinationen erzeugen.'}.items():
            with self.subTest(language=language):
                self.assertIn(said, rune['description'][language])


class TheReaderKeepsTheNameOfALinkTests(SimpleTestCase):

    def test_a_link_of_one_or_two_braces_becomes_its_name(self):
        from chardata.tests import itemscraper_module
        clean = itemscraper_module('store_spell_reference').clean_text
        for text in ('Applies {spell,29685,1::Tails} to it.', 'Applies {{spell,29685,1::Tails}} to it.'):
            with self.subTest(text=text):
                self.assertEqual('Applies Tails to it.', clean(text))
        self.assertEqual('Heads or Tails.', clean('{spell,1,1::Heads} or {spell,2,1::Tails}.'))

    def test_a_spell_card_of_an_item_reads_the_name_alone_whatever_the_braces(self):
        for text in ('Can generate a {{spell,24510,1::<color=#ebc304>Telefrag</color>}}.',
                     'Can generate a {spell,24510,1::<font color="#ebc304">Telefrag</font>}.',
                     'Can generate a <b>Telefrag</b>.'):
            with self.subTest(text=text):
                self.assertEqual('Can generate a Telefrag.', clean_text(text))
        self.assertEqual('Less than 5 < 10 HP {kept}', clean_text('Less than 5 < 10 HP {kept}'))

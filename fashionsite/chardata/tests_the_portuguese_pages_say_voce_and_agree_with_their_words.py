# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Portuguese catalog is Brazilian, says você and keeps one gender and one word per thing."""
import os
import re

import polib
from django.test import SimpleTestCase
from django.utils import translation

CATALOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'locale', 'pt', 'LC_MESSAGES',
                       'django.po')


def entries():
    return [entry for entry in polib.pofile(CATALOG) if not entry.obsolete]


def texts(entry):
    return [entry.msgstr] if entry.msgstr else list(entry.msgstr_plural.values())


class ThePortuguesePagesSayVoceAndAgreeWithTheirWordsTests(SimpleTestCase):

    def assert_absent(self, pattern):
        found = [text for entry in entries() for text in texts(entry) if re.search(pattern, text)]
        self.assertEqual([], found)

    def test_no_sentence_says_tu_or_uses_european_words(self):
        self.assert_absent(r'\b([Tt]eus?|[Tt]uas?|[Ff]icheiros?|Escolhe)\b')

    def test_a_build_is_masculine(self):
        self.assert_absent(r'\b(uma|[Aa]|[Dd]as|[Nn]as|[Ss]uas|[Tt]ua) builds?\b')

    def test_a_character_is_masculine(self):
        self.assert_absent(r'\b(uma|[Aa]|da) personagem\b')

    def test_the_site_is_masculine(self):
        self.assert_absent(r'\b(a|da) (Dofus )?Fashionista\b')

    def test_no_english_verb_or_noun_is_left_in_a_sentence(self):
        self.assert_absent(r'\b([Cc]hecar|Resetar|Resetada|features|exo mages|de level|o Wizard|do Char$)\b')

    def test_the_solver_and_its_searches_keep_their_words(self):
        self.assert_absent(r'\bsolucionador\b|\b[Pp]esquisas\b')

    def test_quotes_are_the_brazilian_ones(self):
        self.assert_absent('[«»]')

    def test_a_percent_label_reads_the_same_under_both_spellings(self):
        said = {entry.msgid: entry.msgstr for entry in entries()}
        for stat in ('Melee Damage', 'Ranged Damage', 'Spell Damage', 'Weapon Damage', 'Weapon Resist'):
            with self.subTest(stat=stat):
                self.assertEqual(said['%% ' + stat].replace('%%', '%'), said['% ' + stat])

    def test_each_dofus_label_is_part_of_its_name_in_the_game(self):
        from chardata.options import DOFUS_OPTIONS, get_available_options
        from fashionistapulp.structure import get_structure, set_current_game_version
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('dofus3')
        with translation.override('pt'):
            labels = {entry['key']: str(entry['label']) for entry in get_available_options()['dofuses']}
        self.assertGreater(len(labels), 20)
        for key, label in labels.items():
            name = get_structure().get_item_by_name(DOFUS_OPTIONS[key]).localized_names['pt']
            with self.subTest(key=key):
                self.assertTrue(label == key.capitalize() or label.lower() in name.lower(), (label, name))

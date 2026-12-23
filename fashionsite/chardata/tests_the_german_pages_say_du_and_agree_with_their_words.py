# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The German catalog says du outside the privacy page, keeps one gender and one word per thing."""
import os
import re

import polib
from django.test import SimpleTestCase
from django.utils import translation

LOCALE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'locale', 'de', 'LC_MESSAGES')
ACCOUNT_PAGES = ('manage_account', 'account_deletion', 'email_change', 'solver_busy',
                 'comment_view', 'login_view', 'login.js')
FORMAL = re.compile(r'\b(Sie|Ihnen|Ihr|Ihre[mnrs]?)\b')


def entries(catalog='django.po'):
    return [entry for entry in polib.pofile(os.path.join(LOCALE, catalog)) if not entry.obsolete]


def texts(entry):
    return [entry.msgstr] if entry.msgstr else list(entry.msgstr_plural.values())


class TheGermanPagesSayDuAndAgreeWithTheirWordsTests(SimpleTestCase):

    def assert_absent(self, pattern):
        found = [text for entry in entries() for text in texts(entry) if re.search(pattern, text)]
        self.assertEqual([], found)

    def test_the_account_and_busy_pages_say_du(self):
        checked = 0
        for catalog in ('django.po', 'djangojs.po'):
            for entry in entries(catalog):
                if not any(page in path for path, _line in entry.occurrences for page in ACCOUNT_PAGES):
                    continue
                checked += 1
                with self.subTest(msgid=entry.msgid[:50]):
                    self.assertEqual([], [text for text in texts(entry) if FORMAL.search(text)])
        self.assertGreater(checked, 40)

    def test_a_build_is_masculine(self):
        self.assert_absent(r'\b(welches|erstes|geteiltes|eigenes|bau ein) Build\b(?!-)')

    def test_the_site_is_masculine(self):
        self.assert_absent(r'\b([Dd]ie|aus der|Simulator der|Build der) (Dofus )?Fashionista\b')

    def test_a_level_is_a_stufe(self):
        self.assert_absent(r'(?<!\()\bLevel\b')

    def test_a_turn_is_a_runde(self):
        self.assert_absent(r'\bZug(es)?\b')

    def test_power_is_schlagkraft(self):
        self.assert_absent(r'\b(die|auf) Kraft\b')

    def test_a_stat_is_not_a_statistik(self):
        self.assert_absent(r'\b\w*(anderen|mittelmäßigen|einzelnen|gescrollten) Statistik|Basisstatistik|Statistikgewicht')

    def test_the_labels_that_said_something_else(self):
        wanted = {'Subject': 'Betreff', 'Views': 'Aufrufe', 'pieces': 'Teile', 'Clean Buffs': 'Buffs entfernen',
                  'Switch': 'Tauschen', 'Check the dofuses we are allowed to use':
                  'Kreuze die Dofus an, die wir verwenden dürfen'}
        said = {entry.msgid: entry.msgstr for entry in entries()}
        for msgid, text in wanted.items():
            with self.subTest(msgid=msgid):
                self.assertEqual(text, said[msgid])

    def test_the_infinity_shield_is_not_named_in_french(self):
        self.assert_absent('Bouclier')

    def test_each_dofus_label_is_part_of_its_name_in_the_game(self):
        from chardata.options import DOFUS_OPTIONS, get_available_options
        from fashionistapulp.structure import get_structure, set_current_game_version
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('dofus3')
        with translation.override('de'):
            labels = {entry['key']: str(entry['label']) for entry in get_available_options()['dofuses']}
        self.assertGreater(len(labels), 20)
        for key, label in labels.items():
            name = get_structure().get_item_by_name(DOFUS_OPTIONS[key]).localized_names['de']
            with self.subTest(key=key):
                self.assertTrue(label == key.capitalize() or label.lower() in name.lower(), (label, name))

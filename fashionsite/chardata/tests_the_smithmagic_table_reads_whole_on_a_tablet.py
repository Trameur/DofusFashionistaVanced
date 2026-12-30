# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The smithmagic table of the classic and enhanced designs keeps its words and its rolls whole on a tablet, and the session and rune tables keep their words whole on a phone."""
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning

SHEETS = [(name, stylesheet(name)) for name in ('forms.css', 'responsive.css', 'forgemagie.css', 'enhanced.css')]
TABLE = {'class': 'fm-table fm-workbench-table'}
DESIGNS = ([], ['fm-enhanced'])


class SmithmagicTableTests(SimpleTestCase):

    def test_a_stat_name_breaks_between_words_only(self):
        for html_classes in DESIGNS:
            table = chain_of((('html', {}), ('body', {})), 'table', TABLE, html_classes)
            cell = chain_of((('html', {}), ('body', {}), ('table', TABLE), ('tbody', {}), ('tr', {})), 'td', {}, html_classes)
            for width in (601, 768, 900):
                with self.subTest(html_classes=html_classes, width=width):
                    self.assertEqual('auto', winning(SHEETS, table, 'table-layout', width)[0])
                    self.assertEqual('normal', winning(SHEETS, cell, 'overflow-wrap', width)[0])
                    self.assertEqual('normal', winning(SHEETS, cell, 'word-break', width)[0])

    def test_the_session_and_rune_tables_break_between_words_only_on_a_phone(self):
        for html_classes in DESIGNS:
            table = chain_of((('html', {}), ('body', {})), 'table', {'class': 'fm-table'}, html_classes)
            cell = chain_of((('html', {}), ('body', {}), ('table', {'class': 'fm-table'}), ('tbody', {}), ('tr', {})), 'td', {}, html_classes)
            for width in (360, 390):
                with self.subTest(html_classes=html_classes, width=width):
                    self.assertEqual('auto', winning(SHEETS, table, 'table-layout', width)[0])
                    self.assertEqual('normal', winning(SHEETS, cell, 'overflow-wrap', width)[0])
                    self.assertEqual('normal', winning(SHEETS, cell, 'word-break', width)[0])

    def test_an_enhanced_field_has_room_for_four_characters_and_its_arrows(self):
        chain = chain_of((('html', {}), ('body', {}), ('table', TABLE), ('tbody', {}), ('tr', {}), ('td', {})),
                         'input', {'class': 'pretty-input fm-input', 'type': 'number'}, ['fm-enhanced'])
        for width in (768, 1280):
            with self.subTest(width=width):
                size = winning(SHEETS, chain, 'width', width)[0]
                self.assertGreaterEqual(int(re.match(r'\d+', size).group()), 58)

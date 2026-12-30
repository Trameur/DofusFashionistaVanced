# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a tablet the list of builds breaks its types, roles and classes between words only."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning

SHEETS = [(name, stylesheet(name)) for name in ('forms.css', 'responsive.css', 'enhanced.css')]


class MyBuildsTests(SimpleTestCase):

    def rules(self, media):
        return [rule for name, rules in SHEETS for rule in rules
                if rule['media'] == media and any('load-project' in selector for selector in rule['selectors'])]

    def test_the_type_and_class_columns_break_between_words(self):
        rule = [rule for rule in self.rules('(max-width: 1100px)')
                if '.load-project-table .load-project-line > td:nth-child(n+5) > div' in rule['selectors']]
        self.assertEqual(1, len(rule))
        self.assertEqual(('break-word', True), rule[0]['declarations']['overflow-wrap'])
        self.assertEqual(('normal', True), rule[0]['declarations']['word-break'])
        self.assertIn('.load-project-table .load-project-header a', rule[0]['selectors'])

    def test_the_enhanced_table_is_a_size_smaller_beside_the_menu(self):
        chain = chain_of((('html', {}), ('body', {})), 'table', {'class': 'load-project-table'}, ['fm-enhanced'])
        self.assertEqual('13px', winning(SHEETS, chain, 'font-size', 1024)[0])
        self.assertNotEqual('13px', (winning(SHEETS, chain, 'font-size', 1280) or [None])[0])

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""In the comparison the label of a critical hit and its number stay on one line, the notes under a cell still wrap."""

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import node, stylesheet, winning


class TheCriticalLineTests(SimpleTestCase):

    def white_space(self, tag):
        sheets = [('compare.css', stylesheet('compare.css'))]
        chain = [node('html'), node('table'), node('tr', ('compare-spell-row',)), node('td'), node(tag, ('small-text',))]
        found = winning(sheets, chain, 'white-space', 390)
        return found and found[0]

    def test_the_label_and_the_number_are_not_split(self):
        self.assertEqual('nowrap', self.white_space('span'))

    def test_a_note_wraps(self):
        self.assertNotEqual('nowrap', self.white_space('div'))

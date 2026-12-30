# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The total of a spell opens its bracket without a space, and the filters of the spells page share one line."""
import os
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import declared, stylesheet

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'spells.html')


class SpellsPageDetailTests(SimpleTestCase):

    def test_the_steal_word_starts_right_after_the_bracket(self):
        with open(PAGE, encoding='utf-8') as handle:
            words = re.findall(r"string_(?:min|max) \+= \"( ?)\{% trans 'steals' %\} \"", handle.read())
        self.assertEqual(['', ''], words)

    def test_the_filters_are_centred_on_their_line(self):
        selector = 'html.fm-modern #right-buttons .filter-button'
        self.assertEqual('middle', declared(stylesheet('spells.css'), selector, 'vertical-align')[0])

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A return to the spells page brings the server's turn back, so the browser must not bring back a box that turn did not count."""
import io
import os
import re

from django.test import SimpleTestCase

TEMPLATE = os.path.join(os.path.dirname(__file__), 'templates', 'chardata', 'spells.html')


class TheTurnOptionTests(SimpleTestCase):

    def test_the_browser_restores_no_option_of_the_turn(self):
        with io.open(TEMPLATE, encoding='utf-8') as handle:
            source = handle.read()
        for option in ('id="best-combo-pushback"', 'id="best-combo-start"', 'class="best-combo-state-box"'):
            with self.subTest(option=option):
                tags = re.findall(r'<(?:input|select)[^>]*%s[^>]*>' % re.escape(option), source)
                self.assertEqual(1, len(tags))
                self.assertIn('autocomplete="off"', tags[0])

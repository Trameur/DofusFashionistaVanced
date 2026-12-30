# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a phone the name of a cast of the best turn wraps instead of being cut, in the older designs."""

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import node, stylesheet, winning


class TheCastNamesTests(SimpleTestCase):

    def test_a_cast_name_is_whole_on_a_phone(self):
        sheets = [('spells.css', stylesheet('spells.css'))]
        for panel in ('best-combo', 'best-defense'):
            for classes in ((), ('fm-enhanced',)):
                chain = [node('html', classes), node('div', element_id=panel), node('ol'), node('li'),
                         node('div', ('best-combo-cast-line',)), node('span', ('best-combo-name',))]
                for prop, value in (('white-space', 'normal'), ('overflow', 'visible')):
                    with self.subTest(panel=panel, classes=classes, prop=prop):
                        self.assertEqual(value, winning(sheets, chain, prop, 390)[0])

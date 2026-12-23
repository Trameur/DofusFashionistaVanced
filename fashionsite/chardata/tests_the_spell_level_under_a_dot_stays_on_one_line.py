# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning

DESIGNS = {'classic': ('fm-light',), 'enhanced': ('fm-enhanced', 'fm-light'), 'atelier': ('fm-modern', 'fm-light')}


class TheSpellLevelUnderADotStaysOnOneLineTest(SimpleTestCase):

    def test_a_level_number_does_not_wrap_in_any_design_on_a_phone(self):
        sheets = [(name, stylesheet(name)) for name in (
            'spells.css', 'enhanced.css', 'modern-core.css', 'modern-rest.css', 'responsive.css')]
        for design, classes in DESIGNS.items():
            chain = chain_of([('html', {}), ('div', {'class': 'header-cell'}),
                              ('div', {'class': 'circle-container'})],
                             'div', {'class': 'level-number'}, classes)
            with self.subTest(design=design):
                found = winning(sheets, chain, 'white-space', 390)
                self.assertIsNotNone(found)
                self.assertEqual('nowrap', found[0])

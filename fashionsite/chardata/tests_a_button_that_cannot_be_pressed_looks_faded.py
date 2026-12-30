# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A button that cannot be pressed is faded and keeps the plain pointer in the Atelier and the enhanced classic designs."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import declared, stylesheet


class DisabledButtonTests(SimpleTestCase):

    def test_both_designs_fade_it(self):
        for sheet, design in (('modern-core.css', 'fm-modern'), ('enhanced.css', 'fm-enhanced')):
            with self.subTest(sheet=sheet):
                rules, button = stylesheet(sheet), 'html.%s .button-generic:disabled' % design
                self.assertLess(float((declared(rules, button, 'opacity') or ('1',))[0]), 0.7)
                self.assertEqual('default', declared(rules, button, 'cursor')[0])

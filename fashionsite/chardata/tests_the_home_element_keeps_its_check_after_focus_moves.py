# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The selected radio draws its check inside space shared by every element pill."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import declared, stylesheet


class HomeElementTests(SimpleTestCase):
    def test_the_check_uses_the_same_padding_before_and_after_selection(self):
        css = stylesheet('modern-home.css')
        pill = 'html.fm-modern .fm-el-pill'
        checked = pill + ':has(input:checked)'
        mark = checked + '::after'
        self.assertEqual(('0 18px 0 10px', False), declared(css, pill, 'padding'))
        self.assertIsNone(declared(css, checked, 'padding'))
        self.assertEqual(('absolute', False), declared(css, mark, 'position'))
        self.assertEqual(('""', False), declared(css, mark, 'content'))
        self.assertEqual(('solid currentColor', False), declared(css, mark, 'border'))
        self.assertEqual(('0 2px 2px 0', False), declared(css, mark, 'border-width'))
        self.assertIn('rotate(45deg)', declared(css, mark, 'transform')[0])

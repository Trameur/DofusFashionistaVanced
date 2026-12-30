# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A folder name written in one long word wraps in the title of its pieces instead of widening the page."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning


class ALongFolderNameTests(SimpleTestCase):

    def test_the_title_breaks_inside_a_word(self):
        sheets = [('inventory.css', stylesheet('inventory.css'))]
        for classes in (['fm-modern', 'fm-light'], ['fm-light']):
            with self.subTest(classes=classes):
                title = chain_of([('html', {})], 'div', {'class': 'inv-section-title big-text'}, classes)
                self.assertEqual('anywhere', winning(sheets, title, 'overflow-wrap', 1280)[0])

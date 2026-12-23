# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The needle is a white picture: on a button with dark text it is darkened, in both modern designs."""
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase

DARKENED = {
    'modern-core.css': ('html.fm-modern:not(.fm-dark) .rerun-button img.button-img',),
    'modern-solution-parts.css': ('html.fm-modern .fm-buildbar .fm-buildbar-end a.rerun-button.menu_link img.button-img',),
    'enhanced.css': ('html.fm-enhanced .fm-sol-rerun-row .rerun-button img.button-img',
                     'html.fm-enhanced:not(.fm-dark) .rerun-button img.button-img'),
}


class TheRebuildIconIsDarkOnLightButtonsTests(SimpleTestCase):

    def test_each_design_darkens_it(self):
        for sheet, selectors in DARKENED.items():
            with self.subTest(sheet=sheet):
                with open(finders.find('chardata/' + sheet), encoding='utf-8') as handle:
                    self.assertIn(', '.join(selectors) + '{ filter:brightness(0); }', handle.read())

    def test_the_bar_of_the_other_pages_keeps_it_white_on_its_dark_outlined_button(self):
        for sheet in ('modern-core.css', 'modern-nav.css', 'modern-rest.css'):
            with self.subTest(sheet=sheet):
                with open(finders.find('chardata/' + sheet), encoding='utf-8') as handle:
                    darkened = [line for line in handle if 'brightness(0)' in line and '.fm-buildbar' in line]
                self.assertEqual([], darkened)

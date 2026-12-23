# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The alert badges of a shared build card reach 4.5 to 1 in the dark theme of every design."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import contrast, declared, stylesheet

# The badge of each design in the dark theme, as a browser composes it
DARK_BADGES = {'classic': (62, 34, 31), 'enhanced': (66, 38, 24), 'atelier': (66, 38, 24)}


def _channels(value):
    digits = value.lstrip('#')
    return tuple(int(digits[index:index + 2], 16) for index in (0, 2, 4))


class TheAlertBadgeTests(SimpleTestCase):

    def test_both_badges_reach_the_text_contrast_on_the_dark_cards(self):
        sheet = stylesheet('sharedbuilds.css')
        for name in ('.build-alert-badge', '.build-alert-badge-danger'):
            colours = declared(sheet, 'html.fm-dark ' + name, 'color')
            self.assertTrue(colours, name)
            for design, badge in DARK_BADGES.items():
                with self.subTest(badge=name, design=design):
                    self.assertGreaterEqual(contrast(_channels(colours[0]), badge), 4.5)

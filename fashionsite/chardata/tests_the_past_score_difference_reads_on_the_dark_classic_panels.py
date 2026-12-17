# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The score difference in "Recent solutions" reads at 4.5:1 or more on the panel of both dark Classic designs, and the light themes and the Atelier keep their colours."""
import os
import re

from django.test import SimpleTestCase

from chardata.tests_the_solution_item_cards_read_clearly import _contrast

STATIC = os.path.join(os.path.dirname(__file__), 'static', 'chardata')
DELTA = '.solution-history-entry-score-delta'
NEGATIVE = DELTA + '-negative'
POSITIVE = DELTA + '-positive'
#: The panel as a browser draws it
DARK_PANELS = {'Classic': '#151515', 'enhanced Classic': '#211a10'}


def declared(name, selector, prop):
    """The value a stylesheet gives to prop in the rule of exactly that selector, or None."""
    with open(os.path.join(STATIC, name), encoding='utf-8') as handle:
        rule = re.search(r'(?:^|\})\s*%s\s*\{([^}]*)\}' % re.escape(selector), handle.read())
    found = rule and re.search(r'(?:^|[;\s])%s\s*:\s*([^;]+);' % prop, rule.group(1))
    return found.group(1).strip() if found else None


def over(colour, opacity, background):
    """The colour drawn at that opacity on the background."""
    pairs = ((int(colour[i:i + 2], 16), int(background[i:i + 2], 16)) for i in (1, 3, 5))
    return '#' + ''.join('%02x' % round(opacity * top + (1 - opacity) * below) for top, below in pairs)


class TheScoreDifferenceTests(SimpleTestCase):

    def test_it_reads_at_four_and_a_half_to_one_on_both_dark_classic_panels(self):
        opacity = float(declared('solution.css', DELTA, 'opacity'))
        for sign in (NEGATIVE, POSITIVE):
            colour = declared('solution_darktheme.css', sign, 'color') or declared('solution.css', sign, 'color')
            for design, panel in DARK_PANELS.items():
                with self.subTest(design=design, sign=sign):
                    self.assertGreaterEqual(_contrast(over(colour, opacity, panel), panel), 4.5)

    def test_the_light_themes_and_the_atelier_keep_their_own_red(self):
        self.assertEqual('#9d2b20', declared('solution.css', NEGATIVE, 'color'))
        self.assertIsNone(declared('solution_lighttheme.css', NEGATIVE, 'color'))
        self.assertEqual('var(--fm-bad)',
                         declared('modern-solution-parts.css', 'html.fm-modern ' + NEGATIVE, 'color'))

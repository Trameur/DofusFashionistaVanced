# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The success, failure and roll quality colours of the smithmagic page read at 4.5:1 or more on the panels of both Classic designs."""
import re

from django.template.loader import get_template
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning
from chardata.tests_the_solution_item_cards_read_clearly import _contrast

SHEETS = [('forgemagie.css', stylesheet('forgemagie.css'))]
#: The panels as a browser draws them
PANELS = {'fm-light': ('#e8dfcb', '#e4e6bc'), 'fm-dark': ('#2a2114', '#212121')}
PAGE = (('html', {}), ('body', {}), ('div', {'class': 'fm-page tools-atelier'}))


class TheSmithmagicColoursTests(SimpleTestCase):

    def check(self, element, ancestors=()):
        for theme, panels in PANELS.items():
            found = winning(SHEETS, chain_of(PAGE + ancestors, element[0], element[1], (theme,)), 'color', 1280)
            self.assertIsNotNone(found, (theme, element))
            for panel in panels:
                with self.subTest(theme=theme, element=element, panel=panel):
                    self.assertGreaterEqual(_contrast(found[0].replace('!important', '').strip(), panel), 4.5)

    def test_the_results_and_the_warnings(self):
        for name in ('fm-ok', 'fm-bad', 'fm-warn', 'fm-sim-stop'):
            self.check(('p', {'class': name}))
        self.check(('td', {}), (('table', {}), ('tbody', {}), ('tr', {'class': 'fm-exo-line'})))
        for name in ('fm-sim-h-sc', 'fm-sim-h-sn', 'fm-sim-h-ec'):
            self.check(('span', {'class': name}), (('div', {'class': 'fm-sim-history'}),))

    def test_the_label_of_every_roll_quality(self):
        source = get_template('chardata/forgemagie.html').template.source
        colours = re.findall(r"label = t\.quality_\w+; color = '#(\w{6})'", source)
        self.assertEqual(6, len(colours))
        rules = {'fm-light': {}, 'fm-dark': {}}
        for rule in SHEETS[0][1]:
            for selector in rule['selectors']:
                found = re.fullmatch(r'(html\.fm-dark )?\.fm-quality-label span\[style\*="(\d+)"\]', selector)
                if found:
                    rules['fm-dark' if found.group(1) else 'fm-light'][found.group(2)] = rule['declarations']['color']
        for theme, panels in PANELS.items():
            for colour in colours:
                style = 'color: rgb(%d, %d, %d);' % tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))
                drawn = [value for part, value in rules[theme].items() if part in style]
                self.assertEqual(1, len(drawn), (theme, style))
                for panel in panels:
                    with self.subTest(theme=theme, colour=colour, panel=panel):
                        self.assertGreaterEqual(_contrast(drawn[0][0].replace('!important', '').strip(), panel), 4.5)

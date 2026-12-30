# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The comparison shows plain values in a normal weight and the best one of each row bold in a readable accent colour."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, contrast, read_css, rgb, stylesheet, winning

PAGE = (('html', {}), ('body', {}), ('table', {'class': 'compare-page compare-sets-4'}), ('tbody', {}), ('tr', {}),
        ('td', {}), ('table', {'class': 'solution-stat-table'}), ('tbody', {}), ('tr', {}))
CELL = 'solution-stat-summary-value-cell'
DESIGNS = {'fm-modern': 'modern-compare.css', 'fm-enhanced': 'enhanced.css'}


def sheets(design):
    core = ['modern-core.css'] if design == 'fm-modern' else []
    return [(name, stylesheet(name)) for name in core + ['solution.css', 'compare.css', DESIGNS[design]]]


class BestValueTests(SimpleTestCase):

    def winner(self, design, prop, ancestors, tag, classes=''):
        found = winning(sheets(design), chain_of(ancestors, tag, {'class': classes}, [design]), prop, 1280)
        return found and found[0]

    def test_a_plain_value_has_a_normal_weight(self):
        for design in DESIGNS:
            with self.subTest(design=design):
                self.assertEqual('400', self.winner(design, 'font-weight', PAGE, 'td', CELL))

    def test_the_atelier_values_use_the_font_that_has_a_normal_weight(self):
        self.assertEqual('var(--fm-font-body)', self.winner('fm-modern', 'font-family', PAGE, 'td', CELL))

    def test_the_best_value_is_bold_in_the_accent_colour(self):
        cell = PAGE + (('td', {'class': CELL}),)
        for design in DESIGNS:
            for where, target in (('spell', (PAGE, 'td', CELL + ' compare-spell-best')),
                                  ('stat', (cell, 'b')),
                                  ('stat with a tip', (cell + (('span', {'class': 'spell-tip'}),), 'b'))):
                with self.subTest(design=design, where=where):
                    self.assertEqual('700', self.winner(design, 'font-weight', *target))
                    self.assertEqual('var(--fm-accent-text)', self.winner(design, 'color', *target))

    def test_the_accent_colour_reads_on_the_panels_of_both_themes(self):
        for name in ('modern.css', 'enhanced.css'):
            values = {}
            for rule in stylesheet(name):
                for selector in rule['selectors']:
                    for prop in ('--fm-accent-text', '--fm-surface', '--fm-surface-2'):
                        if prop in rule['declarations'] and selector.startswith('html.fm-'):
                            values.setdefault(selector, {})[prop] = rule['declarations'][prop][0]
            themes = [found for found in values.values() if len(found) == 3]
            self.assertGreaterEqual(len(themes), 2, name)
            for found in themes:
                for surface in ('--fm-surface', '--fm-surface-2'):
                    with self.subTest(sheet=name, surface=found[surface]):
                        self.assertGreaterEqual(
                            contrast(rgb(found['--fm-accent-text'])[0], rgb(found[surface])[0]), 4.5)

    def test_the_atelier_spell_icon_fits_its_column(self):
        icon = winning(sheets('fm-modern'), chain_of(PAGE + (('td', {}),), 'img', {'class': 'compare-spell-icon'},
                                                     ['fm-modern']), 'width', 1280)
        self.assertEqual('20px', icon[0])
        self.assertIn('20px minmax(0,1fr)', read_css('modern-compare.css'))

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, contrast, rgb, stylesheet, winning

READABLE = 4.5
CLASSIC_LIGHT = ('fm-light',)
CLASSIC_DARK = ('fm-dark',)
ATELIER_LIGHT = ('fm-modern', 'fm-light')


class TheSmallColouredTextsReadOnTheirOwnBackgroundTest(SimpleTestCase):

    def ratio(self, names, classes, ancestors, tag, attrs, background):
        sheets = [(name, stylesheet(name)) for name in names]
        colour = winning(sheets, chain_of([('html', {})] + ancestors, tag, attrs, classes), 'color', 1400)[0]
        return contrast(rgb(colour)[0], rgb(background)[0])

    def test_the_button_that_adds_a_maximum_shows_on_its_classic_brown_section(self):
        found = self.ratio(('common_lighttheme.css', 'setup.css', 'responsive.css'), CLASSIC_LIGHT,
                           [('div', {'class': 'setup-preview'}), ('details', {'class': 'wm-section wm-max-section'})],
                           'button', {'class': 'button-thin-foreground'}, '#3d200d')
        self.assertGreaterEqual(found, READABLE)

    def test_the_element_letters_read_on_the_spell_header(self):
        cases = [('spells_lighttheme.css', CLASSIC_LIGHT, '#cacca7', ('fire', 'air', 'earth')),
                 ('spells_darktheme.css', CLASSIC_DARK, '#333333', ('fire', 'water', 'air', 'earth'))]
        for sheet, classes, background, elements in cases:
            for element in elements:
                with self.subTest(sheet=sheet, element=element):
                    found = self.ratio((sheet, 'responsive.css'), classes, [('div', {'class': 'header-cell'})],
                                       'div', {'class': 'level-number ' + element}, background)
                    self.assertGreaterEqual(found, READABLE)

    def test_the_water_and_air_letters_read_on_the_atelier_spell_header(self):
        for element in ('water', 'air'):
            with self.subTest(element=element):
                found = self.ratio(('modern-core.css', 'modern-rest.css', 'responsive.css'), ATELIER_LIGHT,
                                   [('div', {'class': 'header-cell'})], 'div',
                                   {'class': 'level-number ' + element}, '#e4d8be')
                self.assertGreaterEqual(found, READABLE)

    def test_the_negative_values_read_on_the_dark_stat_rows(self):
        cases = [('forms_darktheme.css', 'red-text'), ('solution_darktheme.css', 'solution-negative-stat-text')]
        for sheet, name in cases:
            with self.subTest(sheet=sheet):
                found = self.ratio((sheet,), CLASSIC_DARK, [], 'span', {'class': name}, '#333333')
                self.assertGreaterEqual(found, READABLE)

    def test_the_best_spell_of_a_comparison_reads_on_the_classic_stat_rows(self):
        found = self.ratio(('compare.css',), CLASSIC_LIGHT, [('tr', {})], 'td',
                           {'class': 'compare-spell-best'}, '#cacca7')
        self.assertGreaterEqual(found, READABLE)

    def test_the_account_links_read_on_the_classic_light_header(self):
        found = self.ratio(('responsive.css',), CLASSIC_LIGHT, [('div', {'class': 'login'})], 'a', {},
                           '#cacca7')
        self.assertGreaterEqual(found, READABLE)

    def test_the_picture_sizes_read_on_the_enhanced_buttons(self):
        sheets = [(name, stylesheet(name)) for name in ('solution_overrides.css', 'responsive.css')]
        for theme in ('fm-light', 'fm-dark'):
            with self.subTest(theme=theme):
                share = float(winning(sheets, chain_of([('html', {})], 'span', {'class': 'build-card-dims'},
                                                       ('fm-enhanced', theme)), 'opacity', 1400)[0])
                text, button = rgb('#3a2a0c')[0], rgb('#e3ba4b')[0]
                mixed = tuple(share * top + (1 - share) * low for top, low in zip(text, button))
                self.assertGreaterEqual(contrast(mixed, button), READABLE)

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Names keep their letters together, and buttons keep a gap, on the narrow screens that cut them."""

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning

SHEETS = [(name, stylesheet(name)) for name in ('forms.css', 'solution.css', 'responsive.css', 'enhanced.css')]


def rule(selector, media):
    return next((rule['declarations'] for name, rules in SHEETS for rule in rules
                 if rule['media'] == media and selector in rule['selectors']), {})


class NarrowScreenTests(SimpleTestCase):

    def test_the_characteristics_panel_leaves_its_width_to_the_names(self):
        name = '.solution-stat-summary .solution-stat-table .solution-stat-summary-name'
        self.assertEqual(('2px', True), rule(name, '(max-width: 900px)')['margin-left'])
        self.assertEqual(('0', True), rule('html.fm-enhanced ' + name, '(max-width: 480px)')['margin-left'])

    def test_the_long_german_names_are_smaller_or_hyphenated(self):
        self.assertIn('font-size', rule('html.fm-enhanced:lang(de) .wm-name', '(max-width: 389px)'))
        self.assertEqual('auto', rule('html.fm-enhanced:lang(de) .solution-item-name-div', '(max-width: 480px)')['hyphens'][0])
        self.assertIn('font-size', rule('html.fm-enhanced:lang(de) .solution-stat-summary .solution-stat-table '
                                        '.solution-stat-summary-name', '(max-width: 480px)'))

    def test_the_build_list_beside_the_menu_breaks_no_word_and_uses_less_padding(self):
        chain = chain_of((('html', {}), ('body', {})), 'table', {'class': 'load-project-table'}, ['fm-enhanced'])
        self.assertEqual('12px', winning(SHEETS, chain, 'font-size', 901)[0])
        self.assertEqual('13px', winning(SHEETS, chain, 'font-size', 1024)[0])
        self.assertFalse([rule for _name, rules in SHEETS for rule in rules for selector in rule['selectors']
                          if (rule['media'] or '').startswith('(min-width: 901px)') and 'nth-child(n+5)' in selector
                          and rule['declarations'].get('overflow-wrap', ('',))[0] == 'anywhere'])

    def test_the_help_mark_of_an_option_stands_beside_it_on_a_phone(self):
        label = rule('html.fm-enhanced #table-checkboxes label:has(+ .build-boxes-tip)', '(max-width: 480px)')
        self.assertEqual('inline-flex', label['display'][0])
        self.assertEqual('calc(100% - 30px)', label['width'][0])

    def test_the_hint_of_the_minimum_field_has_room(self):
        field = rule('html:is(.fm-modern, .fm-enhanced) .stat-filter-row .filter-stat-min', None)
        self.assertEqual([('8px', True), ('4px', True)], [field['padding-left'], field['padding-right']])

    def test_neighbouring_buttons_have_a_gap(self):
        self.assertEqual('4px', rule('html.fm-enhanced .proj-info-side .copy-action-link', None)['margin-left'][0])
        self.assertEqual('2px 4px 2px 0', rule('.share-text-row > .button-generic', None)['margin'][0])

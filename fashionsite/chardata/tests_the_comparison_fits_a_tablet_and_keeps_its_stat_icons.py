# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On a tablet the comparison stacks its two columns and scrolls its wide tables, and no design squeezes the stat icons."""
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, read_css, stylesheet, winning

SHEETS = [(name, stylesheet(name)) for name in ('solution.css', 'responsive.css', 'enhanced.css', 'compare.css')]
PAGE = (('html', {}), ('body', {}), ('table', {'class': 'compare-page'}), ('tbody', {}), ('tr', {}))
STATS = (('html', {}), ('body', {}), ('div', {'class': 'maincontent'})) + PAGE[2:] + (('td', {}), ('table', {'class': 'solution-stat-table'}), ('tbody', {}), ('tr', {}),
                ('td', {'class': 'solution-stat-summary-icon-cell'}))


class ComparisonOnATabletTests(SimpleTestCase):

    def column(self, prop, width, classes=('fm-enhanced',), sets=2):
        page = tuple((tag, {'class': 'compare-page compare-sets-%d' % sets} if tag == 'table' else attrs)
                     for tag, attrs in PAGE)
        found = winning(SHEETS, chain_of(page, 'td', {}, list(classes)), prop, width)
        return found and found[0]

    def test_the_enhanced_columns_stack_up_to_a_small_laptop(self):
        for width in (390, 768, 1024, 1100):
            with self.subTest(width=width):
                self.assertEqual('block', self.column('display', width))
                self.assertEqual('border-box', self.column('box-sizing', width))

    def test_the_enhanced_columns_stand_side_by_side_on_a_wide_screen(self):
        self.assertNotEqual('block', self.column('display', 1280))

    def test_the_classic_columns_stack_as_long_as_the_page_hides_what_passes_its_edge(self):
        for width, stacked in ((390, True), (768, True), (900, True), (1024, False)):
            with self.subTest(width=width):
                self.assertEqual(stacked, self.column('display', width, ()) == 'block')

    def test_more_sets_keep_the_columns_stacked_on_wider_screens(self):
        for classes, sets, width, stacked in (
                ((), 3, 1023, True), ((), 3, 1280, False), ((), 4, 1280, True), ((), 4, 1920, True),
                (('fm-enhanced',), 3, 1280, False), (('fm-enhanced',), 4, 1280, True)):
            with self.subTest(classes=classes, sets=sets, width=width):
                self.assertEqual(stacked, self.column('display', width, classes, sets) == 'block')

    def test_an_open_target_picker_is_shown_whole_above_every_scrolling_table(self):
        css = read_css('compare.css')
        whole = css.index('.compare-spell-preview-table:has(.compare-target-picker:not([hidden]))')
        self.assertGreater(whole, css.rindex('overflow-x: auto'))

    def test_the_atelier_columns_do_not_stack_for_the_number_of_sets(self):
        self.assertEqual(self.column('display', 1280, ('fm-modern',), 2),
                         self.column('display', 1280, ('fm-modern',), 4))

    def test_a_table_too_wide_for_its_stacked_column_scrolls(self):
        for classes, widths in (([], (390, 768, 900)), (['fm-enhanced'], (390, 768, 901, 1100))):
            for width in widths:
                with self.subTest(classes=classes, width=width):
                    chain = chain_of(PAGE + (('td', {}),), 'table', {'class': 'solution-stat-table'}, classes)
                    found = winning(SHEETS, chain, 'overflow-x', width)
                    self.assertEqual('auto', found and found[0])

    def width_limit(self, icon, width, classes):
        chain = chain_of(STATS, 'img', {'class': icon}, classes)
        found = winning(SHEETS, chain, 'max-width', width)
        return found and found[0]

    def test_the_stat_icons_keep_their_width_in_every_design(self):
        for classes in ([], ['fm-enhanced'], ['fm-modern']):
            for width in (360, 768, 1280):
                with self.subTest(classes=classes, width=width):
                    self.assertEqual('none', self.width_limit('solution-stat-summary-icon', width, classes))

    def test_the_spell_icons_give_way_on_a_phone_only(self):
        for classes in ([], ['fm-enhanced']):
            with self.subTest(classes=classes):
                self.assertEqual('none', self.width_limit('compare-spell-icon', 768, classes))
                self.assertNotEqual('none', self.width_limit('compare-spell-icon', 390, classes))

    def test_the_classic_column_titles_shrink_on_the_smallest_phones_only(self):
        for tag in ('td', 'th'):
            title = STATS[:-1] + ((tag, {'align': 'center'}),)
            for width, size in ((360, '12px'), (390, None)):
                with self.subTest(tag=tag, width=width):
                    found = winning(SHEETS, chain_of(title, 'b', {}, []), 'font-size', width)
                    self.assertEqual(size, found and found[0])

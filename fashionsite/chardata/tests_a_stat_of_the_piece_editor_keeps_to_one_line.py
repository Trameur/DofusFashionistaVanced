# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""In the piece editor a stat keeps its name, value and cross on one line, a name is never cut, and a finger can hit each control."""
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import declared, read_css, stylesheet

PARTS = stylesheet('modern-solution-parts.css')
OVERRIDES = stylesheet('solution_overrides.css')
CARD = 'html.fm-modern .solution-item-section .expand-container.fm-open'
ROW = CARD + ' .sol-stat-edit-row'
CLASSICS = ('html:not(.fm-modern, .fm-enhanced)', 'html.fm-enhanced')
PHONE = '(max-width:759px)'
CLASSIC_PHONE = '(max-width: 759px)'
NAME = ' > span:not(.save-feedback)'


def pixels(value):
    return float(value.replace('px', ''))


def container(condition):
    css = read_css('modern-solution-parts.css')
    return re.search(r'@container fm-stat-editor \(%s\)\{(.*?)\n\}' % re.escape(condition), css, re.S).group(1)


class TheAtelierRowTests(SimpleTestCase):

    def test_the_name_the_value_and_the_cross_share_a_line(self):
        self.assertEqual('1 1 0', declared(PARTS, ROW + NAME, 'flex')[0])
        orders = [declared(PARTS, ROW + part, 'order')[0] for part in (NAME, ' > input', ' > button')]
        self.assertEqual(['1', '2', '3'], orders)
        self.assertLessEqual(pixels(declared(PARTS, ROW + ' > input', 'width')[0]), 64)

    def test_a_word_of_a_name_is_never_split_or_covered(self):
        self.assertEqual('min-content', declared(PARTS, ROW + NAME, 'min-width')[0])
        self.assertEqual('normal', declared(PARTS, ROW + NAME, 'overflow-wrap')[0])
        self.assertEqual('manual', declared(PARTS, ROW + NAME, 'hyphens')[0])
        self.assertEqual('wrap', declared(PARTS, ROW, 'flex-wrap')[0])

    def test_two_columns_wait_for_a_wide_card_and_leave_the_other_rows_whole(self):
        self.assertEqual('fm-stat-editor / inline-size', declared(
            PARTS, CARD + ' > .solution-item-expand-content:has(.sol-stat-add-row)', 'container')[0])
        wide = container('min-width:440px')
        self.assertIn('grid-template-columns:repeat(2,minmax(0,1fr))', wide)
        self.assertRegex(wide, r'> :not\(\.sol-stat-edit-row\)\{ grid-column:1 / -1; \}')

    def test_the_saved_mark_takes_no_room(self):
        self.assertEqual('absolute', declared(PARTS, ROW + ' > .save-feedback', 'position')[0])

    def test_a_phone_gets_controls_of_at_least_32_pixels(self):
        self.assertGreaterEqual(pixels(declared(PARTS, ROW, '--fm-cross', PHONE)[0]), 32)
        for part in (' > input', ' > button'):
            with self.subTest(part=part):
                self.assertGreaterEqual(pixels(declared(PARTS, ROW + part, 'min-height', PHONE)[0]), 32)


class TheClassicRowsOnAPhoneTests(SimpleTestCase):

    def test_a_long_name_moves_the_value_below_instead_of_being_cut(self):
        for design in CLASSICS:
            with self.subTest(design=design):
                row = design + ' .sol-stat-edit-row'
                self.assertEqual('wrap', declared(OVERRIDES, row, 'flex-wrap', CLASSIC_PHONE)[0])
                self.assertEqual('min-content', declared(OVERRIDES, row + NAME, 'min-width', CLASSIC_PHONE)[0])
                self.assertEqual('normal', declared(OVERRIDES, row + NAME, 'overflow-wrap', CLASSIC_PHONE)[0])

    def test_the_controls_are_at_least_32_pixels_high(self):
        for design in CLASSICS:
            for part in ('.sol-stat-edit-row > input[type="number"]', '.sol-stat-edit-row > button',
                         '.sol-stat-add-row > :is(select, input, button)'):
                with self.subTest(design=design, part=part):
                    height = declared(OVERRIDES, '%s %s' % (design, part), 'min-height', CLASSIC_PHONE)[0]
                    self.assertGreaterEqual(pixels(height), 32)

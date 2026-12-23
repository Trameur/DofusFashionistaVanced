# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The compare page's target picker lies over the spell rows in every design and at both widths, and closes when the reader leaves it."""
import io
import os
import re

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import STATIC, chain_of, contrast, rgb, stylesheet, winning

DESIGNS = {'classic light': ['fm-light'], 'classic dark': ['fm-dark'],
           'enhanced light': ['fm-enhanced', 'fm-light'], 'enhanced dark': ['fm-enhanced', 'fm-dark'],
           'atelier light': ['fm-modern', 'fm-light'], 'atelier dark': ['fm-modern', 'fm-dark']}
SHEETS = [(name, stylesheet(name)) for name in ('compare.css', 'compare_lighttheme.css')]
CELL = [('html', {}), ('table', {'class': 'compare-page'}), ('tr', {'class': 'compare-target-row'}),
        ('td', {'class': 'compare-target-cell'})]
PINNED = ('div', {'class': 'compare-pinned', 'id': 'compare-target'})
PICKER = ('div', {'class': 'compare-target-picker', 'id': 'compare-target-picker'})


def _value(design, path, element, prop, width):
    found = winning(SHEETS, chain_of(path, element[0], element[1], DESIGNS[design]), prop, width)
    return None if found is None else found[0]


class ThePickerLiesOverTheRowsTests(SimpleTestCase):

    def test_the_picker_leaves_the_flow_and_hangs_from_its_own_line(self):
        for design in DESIGNS:
            for width in (1400, 390):
                with self.subTest(design=design, width=width):
                    self.assertIn(_value(design, CELL, PINNED, 'position', width), ('relative', 'sticky'))
                    self.assertEqual('absolute', _value(design, CELL + [PINNED], PICKER, 'position', width))
                    self.assertEqual('100%', _value(design, CELL + [PINNED], PICKER, 'top', width))

    def test_the_classic_picker_has_an_opaque_ground_its_text_reads_on(self):
        for design in ('classic light', 'classic dark'):
            with self.subTest(design=design):
                ground, text = (_value(design, CELL + [PINNED], PICKER, prop, 1400) for prop in ('background', 'color'))
                self.assertGreaterEqual(contrast(rgb(text)[0], rgb(ground)[0]), 7)

    def test_the_scrolling_frame_of_a_phone_does_not_cut_an_open_picker(self):
        with io.open(os.path.join(STATIC, 'compare.css'), encoding='utf-8') as handle:
            self.assertRegex(handle.read(),
                             r'html \.compare-page \.compare-spell-preview-table:has\('
                             r'\.compare-target-picker:not\(\[hidden\]\)\) \{\s*overflow: visible;')

    def test_a_press_outside_closes_it_on_the_compare_page_too(self):
        with io.open(os.path.join(STATIC, 'compare_target.js'), encoding='utf-8') as handle:
            script = handle.read()
        listens = script.index("document.addEventListener('mousedown'")
        self.assertLess(listens, script.index("window.jQuery(field).on('change'"))
        self.assertEqual(1, len(re.findall(r"addEventListener\('mousedown'", script)))

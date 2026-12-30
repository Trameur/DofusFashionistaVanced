# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Tab key follows the classic header from left to right: the row of a computer and the stacked controls of a phone each keep the order of the page on screen."""
import io
import json
import os
import re
import shutil
import subprocess
import tempfile

from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning

HERE = os.path.dirname(os.path.abspath(__file__))
PICKER, BASKET, LANGUAGE, THEME, VERSIONS, LOGIN = 'picker', 'compare-cart', 'language', 'theme', 'versions', 'login'
STACKED = [PICKER, BASKET, LANGUAGE, THEME, VERSIONS, LOGIN]
ROW = [BASKET, LOGIN, VERSIONS, THEME, LANGUAGE, PICKER]
SHEETS = [(name, stylesheet(name)) for name in ('home.css', 'common.css', 'responsive.css', 'modern-core.css')]

PRELUDE = """
var classes = {}, held = [], listener = null, wide = {matches: %s, addEventListener: function (name, run) { listener = run; }};
var hc = {children: %s.map(function (id) { return {id: id, focus: function () { held.push(id); }}; }),
    classList: {toggle: function (name, on) { classes[name] = on; }},
    contains: function (node) { return hc.children.indexOf(node) >= 0; },
    appendChild: function (node) { hc.children = hc.children.filter(function (other) { return other !== node; }).concat([node]); }};
var window = {matchMedia: function () { return wide; }}, document = {activeElement: hc.children[hc.children.length - 1]};
var modern = false, h = {classList: {contains: function (name) { return name === 'fm-enhanced' && %s; }}};
var q = function () { return hc.children.filter(function (node) { return node.id === 'compare-cart'; })[0] || null; };
var move = function (node, to) { to.appendChild(node); };
var ids = function () { return hc.children.map(function (node) { return node.id; }); };
"""


def _block():
    with io.open(os.path.join(HERE, 'templates', 'chardata', 'base.html'), encoding='utf-8') as handle:
        found = re.search(r"if\(hc&&!modern&&.*?\n          \}\n", handle.read(), re.S)
    return found.group(0) if found else ''


class ClassicHeaderOrderTests(SimpleTestCase):

    def run_block(self, wide, after='', controls=STACKED, enhanced=False):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        program = PRELUDE % (json.dumps(wide), json.dumps(controls), json.dumps(enhanced)) + _block() + after
        program += '\nconsole.log(JSON.stringify([ids(), classes, held]));'
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
            handle.write(program)
        try:
            done = subprocess.run([node, handle.name], capture_output=True, text=True, encoding='utf-8')
        finally:
            os.unlink(handle.name)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        return json.loads(done.stdout)

    def test_the_controls_stand_in_the_page_as_the_row_shows_them(self):
        self.assertEqual([ROW, {'fm-head-row': True}], self.run_block(True)[:2])

    def test_the_stacked_controls_of_a_phone_keep_their_order(self):
        self.assertEqual([STACKED, {'fm-head-row': False}], self.run_block(False)[:2])

    def test_a_resize_reorders_them_and_the_focus_stays_on_its_control(self):
        order, classes, held = self.run_block(True, 'wide.matches = false; listener();')
        self.assertEqual((STACKED, {'fm-head-row': False}), (order, classes))
        self.assertEqual({LOGIN}, set(held))

    def test_a_header_without_a_basket_is_ordered_too(self):
        without = [name for name in STACKED if name != BASKET]
        self.assertEqual([name for name in ROW if name != BASKET], self.run_block(True, controls=without)[0])

    def test_the_enhanced_header_already_reads_in_the_order_of_the_page(self):
        self.assertEqual([STACKED, {}], self.run_block(True, enhanced=True)[:2])

    def test_the_row_runs_in_the_order_of_the_page_with_the_basket_at_the_left_end(self):
        html = (('html', {}), ('body', {}))
        head = {'class': 'space header-controls fm-head-row'}
        for theme in ('fm-light', 'fm-dark'):
            row = chain_of(html, 'div', head, (theme,))
            basket = chain_of(html + (('div', head),), 'div', {'class': 'compare-cart'}, (theme,))
            for width in (901, 1024, 1440):
                with self.subTest(theme=theme, width=width):
                    self.assertEqual('flex', winning(SHEETS, row, 'display', width)[0])
                    self.assertEqual('flex-end', winning(SHEETS, row, 'justify-content', width)[0])
                    self.assertIsNone(winning(SHEETS, row, 'flex-direction', width))
                    self.assertEqual('auto', winning(SHEETS, basket, 'margin-right', width)[0])

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import re

from django.test import SimpleTestCase, TestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, parse, stylesheet, winning

DESIGNS = {'classic': ('fm-light',), 'enhanced': ('fm-enhanced', 'fm-light'), 'atelier': ('fm-modern', 'fm-light')}


class TheDamageRangesOfAMonsterStayOnOneLineAt320Test(TestCase):

    def test_a_range_keeps_one_line_and_its_column_grows_with_it(self):
        page = self.client.get('/encyclopedia/monster/3828-protoz-orror/', follow=True).content.decode('utf-8')
        styles = re.findall(r'<style[^>]*>(.*?)</style>', page, re.S)
        own = [style for style in styles if '.monster-hits' in style]
        self.assertEqual(1, len(own))
        sheets = [('page', parse(re.sub(r'/\*.*?\*/', '', own[0], flags=re.S)))]
        ancestors = [('html', {}), ('ul', {'class': 'monster-spells-list'}), ('li', {})]
        for design, classes in DESIGNS.items():
            table = chain_of(ancestors, 'table', {'class': 'monster-hits'}, classes)
            cell = chain_of(ancestors + [('table', {'class': 'monster-hits'}), ('tr', {})], 'td', {}, classes)
            with self.subTest(design=design):
                self.assertEqual('nowrap', (winning(sheets, cell, 'white-space', 320) or [None])[0])
                self.assertEqual('auto', winning(sheets, table, 'table-layout', 320)[0])
                self.assertEqual('fixed', winning(sheets, table, 'table-layout', 1400)[0])


class ASevenDigitBuildScoreFitsItsTileAt320Test(SimpleTestCase):

    def test_the_figures_of_the_tiles_are_smaller_only_on_the_narrowest_phones(self):
        sheets = [(name, stylesheet(name)) for name in (
            'modern-core.css', 'modern-solution.css', 'modern-solution-parts.css', 'responsive.css')]
        chain = chain_of([('html', {}), ('div', {'class': 'fm-sol-nums'}),
                          ('div', {'class': 'fm-sol-num fm-sol-num-big'})],
                         'span', {'class': 'fm-sol-num-v fm-num'}, DESIGNS['atelier'])
        self.assertEqual({320: '24px', 390: '30px', 1400: '30px'},
                         {width: winning(sheets, chain, 'font-size', width)[0] for width in (320, 390, 1400)})

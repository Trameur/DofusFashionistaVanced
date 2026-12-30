# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Rune weights, build shares and weapon ratings use the page's decimal mark."""
import json
import os
import re
import shutil
import subprocess
from unittest import mock

from django.test import SimpleTestCase
from django.utils import translation

from chardata import encyclopedia_view, forgemagie_view

HERE = os.path.dirname(os.path.abspath(__file__))


def function(path, name):
    with open(os.path.join(HERE, *path), encoding='utf-8') as handle:
        return re.search(r'^( *)function %s\(.*?^\1\}' % name, handle.read(), re.S | re.M).group(0)


class ADecimalTakesTheMarkOfThePageTests(SimpleTestCase):

    def in_node(self, script, language):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        page = 'var document = {documentElement: {lang: %s}};' % json.dumps(language)
        done = subprocess.run(['node', '-e', page + script], capture_output=True, text=True,
                              encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        return json.loads(done.stdout)

    def test_the_weights_and_the_shares_the_server_writes(self):
        for language, mark in (('en', '.'), ('fr', ','), ('es', ',')):
            with self.subTest(language=language), translation.override(language),                     mock.patch('chardata.models.ItemPopularity.objects') as table:
                table.filter.return_value.first.return_value = mock.Mock(builds=3, share=12.5)
                self.assertEqual(['0%s25' % mark, '100', '7%s5' % mark],
                                 [forgemagie_view._format_weight(value) for value in (0.25, 100, 7.5)])
                self.assertEqual('12%s5 %%' % mark, encyclopedia_view._get_popularity(1, 'dofus3')['share'])

    def test_the_weights_the_smithmagic_page_writes(self):
        page = ('templates', 'chardata', 'forgemagie.html')
        script = (function(page, 'localDecimal') + function(page, 'formatWeight')
                  + 'console.log(JSON.stringify([formatWeight(0.254), formatWeight(3)]));')
        self.assertEqual(['0.25', '3'], self.in_node(script, 'en'))
        self.assertEqual(['0,25', '3'], self.in_node(script, 'fr'))

    def test_the_rating_of_a_weapon(self):
        popup = ('static', 'chardata', 'solution_popup.js')
        script = function(popup, 'popupFigure') + function(popup, 'createWeaponHitDescription') + """
            var window = {}, string, transRatingString, d;
            function gettext(text) { return text; }
            function interpolate(text) { return text; }
            function popupRowKey() { return 'x'; }
            console.log(JSON.stringify(createWeaponHitDescription(
                {x: {rating: 12.34, min_noncrit_dam: 1, max_noncrit_dam: 2, min_crit_dam: 1, max_crit_dam: 2}}, {})));"""
        self.assertIn('<b>12.3</b>', self.in_node(script, 'en'))
        self.assertIn('<b>12,3</b>', self.in_node(script, 'fr'))

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The best turn and the defensive turn of the spells page group thousands, first drawn or refreshed."""
import json
import os
import re
import shutil
import subprocess

from django.template import Context, Template
from django.template.loader import render_to_string
from django.test import SimpleTestCase
from django.utils import translation

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'spells.html')
WRITTEN = {'en': '12,354', 'fr': '12\u00a0354', 'es': '12\u00a0354', 'pt': '12.354', 'de': '12.354'}


def _page():
    with open(PAGE, encoding='utf-8') as handle:
        return handle.read()


class TheTurnsGroupTheirThousandsTests(SimpleTestCase):

    def each(self):
        for language, written in WRITTEN.items():
            with self.subTest(language=language), translation.override(language):
                yield language, written

    def test_the_best_turn_first_drawn(self):
        page = _page()
        total = re.search(r'<span class="best-combo-total">.*?</span>', page).group()
        casts = re.search(r'<ol class="best-combo-casts">.*?</ol>', page, re.S).group()
        later = re.search(r'<ul class="best-combo-later-rows">.*?</ul>', page, re.S).group()
        conditional = re.search(r'<ul class="best-combo-conditional-rows">.*?</ul>', page, re.S).group()
        template = Template('{% load i18n static_s3 %}' + total + casts + later + conditional)
        cast = {'name': 'A', 'ap': 3, 'damage': 12354, 'late': 12354, 'running': 12354}
        extra = {'name': 'B', 'damage': 12354, 'label': 'C'}
        for _language, written in self.each():
            shown = template.render(Context({'best_combo': {
                'total': 12354, 'casts': [cast], 'later': [extra], 'conditional': [extra]}}))
            self.assertEqual(6, shown.count(written))
            self.assertNotIn('12354', shown)

    def test_the_defensive_turn(self):
        extra = {'name': 'B', 'points': 12354, 'up_to': True}
        defense = {'casts': [{'name': 'A', 'ap': 3, 'points': 12354, 'running': 12354}],
                   'total': 12354, 'healed': 12354, 'shielded': 12354, 'later': [extra],
                   'lasting': [extra], 'on_ally': [extra], 'conditional': [extra]}
        for has_shields in (True, False):
            for _language, written in self.each():
                shown = render_to_string('chardata/best_defense.html', {
                    'best_defense': dict(defense, has_shields=has_shields)})
                self.assertEqual(9 if has_shields else 7, shown.count(written))
                self.assertNotIn('12354', shown)

    def test_a_refreshed_turn_writes_what_the_server_writes(self):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        source = re.search(r'^    var GROUP_MARK = .*?^    \}', _page(), re.S | re.M).group()
        for _language, written in self.each():
            script = Template(source).render(Context()) + (
                '\nconsole.log(JSON.stringify([12354, 354, 1012354, "?", 1000].map(figure)));')
            done = subprocess.run(['node', '-e', script], capture_output=True, text=True,
                                  encoding='utf-8', timeout=60)
            self.assertEqual('', done.stderr)
            mark = written[2]
            self.assertEqual([written, '354', '1%s012%s354' % (mark, mark), '?', '1%s000' % mark],
                             json.loads(done.stdout))

    def test_every_figure_of_a_refreshed_turn_is_grouped(self):
        page = _page()
        script = page[page.index('    function showCombo('):page.index('    var savedOnTheirTurn')]
        self.assertEqual([], re.findall(
            r'(?<!figure\()\b(?:combo\.(?:raw_)?total|cast\.(?:damage|running)|extra\.damage|info\.hp)\b'
            r'(?! ===| !==)(?=[,;})]| \+)', script))

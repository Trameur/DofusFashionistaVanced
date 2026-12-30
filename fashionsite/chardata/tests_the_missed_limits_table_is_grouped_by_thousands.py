# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The page of an impossible search groups the thousands of what it asked, reached and misses."""
import os
import re

from django.template import Context, Template
from django.test import SimpleTestCase
from django.utils import translation

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'infeasible.html')
MARKS = {'en': ',', 'fr': '\u00a0', 'es': '\u00a0', 'pt': '.', 'de': '.'}


class TheMissedLimitsTableIsGroupedTests(SimpleTestCase):

    def shown(self, pattern, context):
        with open(PAGE, encoding='utf-8') as handle:
            part = re.search(pattern, handle.read(), re.S).group()
        return Template('{% load i18n l10n stat_names %}' + part).render(Context(context))

    def test_each_row_in_every_language(self):
        for language, mark in MARKS.items():
            for maximum in (False, True):
                with self.subTest(language=language, maximum=maximum), translation.override(language):
                    cells = self.shown(r'\{% for row in rows %\}.*?\{% endfor %\}', {'rows': [{
                        'name': 'A', 'asked': 20000, 'reached': 8335, 'missing': 11665,
                        'percent': 41, 'maximum': maximum}]})
                    for figure in ('20%s000', '8%s335', '11%s665'):
                        self.assertIn(figure % mark, cells)

    def test_the_limits_named_in_the_tips(self):
        entry = {'name': 'Vitality', 'min': 12354, 'max': 11354}
        for language, mark in MARKS.items():
            with self.subTest(language=language), translation.override(language):
                tips = self.shown(r'\{% if max_conflicts %\}.*?\{% endif %\}\s*\{% if over_cap %\}.*?</li>\s*\{% endif %\}',
                                  {'max_conflicts': [entry], 'over_cap': [entry]})
                self.assertEqual(1, tips.count('12%s354' % mark))
                self.assertEqual(2, tips.count('11%s354' % mark))

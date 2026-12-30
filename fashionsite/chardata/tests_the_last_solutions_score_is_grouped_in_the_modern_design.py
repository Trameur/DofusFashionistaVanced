# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The score of a past solution is grouped by thousands in every design."""

import re

from django.template.loader import render_to_string
from django.test import SimpleTestCase
from django.utils import translation

from chardata.solution_view import _score_delta_text


class TheLastSolutionsScoreTests(SimpleTestCase):

    def _render(self, score, delta):
        with translation.override('fr'):
            generation = {'score': score, 'has_score': True, 'has_score_delta': True, 'score_delta': delta,
                          'score_delta_class': 'positive', 'score_delta_text': _score_delta_text(delta)}
            return render_to_string('chardata/generation_score.html', {'generation': generation})

    def test_the_score_is_grouped_once(self):
        html = self._render(225980, 12345)
        self.assertEqual(1, html.count('<strong'))
        self.assertRegex(re.search(r'<strong>(.*?)</strong>', html).group(1), r'^225\s980$')

    def test_the_difference_is_grouped_with_its_sign(self):
        self.assertRegex(self._render(1, 12345), r'>\s*\+12\s345 <span>')
        self.assertRegex(self._render(1, -4321), r'>\s*-4\s321 <span>')

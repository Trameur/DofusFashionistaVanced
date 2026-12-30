# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The count of items on offer is written as the page's language groups its thousands."""
import os
import re

from django.template import Context, Template
from django.test import SimpleTestCase
from django.utils import translation

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'solution.html')


class TheItemsOnOfferAreGroupedTests(SimpleTestCase):

    def test_in_every_language(self):
        with open(PAGE, encoding='utf-8') as handle:
            sentence = re.search(r'\{% blocktrans with items=solver_pool_total.*?endblocktrans %\}',
                                 handle.read()).group()
        page = Template('{% load i18n %}' + sentence)
        for language, written in (('en', '3,030'), ('fr', '3\u00a0030'), ('es', '3\u00a0030'),
                                  ('pt', '3.030'), ('de', '3.030')):
            with self.subTest(language=language), translation.override(language):
                shown = page.render(Context({'solver_pool_total': 3030}))
                self.assertIn(written, shown)
                self.assertIn(' 812 ', ' %s ' % page.render(Context({'solver_pool_total': 812})))

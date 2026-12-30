# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The header counters group their thousands as the language of the page does."""

from django.template.loader import render_to_string
from django.test import SimpleTestCase
from django.utils import translation

from chardata import site_stats

RAW = {'users': 12345, 'versions': {'dofus3': [23456, 34567, 45678]}}


class HeaderCountersTests(SimpleTestCase):

    def test_each_language_writes_its_own_mark(self):
        for language, mark in (('en', ','), ('fr', '\xa0'), ('de', '.')):
            with self.subTest(language=language), translation.override(language):
                page = render_to_string('chardata/sidebar-stats.html',
                                        site_stats.for_template(RAW, [('dofus3', 'Dofus 3')]))
                for figure in ('12%s345', '23%s456', '34%s567', '45%s678'):
                    self.assertIn('>%s<' % (figure % mark), page.replace('\u202f', '\xa0'))

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import io
import os
import re

from django.template import Context, Template
from django.test import SimpleTestCase

from chardata.tests_the_setup_stylesheet_support import chain_of, stylesheet, winning

PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'workshop.html')


class TheTradesOfTheWorkshopTest(SimpleTestCase):

    def test_each_trade_and_its_level_are_one_unbroken_piece(self):
        with io.open(PAGE, encoding='utf-8') as handle:
            line = re.search(r'<p class="ws-job-summary">.*?</p>', handle.read(), re.S).group(0)
        jobs = [{'job_name': 'Tailor', 'level': 200}, {'job_name': 'Jeweller', 'level': None}]
        html = Template('{% load i18n %}' + line).render(Context({'workshop_job_summary': jobs}))
        self.assertEqual(['Tailor 200', 'Jeweller'], re.findall(r'<span class="ws-job">([^<]*)</span>', html))
        self.assertIn('</span> \u00b7 <span', html)
        chain = chain_of([('html', {}), ('p', {'class': 'ws-job-summary'})], 'span', {'class': 'ws-job'}, ('fm-dark',))
        found = winning([('workshop.css', stylesheet('workshop.css'))], chain, 'white-space', 390)
        self.assertEqual('nowrap', (found or [None])[0])

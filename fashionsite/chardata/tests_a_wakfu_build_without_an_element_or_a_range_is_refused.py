# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu creation page chooses no element and no range for the player."""

import re

from django.core.cache import cache
from django.test import TestCase
from django.utils import translation

from chardata import wakfu_build_options as options
from chardata.models import Char
from chardata.wakfu_create_view import MESSAGES
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_form_for_tests import wakfu_form

CREATE = '/wakfu/createproject/'


class AWakfuBuildWithoutAnElementOrARangeIsRefusedTests(TestCase):
    def setUp(self):
        cache.clear()
        flag = wakfu_flag(True)
        flag.__enter__()
        self.addCleanup(flag.__exit__, None, None, None)

    def assert_refused(self, form, code):
        response = self.client.post(CREATE, form)
        self.assertEqual(400, response.status_code)
        self.assertEqual({code}, set(response.context['refusals']))
        self.assertIn('role="alert"', response.content.decode('utf-8'))
        self.assertEqual(0, Char.objects.count())
        return response

    def test_no_element_is_refused_for_every_role_but_the_mule(self):
        for role in ('damage', 'tank', 'support', 'placement'):
            with self.subTest(role=role):
                self.assert_refused(wakfu_form(role=role, element=None), options.ELEMENTS)

    def test_a_mule_is_created_without_an_element(self):
        response = self.client.post(CREATE, wakfu_form(role='mule', element=None, reach=None))
        self.assertEqual(302, response.status_code)
        self.assertEqual((), options.read(Char.objects.get()).elements)

    def test_an_unknown_element_counts_as_none(self):
        self.assert_refused(wakfu_form(element=['light']), options.ELEMENTS)

    def test_a_damage_role_without_a_range_is_refused(self):
        self.assert_refused(wakfu_form(reach=None), options.REACH)

    def test_no_class_no_role_and_a_level_out_of_reach_are_refused(self):
        self.assert_refused(wakfu_form(**{'class': None}), options.CLASS)
        self.assert_refused(wakfu_form(role=None), options.ROLE)
        for level in ('', '0', '-5', '246', '99999999999', 'abc'):
            with self.subTest(level=level):
                self.assert_refused(wakfu_form(level=level), options.LEVEL)

    def test_the_refused_page_keeps_what_was_typed(self):
        response = self.assert_refused(
            wakfu_form(element=None, project='Kept name', level='77'), options.ELEMENTS)
        html = response.content.decode('utf-8')
        self.assertIn('value="Kept name"', html)
        self.assertRegex(html, r'name="level"[^>]*value="77"')
        chosen = [one for one in re.findall(r'<input[^>]*name="class"[^>]*>', html)
                  if ' checked' in one]
        self.assertEqual(1, len(chosen))
        self.assertIn('value="8"', chosen[0])

    def test_the_new_page_ticks_no_element_no_range_and_no_class(self):
        html = self.client.get('/wakfu/setup/').content.decode('utf-8')
        for name in ('element', 'reach', 'class'):
            with self.subTest(name=name):
                fields = re.findall(r'<input[^>]*name="%s"[^>]*>' % name, html)
                self.assertTrue(fields)
                self.assertEqual([], [one for one in fields if 'checked' in one])

    def test_every_refusal_code_has_a_message_in_each_language(self):
        self.assertEqual(set(options.CODES), set(MESSAGES))
        with translation.override('en'):
            english = {code: str(text) for code, text in MESSAGES.items()}
        for language in ('fr', 'es', 'pt', 'de'):
            with translation.override(language):
                for code in options.CODES:
                    with self.subTest(language=language, code=code):
                        self.assertNotEqual(english[code], str(MESSAGES[code]))

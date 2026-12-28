# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A text escaped for JavaScript is never put in plain HTML, where its escapes would be read as they are."""

import os
import re

from bs4 import BeautifulSoup
from django.test import SimpleTestCase, TestCase
from django.utils.translation import gettext, override

TEMPLATES = os.path.join(os.path.dirname(__file__), 'templates')
IN_SCRIPT = re.compile(r'<script\b.*?</script>|\bon[a-z]+="(?:\{\{.*?\}\}|[^"])*"', re.S | re.I)


class NoScriptEscapeInHtmlTests(SimpleTestCase):

    def test_no_template_escapes_for_javascript_outside_a_script(self):
        found = []
        for folder, _, names in os.walk(TEMPLATES):
            for name in names:
                if name.endswith('.html'):
                    with open(os.path.join(folder, name), encoding='utf-8') as handle:
                        if 'escapejs' in IN_SCRIPT.sub('', handle.read()):
                            found.append(name)
        self.assertEqual([], found)


class TheSendEmailButtonTests(TestCase):

    def test_the_button_reads_its_translation_in_the_five_languages(self):
        for language in ('en', 'fr', 'de', 'es', 'pt'):
            with self.subTest(language=language), override(language):
                page = self.client.get('/recover_password_email/', headers={'accept-language': language})
                button = BeautifulSoup(page.content, 'html.parser').select_one('#login-register')
                self.assertEqual(gettext('Send Email'), button['value'])

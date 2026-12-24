# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Error and mail texts name a button, an item and a mail address like the pages around them."""

import re

from django.test import SimpleTestCase
from django.utils import translation
from django.utils.html import escape
from django.utils.translation import gettext

from chardata.tests_the_german_and_portuguese_catalogues_speak_to_the_player_one_way import _messages

IMPORT_TEXTS = (
    'No item in that text matched our catalogue for this version. Check the game '
    'version at the top, and that the item names are on their own lines.',
    'These rolls were left out, because the item does not carry that stat:',
    'This build comes from %(source)s and you are on %(here)s. The same name can '
    'be a different item in each game, so nothing was read.',
)


class TheErrorsUseTheWordsOfThePagesTests(SimpleTestCase):

    def test_the_forbidden_page_names_the_share_button_as_it_is_written(self):
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            with self.subTest(language=language), translation.override(language):
                button = gettext('Get link to share')
                page = self.client.get('/403/', HTTP_ACCEPT_LANGUAGE=language)
                self.assertContains(page, escape(button), status_code=403)

    def test_the_german_import_says_gegenstand(self):
        with translation.override('de'):
            for text in IMPORT_TEXTS:
                with self.subTest(text=text[:40]):
                    self.assertNotEqual(gettext(text), text)
                    self.assertIn('Gegenstand', gettext(text))
                    self.assertNotRegex(gettext(text), r'\bItem')

    def test_portuguese_writes_e_mail_one_way(self):
        for message in _messages('pt'):
            if 'Project-Id-Version' in message:
                continue
            words = re.sub(r'%\(\w+\)s|\{\w+\}', '', message)
            with self.subTest(message=message[:60]):
                self.assertNotRegex(words, r'(?i)\bemails?\b')

    def test_an_exo_is_neuter_in_german(self):
        for message in _messages('de'):
            with self.subTest(message=message[:60]):
                self.assertNotRegex(message, r'\b[Dd]iesen Exo\b|\bDer Exo\b|\bseinen AP-, BP- oder Reichweiten-Exo\b')

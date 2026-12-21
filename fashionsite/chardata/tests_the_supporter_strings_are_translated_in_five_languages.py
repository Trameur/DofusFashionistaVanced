# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase, TestCase
from django.utils import translation

STRINGS = (
    'Supporter',
    'Supported the site with a donation',
    'Supporter since %(date)s',
    'Show the Supporter badge next to my name',
    'Supporter badge',
    'Any donation, whatever the amount, puts a Supporter badge next to your name on your '
    'profile, your builds and your comments. To get it, give me your name on the site '
    'privately: in a private Ko-fi message or through the <a href="%(contact)s">contact '
    'form</a>. You can hide it in your settings.',
    '<b>Supporter badge.</b> If you donate and ask for the badge, we store that your account '
    'is a supporter and the day it started, nothing else: never the amount, your Ko-fi or '
    'payment details, or a transaction number. You can hide the badge in your settings, and '
    'it is deleted with your account.',
)


class TheSupporterStringsAreTranslatedInFiveLanguagesTests(SimpleTestCase):

    def test_every_string_has_its_own_words_in_each_language(self):
        for language in ('fr', 'es', 'pt', 'de'):
            for text in STRINGS:
                with self.subTest(language=language, text=text[:40]):
                    with translation.override(language):
                        self.assertNotEqual(text, translation.gettext(text))

    def test_the_placeholders_survive_translation(self):
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            with self.subTest(language=language), translation.override(language):
                self.assertIn('%(date)s', translation.gettext('Supporter since %(date)s'))
                self.assertIn('href="%(contact)s"', translation.gettext(STRINGS[5]))


class TheSupportPageAsksForTheNameInPrivateTests(TestCase):

    def test_the_how_to_names_a_private_channel_and_links_the_contact_form(self):
        html = self.client.get('/fr/support/').content.decode('utf-8')
        self.assertIn('message Ko-fi privé', html)
        self.assertIn('href="/fr/contact/"', html)

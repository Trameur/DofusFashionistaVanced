# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase, TestCase
from django.utils import translation

SUPPORT_HOW_TO = (
    'Any donation, whatever the amount, puts a Supporter badge next to your name on your '
    'profile, your builds and your comments. To get it, give me your name on the site '
    'privately: in a private Ko-fi message or through the <a href="%(contact)s">contact '
    'form</a>. Every coffee also counts on the <a href="%(list)s">supporters list</a>, where '
    'you stay Anonymous unless you choose to show your name. You can hide the badge or show '
    'your name in your settings. To stay fully anonymous on the site, hide the badge too.')
NAMES_HIDDEN = (
    'Names stay hidden unless their owner chooses to show them in their settings. Want to '
    'join them? Everything is on the <a href="%(support)s">support page</a>.')
STRINGS = (
    'Supporter',
    'Supported the site with a donation',
    'Supporter since %(date)s',
    'Show the Supporter badge next to my name',
    'Show my name on the supporters list, next to my number of coffees',
    'Supporters',
    'A big thank you to everyone who offered a coffee: they pay for the server and keep the '
    'site free for everyone.',
    'Nobody on the list yet.',
    NAMES_HIDDEN,
    SUPPORT_HOW_TO,
    '<b>Supporters.</b> If you donate, we note by hand the number of coffees offered, as Ko-fi '
    'shows it, and the day the support started, nothing else: never your Ko-fi or payment '
    'details, nor a transaction number. If you ask for the badge, this note is tied to your '
    'account; otherwise it carries no name. The supporters list shows you as Anonymous unless '
    'you choose to show your name. You can hide the badge or your name in your settings, and '
    'the note is deleted with your account.',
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
                how_to = translation.gettext(SUPPORT_HOW_TO)
                self.assertIn('href="%(contact)s"', how_to)
                self.assertIn('href="%(list)s"', how_to)
                self.assertIn('href="%(support)s"', translation.gettext(NAMES_HIDDEN))

    def test_the_coffee_count_takes_the_plural_form_of_each_language(self):
        expected = {'en': ('1 coffee', '2 coffees'), 'fr': ('1 café', '2 cafés'),
                    'es': ('1 café', '2 cafés'), 'pt': ('1 café', '2 cafés'),
                    'de': ('1 Kaffee', '2 Kaffees')}
        for language, (one, two) in expected.items():
            with self.subTest(language=language), translation.override(language):
                for count, words in ((1, one), (2, two)):
                    text = translation.ngettext('%(counter)s coffee', '%(counter)s coffees', count)
                    self.assertEqual(words, text % {'counter': count})


class TheSupportPageAsksForTheNameInPrivateTests(TestCase):

    def test_the_how_to_names_a_private_channel_and_links_the_contact_form(self):
        html = self.client.get('/fr/support/').content.decode('utf-8')
        self.assertIn('message Ko-fi privé', html)
        self.assertIn('href="/fr/contact/"', html)

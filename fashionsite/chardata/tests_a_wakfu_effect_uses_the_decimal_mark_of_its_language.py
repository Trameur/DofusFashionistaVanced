# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Decimals of the Wakfu effect texts follow the language of the text, and thousands stay whole."""
from django.test import SimpleTestCase
from django.utils import translation

from chardata import wakfu_game_text, wakfu_spells_view


class AWakfuEffectUsesItsDecimalMarkTests(SimpleTestCase):

    def test_a_computed_or_written_decimal_takes_the_comma_in_french_spanish_and_portuguese(self):
        for text, shown in (('+0.35 a', '+0,35 a'), ('+0.035 a', '+0,035 a'), ('12.5% a', '12,5% a'),
                            ('6.25 % a', '6,25 % a')):
            for language in ('fr', 'es', 'pt'):
                with self.subTest(text=text, language=language):
                    once = wakfu_game_text.localized(text, language)
                    self.assertEqual(shown, once)
                    self.assertEqual(shown, wakfu_game_text.localized(once, language))
            for language in ('en', 'de'):
                with self.subTest(text=text, language=language):
                    self.assertEqual(text, wakfu_game_text.localized(text, language))

    def test_thousands_keep_their_mark(self):
        for language, shown in (('fr', '1\u202f234,5'), ('es', '1\xa0234,5'), ('pt', '1.234,5'),
                                ('en', '1,234.5'), ('de', '1,234.5')):
            with self.subTest(language=language):
                once = wakfu_game_text.localized(wakfu_game_text._plain(1234.5), language)
                self.assertEqual(shown, once)
        for text in ('1.000', '1.000.000', '[1.93] a', 'a 3. b'):
            with self.subTest(text=text):
                self.assertEqual(text, wakfu_game_text.localized(text, 'pt'))

    def test_a_stat_a_passive_adds_takes_the_mark_of_the_page(self):
        for language, shown in (('en', '+0.5'), ('fr', '+0,5'), ('es', '+0,5'), ('pt', '+0,5'),
                                ('de', '+0,5')):
            with self.subTest(language=language), translation.override(language):
                key = next(iter(wakfu_spells_view.STAT_NAMES))
                self.assertTrue(wakfu_spells_view._stat_text(key, 0.5, None).startswith(shown))

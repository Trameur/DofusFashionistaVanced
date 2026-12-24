# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Every fan constant of the Wakfu modules has a credit line, and every credit line a constant."""
import html
import re

from django.test import SimpleTestCase, TestCase
from django.utils import translation

from chardata import wakfu_credits
from chardata.wakfu_flag_for_tests import wakfu_flag
from fashionistapulp import wakfu_presets, wakfu_stats
from fashionistapulp.wakfu_value_rules import FAN, RULES

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
NOTICE = 'WAKFU MMORPG: (c) 2012-2026 Ankama Studio. All rights reserved.'


class EveryFanConstantHasACreditLineAndBackTests(SimpleTestCase):
    def setUp(self):
        self.credited = {(line.constant, source.name)
                         for source in wakfu_credits.SOURCES for line in source.lines}
        self.fan = {name for name, rule in RULES.items() if rule.status == FAN}

    def test_every_fan_rule_has_a_line_and_every_line_a_fan_constant(self):
        self.assertEqual(self.fan | set(wakfu_credits.OTHER_CONSTANTS),
                         {constant for constant, _source in self.credited})

    def test_a_rule_is_credited_to_every_source_its_module_names_and_to_no_other(self):
        for name in sorted(self.fan):
            with self.subTest(rule=name):
                named = {source.name for source in wakfu_credits.SOURCES
                         if source.name in RULES[name].source}
                self.assertTrue(named, RULES[name].source)
                self.assertEqual(named, {source for constant, source in self.credited
                                         if constant == name})

    def test_a_source_address_is_one_the_rules_cite(self):
        cited = ' '.join(rule.source for rule in RULES.values())
        for source in wakfu_credits.SOURCES:
            self.assertIn(source.url, cited)

    def test_a_player_named_by_a_rule_is_named_on_the_page(self):
        text = ' '.join(line for source in wakfu_credits.sources('en') for line in source['lines'])
        self.assertIn('Ectawem', RULES['resistance_base'].source)
        self.assertIn('Ectawem', text)

    def test_the_level_brackets_are_credited_to_the_source_their_module_names(self):
        self.assertIn('MethodWakfu', wakfu_presets.BRACKET_CREDIT)
        self.assertIn(('LEVEL_BRACKETS', 'MethodWakfu'), self.credited)

    def test_a_line_shows_the_value_the_modules_use(self):
        lines = {line.constant: line.text.format(**line.values('en'))
                 for source in wakfu_credits.SOURCES for line in source.lines}
        caps = wakfu_stats.OUT_OF_COMBAT_CAPS
        self.assertEqual('out of combat, AP stop at %d, MP at %d and WP at %d'
                         % (caps['AP'], caps['MP'], caps['WP']), lines['OUT_OF_COMBAT_CAPS'])
        self.assertIn(str(RULES['base_life'].value), lines['base_life'])
        self.assertIn('80%', lines['block_multiplier'])
        self.assertIn('0.8', lines['resistance_base'])
        self.assertIn('10%', lines['side_hit_multiplier'])
        self.assertIn('25%', lines['rear_hit_multiplier'])
        self.assertIn('50%', lines['removal_share_at_equal_willpower'])
        self.assertIn('5%', lines['removal_share_at_equal_willpower'])

    def test_every_line_is_translated(self):
        english = [source['lines'] for source in wakfu_credits.sources('en')]
        for language in LANGUAGES[1:]:
            with translation.override(language):
                for source, texts in zip(wakfu_credits.sources(language), english):
                    for line, text in zip(source['lines'], texts):
                        self.assertNotEqual(text, line, language)
                        self.assertNotIn('{', line)


class TheCreditsPageShowsThemTests(TestCase):
    def test_the_page_shows_every_line_every_address_and_the_ankama_notice(self):
        with wakfu_flag(True):
            for language in LANGUAGES:
                prefix = '' if language == 'en' else '/' + language
                with self.subTest(language=language):
                    response = self.client.get(prefix + '/wakfu/credits/')
                    self.assertEqual(200, response.status_code)
                    page = html.unescape(response.content.decode('utf-8'))
                    self.assertIn(NOTICE, re.sub(r'\s+', ' ', page))
                    with translation.override(language):
                        for source in wakfu_credits.sources(language):
                            self.assertIn('href="%s"' % source['url'], page)
                            for line in source['lines']:
                                self.assertIn(line, page)

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The picker's Custom tab: it exists on the versions with targets only, lists the five elements in the order of the token, reads its player cap from the version and reaches every language."""
import re
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import translation

from chardata import targets
from chardata.targets import ELEMENTS, TARGET_VERSIONS
from chardata.tests_the_character_tab_of_the_target_picker import _make_build, _prefix
from fashionistapulp.dofus_constants import percent_resist_cap

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
HIDDEN = r'(?<![\w-])hidden(?![\w-])'
NEW_STRINGS = ('Custom', 'Percent', 'Fixed', 'HP (optional)', 'Use this target',
               'Use whole numbers within the limits.')


class TheCustomTabTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('customtab', 'ct@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)

    def _page(self, version, language='en'):
        build = _make_build(self.owner, version, 'Tab-%s' % version)
        lang = '' if language == 'en' else '/' + language
        page = self.client.get('%s%s/spells/%d/' % (lang, _prefix(version), build.pk))
        self.assertEqual(200, page.status_code)
        return page.content.decode('utf-8')

    def _tag(self, body, marker):
        return re.search(r'<[a-z]+[^>]*%s[^>]*>' % re.escape(marker), body).group(0)

    def test_every_version_with_targets_offers_the_tab_and_a_hidden_panel(self):
        for version in TARGET_VERSIONS:
            body = self._page(version)
            with self.subTest(version=version):
                self.assertIn('id="best-combo-tab-custom"', body)
                self.assertIn('aria-controls="best-combo-tabpanel-custom"', body)
                self.assertRegex(self._tag(body, 'id="best-combo-tabpanel-custom"'), HIDDEN)
                tabs = re.findall(r'id="best-combo-tab-(\w+)"', body)
                self.assertEqual(['monster', 'character', 'custom'], tabs)

    def test_a_version_without_targets_has_no_custom_tab(self):
        kept = tuple(key for key in TARGET_VERSIONS if key != 'retro')
        with mock.patch.object(targets, 'TARGET_VERSIONS', kept):
            body = self._page('retro')
        for part in ('id="best-combo-tab-custom"', 'id="best-combo-tabpanel-custom"',
                     'id="best-combo-custom-player"'):
            self.assertNotIn(part, body)
        self.assertNotRegex(body, r'<input[^>]*data-custom=')

    def test_the_rows_are_the_elements_in_the_order_the_token_reads_them(self):
        for version in TARGET_VERSIONS:
            body = self._page(version)
            with self.subTest(version=version):
                self.assertEqual(['percent-%s' % element for element in ELEMENTS],
                                 re.findall(r'data-custom="(percent-\w+)"', body))
                self.assertEqual(['fixed-%s' % element for element in ELEMENTS],
                                 re.findall(r'data-custom="(fixed-\w+)"', body))
                for name in ('critical', 'pushback', 'hp'):
                    self.assertEqual(1, body.count('data-custom="%s"' % name))
                for field in re.findall(r'<input type="number"[^>]*data-custom=[^>]*>', body):
                    self.assertIn('step="1"', field)
                    self.assertRegex(field, r'min="-?\d+"')
                    self.assertRegex(field, r'max="\d+"')

    def test_the_bounds_of_the_fields_are_the_bounds_of_the_token(self):
        body = self._page('dofus3')
        percent = re.search(r'<input[^>]*data-custom="percent-fire"[^>]*>', body).group(0)
        fixed = re.search(r'<input[^>]*data-custom="fixed-fire"[^>]*>', body).group(0)
        hp = re.search(r'<input[^>]*data-custom="hp"[^>]*>', body).group(0)
        for field, low, high in ((percent, -999, 999), (fixed, -9999, 9999), (hp, 0, 99999999)):
            self.assertIn(' min="%d"' % low, field)
            self.assertIn(' max="%d"' % high, field)
        for value in ('c999.0.0.0.0_0.0.0.0.0_0_0_0_m', 'c-999.0.0.0.0_-9999.0.0.0.0_0_0_99999999_p'):
            self.assertEqual('', targets.read_target('dofus3', value)[1])
        for value in ('c1000.0.0.0.0_0.0.0.0.0_0_0_0_m', 'c0.0.0.0.0_0.0.0.0.0_0_0_100000000_m'):
            self.assertNotEqual('', targets.read_target('dofus3', value)[1])

    def test_the_player_cap_is_the_one_of_the_version(self):
        seen = {}
        for version in TARGET_VERSIONS:
            body = self._page(version)
            cap = percent_resist_cap(version)
            seen[version] = cap
            with self.subTest(version=version):
                self.assertRegex(body, r'id="best-combo-custom-player"[^>]*><span>Player: percent stops at %d%%</span>' % cap)
        self.assertEqual(35, seen['touch'])
        self.assertEqual(50, seen['dofus3'])

    def test_the_player_box_starts_unchecked(self):
        body = self._page('dofus3')
        self.assertNotRegex(self._tag(body, 'id="best-combo-custom-player"'), r'\bchecked\b')

    def test_the_new_strings_reach_the_page_in_every_language(self):
        seen = {}
        for language in LANGUAGES:
            body = self._page('dofus3', language)
            with translation.override(language):
                expected = {text: translation.gettext(text) for text in NEW_STRINGS}
                cap = translation.gettext('Player: percent stops at %(cap)s%%') % {'cap': 50}
            seen[language] = dict(expected, cap=cap)
            with self.subTest(language=language):
                for text in ('Custom', 'Percent', 'Fixed', 'HP (optional)', 'Use this target'):
                    self.assertIn('>%s<' % expected[text], body)
                self.assertIn('data-custom-error="%s"' % expected['Use whole numbers within the limits.'], body)
                self.assertIn('<span>%s</span>' % cap, body)
        for language in LANGUAGES[1:]:
            for key in seen['en']:
                with self.subTest(language=language, text=key):
                    self.assertNotEqual(seen['en'][key], seen[language][key])

    def test_the_headline_sentences_of_a_typed_target_are_translated_with_their_placeholders(self):
        for language in LANGUAGES:
            body = self._page('dofus3', language)
            with translation.override(language):
                plain = translation.gettext('%(damage)s damage on %(name)s') % {
                    'damage': '__damage__', 'name': '__name__'}
                with_hp = translation.gettext('%(damage)s damage on %(name)s (%(hp)s HP)') % {
                    'damage': '__damage__', 'name': '__name__', 'hp': '__hp__'}
            with self.subTest(language=language):
                self.assertIn('data-headline-custom="%s"' % plain, body)
                self.assertIn('data-headline-custom-hp="%s"' % with_hp, body)

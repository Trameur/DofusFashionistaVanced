# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The ally boosts box: one field per stat the version's buffs raise, none hardcoded, bounded like the server, closed by default and translated; its values travel with the best-turn request."""
import json
import re
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.utils import translation

from chardata import targets
from chardata.spell_combo import BOOST_FLOOR, BOOST_LIMIT, boostable_stats
from chardata.targets import TARGET_VERSIONS
from chardata.tests_the_character_tab_of_the_target_picker import _make_build, _prefix
from chardata.translation_util import localized_stat_name

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
HIDDEN = r'(?<![\w-])hidden(?![\w-])'
TEMPLATE = Path(__file__).parent / 'templates' / 'chardata' / 'spells.html'
TOKEN = 'c15.-20.35.60.0_0.0.0.0.0_0_0_6000_m'


class TheBoostsBoxTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('boostbox', 'bb@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)

    def _page(self, version, language='en'):
        build = _make_build(self.owner, version, 'Boost-%s' % version)
        lang = '' if language == 'en' else '/' + language
        page = self.client.get('%s%s/spells/%d/' % (lang, _prefix(version), build.pk))
        self.assertEqual(200, page.status_code)
        return page.content.decode('utf-8'), build

    def test_each_version_lists_exactly_the_stats_its_buffs_raise(self):
        listed = {}
        for version in TARGET_VERSIONS:
            body, _build = self._page(version)
            keys = re.findall(r'data-boost="(\w+)"', body)
            listed[version] = keys
            with self.subTest(version=version):
                self.assertEqual(sorted(boostable_stats(version)), sorted(keys))
                self.assertEqual(len(keys), len(set(keys)))
        self.assertNotEqual(listed['dofus3'], listed['touch'])
        self.assertNotEqual(listed['dofus3'], listed['retro'])

    def test_a_field_stops_where_the_server_stops(self):
        for version in TARGET_VERSIONS:
            body, _build = self._page(version)
            for field in re.findall(r'<input[^>]*data-boost="\w+"[^>]*>', body):
                stat = re.search(r'data-boost="(\w+)"', field).group(1)
                with self.subTest(version=version, stat=stat):
                    self.assertIn('type="number"', field)
                    self.assertIn('min="%d"' % BOOST_FLOOR.get(stat, -BOOST_LIMIT), field)
                    self.assertIn('max="%d"' % BOOST_LIMIT, field)

    def test_the_box_and_its_button_start_closed_on_none(self):
        body, _build = self._page('dofus3')
        box = re.search(r'<div[^>]*id="best-combo-boosts"[^>]*>', body).group(0)
        self.assertRegex(box, HIDDEN)
        button = re.search(r'<button[^>]*class="best-combo-boosts-button"[^>]*>([^<]*)</button>', body)
        self.assertEqual('Ally boosts: none', button.group(1))
        self.assertIn('aria-expanded="false"', button.group(0))
        self.assertIn('aria-controls="best-combo-boosts"', button.group(0))
        self.assertIn('data-label="Power"', body)

    def test_a_version_without_targets_has_no_boosts_box(self):
        kept = tuple(key for key in TARGET_VERSIONS if key != 'retro')
        with mock.patch.object(targets, 'TARGET_VERSIONS', kept):
            body, _build = self._page('retro')
        for part in ('id="best-combo-boosts"', 'class="best-combo-boosts-button"',
                     'data-boosts-label'):
            self.assertNotIn(part, body)
        self.assertNotRegex(body, r'<input[^>]*data-boost=')

    def test_the_labels_and_sentences_reach_the_page_in_every_language(self):
        seen = {}
        for language in LANGUAGES:
            body, _build = self._page('dofus3', language)
            with translation.override(language):
                none = translation.gettext('Ally boosts: none')
                listed = translation.gettext('Ally boosts: %(count)s') % {'count': '__count__'}
                intro = translation.gettext(
                    'Stat points an ally adds to your turn, counted like a ticked buff.')
                strength = translation.gettext('Strength')
                weapons = '%s %s' % (localized_stat_name('Power', 'dofus3'),
                                     translation.gettext('(weapons)'))
            seen[language] = (none, listed, intro)
            with self.subTest(language=language):
                self.assertIn('data-boosts-none="%s"' % none, body)
                self.assertIn('data-boosts-label="%s"' % listed, body)
                self.assertIn(intro, body)
                self.assertIn('data-label="%s"' % strength, body)
                self.assertIn('data-label="%s"' % weapons, body)
        for language in LANGUAGES[1:]:
            for index in range(3):
                self.assertNotEqual(seen['en'][index], seen[language][index])

    def test_the_boosts_posted_with_a_typed_target_move_the_turn_and_name_its_spells(self):
        build = _make_build(self.owner, 'dofus3', 'Posted')
        url = '/best_combo/%d/' % build.pk
        plain = json.loads(self.client.post(url, {'target': TOKEN, 'per_spell': '1',
                                                  'pushback': 'false'}).content)
        boosted = json.loads(self.client.post(url, {
            'target': TOKEN, 'per_spell': '1', 'pushback': 'false',
            'boosts': json.dumps({'pow': 300, 'dam': 40})}).content)
        empty = json.loads(self.client.post(url, {'target': TOKEN, 'per_spell': '1',
                                                  'pushback': 'false', 'boosts': '{}'}).content)
        self.assertEqual(plain, empty)
        info = boosted['best_combo']['target']
        self.assertEqual('custom', info['kind'])
        self.assertIsNone(info['level'])
        self.assertNotIn('grade', info)
        self.assertIs(False, info['player'])
        self.assertTrue(plain['best_combo']['casts'])
        self.assertGreater(boosted['best_combo']['total'], plain['best_combo']['total'])
        page, _unused = self._page('dofus3')
        canonical = {spell.get('canonical') for spell in json.loads(
            re.search(r'var spellDigests = (\[.*?\]);\s*\n', page, re.S).group(1))}
        self.assertTrue(plain['best_combo']['per_spell'])
        self.assertTrue(set(plain['best_combo']['per_spell']) <= canonical)


class TheScriptSendsWhatTheServerReadsTests(SimpleTestCase):

    def setUp(self):
        self.source = TEMPLATE.read_text(encoding='utf-8')

    def test_the_boosts_are_posted_only_when_set_and_the_choice_is_remembered_per_version(self):
        self.assertRegex(self.source, r"if \(!\$\.isEmptyObject\(comboBoosts\)\) \{\s*"
                                      r"payload\.boosts = JSON\.stringify\(comboBoosts\);\s*\}")
        self.assertEqual(1, self.source.count('payload.boosts = '))
        self.assertIn("(payload.boosts || '')", self.source)
        self.assertIn("'fm_combo_boosts_' + panel.data('target-version')", self.source)

    def test_a_target_asks_for_its_per_spell_values_and_nothing_else_does(self):
        self.assertEqual(1, self.source.count("payload.per_spell = '1'"))
        block = re.search(r"if \(comboTarget\) \{\s*payload.target = comboTarget;\s*"
                          r"payload.per_spell = '1';\s*\}", self.source)
        self.assertIsNotNone(block)

    def test_opening_one_box_closes_the_other_so_the_picker_is_found_by_its_id(self):
        self.assertIn("var picker = panel.find('#best-combo-picker');", self.source)
        self.assertNotIn("panel.find('.best-combo-picker')", self.source)
        self.assertRegex(self.source, r'function openPicker\(\) \{\s*closeBoosts\(false\);')
        self.assertRegex(self.source, r'function openBoosts\(\) \{\s*closePicker\(false\);')

    def test_the_boosts_join_the_stats_of_every_card(self):
        body = re.search(r'function getTotalStats\(spell\) \{.*?\n    \}\n', self.source, re.S).group(0)
        self.assertIn('$.each(comboBoosts', body)

    def test_the_boosts_button_shows_a_count_and_the_arrows_walk_both_ways(self):
        self.assertNotIn('__list__', self.source)
        self.assertIn("fillText(panel.data('boosts-label'), {count: count})", self.source)
        self.assertIn("event.key === 'ArrowLeft' ? tabs.length - 1 : 1", self.source)

    def test_the_cards_follow_each_keystroke_and_the_turn_is_asked_on_change(self):
        self.assertIn('applyBoosts(false, false)', self.source)
        self.assertIn('applyBoosts(true, true)', self.source)
        body = re.search(r'function applyBoosts\(tidy, ask\) \{.*?\n        \}\n', self.source, re.S).group(0)
        self.assertEqual(1, body.count('refreshBestCombo()'))
        self.assertNotIn('recalculateDamages()', body)

    def test_the_on_target_lines_hide_while_a_turn_is_asked(self):
        busy = re.search(r'function setComboBusy\(busy\) \{.*?\n    \}\n', self.source, re.S).group(0)
        self.assertIn('onTargetStale = !!busy;', busy)
        self.assertIn('showOnTargetLines();', busy)

    def test_opening_the_picker_focuses_the_first_field_of_the_visible_tab(self):
        self.assertIn("picker.find('[role=\"tabpanel\"]:not([hidden])').find('input, button')", self.source)

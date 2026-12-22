# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Rekop hits with the cards in hand, which are random: the best turn leaves it out and says so in one line."""
import json
import re

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils.html import escape
from django.utils.translation import gettext, override

from chardata.models import Char
from fashionistapulp.game_versions import version_keys
from fashionistapulp.structure import get_structure, set_current_game_version

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
PHRASE = 'Not counted, the cards in hand are random: %(spells)s.'
WITH_HANDS = ('dofus3', 'beta', 'dofus2')
REKOP_LEVEL = 200

NOTE = re.compile(r'<span class="?best-combo-hand-note"?>(.*?)</span>', re.S)
BUILD_LINE = re.compile(r'<tr[^>]*solution-best-turn-row[^>]*>(.*?)</tr>', re.S)
COMPARED = re.compile(r'<td[^>]*compare-best-turn-note[^>]*>(.*?)</td>', re.S)


class TheBestTurnSaysARandomHandIsLeftOutTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.client.force_login(User.objects.create_user('player', 'a@x.test', 'pw'))

    def _build(self, version, char_class='Ecaflip', level=REKOP_LEVEL):
        set_current_game_version(version)
        structure = get_structure(version)
        names = [next(structure.get_item_name_in_language(item, 'en') for item in structure.types[200][slot]
                      if not item.removed and item.ankama_id and (item.level or 0) <= level)
                 for slot in ('Hat', 'Amulet')]
        prefix = '' if version == 'dofus3' else version + '/'
        self.client.post('/%simport/text/' % prefix, {
            'text': '\n'.join(names), 'confirm': '1', 'char_class': char_class, 'level': str(level)})
        char = Char.objects.order_by('-id').first()
        self.assertEqual((char_class, level), (char.char_class, char.level))
        return char, prefix

    def _get(self, path, language='en'):
        return self.client.get(path, HTTP_ACCEPT_LANGUAGE=language, follow=True).content.decode('utf-8')

    def _note(self, char, prefix, language='en'):
        found = NOTE.search(self._get('/%sspells/%d/' % (prefix, char.id), language))
        self.assertIsNotNone(found)
        return found.group(1).strip()

    def _said(self, language='en', name='Rekop'):
        with override(language):
            return gettext(PHRASE) % {'spells': name}

    def test_an_ecaflip_is_told_where_the_hand_is_random_and_nowhere_else(self):
        for version in version_keys():
            with self.subTest(version=version):
                expected = self._said() if version in WITH_HANDS else ''
                self.assertEqual(expected, self._note(*self._build(version)))

    def test_no_other_class_and_no_level_below_the_spell_is_told(self):
        for version in WITH_HANDS:
            with self.subTest(version=version):
                self.assertEqual('', self._note(*self._build(version, 'Cra')))
                self.assertEqual('', self._note(*self._build(version, level=REKOP_LEVEL - 1)))

    def test_the_five_languages_say_it_with_the_name_of_the_spell(self):
        from chardata.spells_view import _localized_spell_name
        char, prefix = self._build('dofus3')
        said = set()
        for language in LANGUAGES:
            with self.subTest(language=language):
                line = self._said(language, _localized_spell_name('Rekop', language, 'dofus3', 12853))
                self.assertIn(self._note(char, prefix, language), (line, escape(line)))
                said.add(line)
        self.assertEqual(len(LANGUAGES), len(said))

    def test_the_page_redraws_it_from_the_answer(self):
        char, prefix = self._build('dofus3')
        answer = self.client.post('/%sbest_combo/%d/' % (prefix, char.id), {
            'buff_state': json.dumps({}), 'spell_levels': json.dumps({}), 'pushback': 'false'})
        self.assertEqual(self._said(), json.loads(answer.content)['best_combo']['hand_note'])
        page = self._get('/%sspells/%d/' % (prefix, char.id))
        self.assertRegex(page, r"\.best-combo-hand-note'\)\.text\(combo\.hand_note")

    def test_the_build_page_and_the_comparison_say_it_once(self):
        char, prefix = self._build('dofus3')
        other, _prefix = self._build('dofus3')
        cra, _prefix = self._build('dofus3', 'Cra')
        row = BUILD_LINE.search(self._get('/%ssolution/%d/' % (prefix, char.id)))
        self.assertIn(self._said(), row.group(1))
        for left, right in ((char, other), (cra, char)):
            compared = COMPARED.search(self._get('/%scompare_sets/%d/%d/' % (prefix, left.id, right.id)))
            with self.subTest(left=left.char_class):
                self.assertEqual(1, compared.group(1).count(self._said()))

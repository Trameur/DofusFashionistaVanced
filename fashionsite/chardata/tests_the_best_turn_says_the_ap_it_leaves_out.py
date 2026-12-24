# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The AP an Eniripsa gets from its summons and a Xelor from a Telefrag stay out of the best turn, and the page says so in one line."""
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
SAID = {'Eniripsa': 'Not counted, the AP a spell gives back when it also hits the Coney or the Alchemical Vial.',
        'Xelor': 'Not counted, the AP a spell gives when it makes a Telefrag.'}
READ = ('dofus3', 'beta', 'dofus2')
TOUCH = ('touch', 'touchbeta')
SAID_ON_TOUCH = dict(SAID, Eniripsa='Not counted, the AP a spell gives back when it also hits the Coney.')

NOTE = re.compile(r'<span class="?best-combo-hand-note"?>(.*?)</span>', re.S)
BUILD_LINE = re.compile(r'<tr[^>]*solution-best-turn-row[^>]*>(.*?)</tr>', re.S)
COMPARED = re.compile(r'<td[^>]*compare-best-turn-note[^>]*>(.*?)</td>', re.S)


class TheBestTurnSaysTheApItLeavesOutTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.client.force_login(User.objects.create_user('player', 'a@x.test', 'pw'))

    def _build(self, version, char_class):
        set_current_game_version(version)
        structure = get_structure(version)
        names = [next(structure.get_item_name_in_language(item, 'en') for item in structure.types[200][slot]
                      if not item.removed and item.ankama_id)
                 for slot in ('Hat', 'Amulet')]
        prefix = '' if version == 'dofus3' else version + '/'
        self.client.post('/%simport/text/' % prefix, {
            'text': '\n'.join(names), 'confirm': '1', 'char_class': char_class, 'level': '200'})
        char = Char.objects.order_by('-id').first()
        self.assertEqual(char_class, char.char_class)
        return char, prefix

    def _get(self, path, language='en'):
        return self.client.get(path, HTTP_ACCEPT_LANGUAGE=language, follow=True).content.decode('utf-8')

    def _note(self, char, prefix, language='en'):
        found = NOTE.search(self._get('/%sspells/%d/' % (prefix, char.id), language))
        self.assertIsNotNone(found)
        return found.group(1).strip()

    def test_both_classes_are_told_where_the_rows_were_read_and_nowhere_else(self):
        for version in version_keys():
            for char_class, said in SAID.items():
                with self.subTest(version=version, char_class=char_class):
                    if version in TOUCH:
                        said = SAID_ON_TOUCH[char_class]
                    self.assertEqual(said if version in READ + TOUCH else '',
                                     self._note(*self._build(version, char_class)))

    def test_a_class_without_such_a_spell_is_not_told(self):
        for version in READ + TOUCH:
            with self.subTest(version=version):
                self.assertEqual('', self._note(*self._build(version, 'Cra')))

    def test_the_five_languages_say_it(self):
        for version, char_class, phrase in (*(('dofus3', *pair) for pair in SAID.items()),
                                            ('touch', 'Eniripsa', SAID_ON_TOUCH['Eniripsa'])):
            char, prefix = self._build(version, char_class)
            said = set()
            for language in LANGUAGES:
                with self.subTest(char_class=char_class, language=language):
                    with override(language):
                        line = gettext(phrase)
                    self.assertIn(self._note(char, prefix, language), (line, escape(line)))
                    said.add(line)
            self.assertEqual(len(LANGUAGES), len(said))

    def test_the_answer_the_build_page_and_the_comparison_say_it_once(self):
        xelor, prefix = self._build('dofus3', 'Xelor')
        eniripsa, _prefix = self._build('dofus3', 'Eniripsa')
        answer = self.client.post('/%sbest_combo/%d/' % (prefix, xelor.id), {
            'buff_state': json.dumps({}), 'spell_levels': json.dumps({}), 'pushback': 'false'})
        self.assertEqual(SAID['Xelor'], json.loads(answer.content)['best_combo']['hand_note'])
        row = BUILD_LINE.search(self._get('/%ssolution/%d/' % (prefix, eniripsa.id)))
        self.assertEqual(1, row.group(1).count(SAID['Eniripsa']))
        compared = COMPARED.search(self._get('/%scompare_sets/%d/%d/' % (prefix, xelor.id, eniripsa.id)))
        for said in SAID.values():
            self.assertEqual(1, compared.group(1).count(said))

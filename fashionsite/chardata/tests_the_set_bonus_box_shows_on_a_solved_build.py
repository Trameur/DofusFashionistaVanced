# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The swap popup draws "Take set bonuses into account" on a solved build only, hides it for the hits order, and remembers it on the device."""

import json
import os
import pickle
import re

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata.dracorune_fixtures import OPTIONS
from chardata.models import Char
from fashionistapulp.dofus_constants import STATS_NAMES, slots_for
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import set_current_game_version

HERE = os.path.dirname(__file__)
POPUP = os.path.join(HERE, 'static', 'chardata', 'solution_popup.js')
LOCALE = os.path.join(os.path.dirname(HERE), 'locale')
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
STRINGS = ('Take set bonuses into account',
           'Counts the set bonuses the swap gains or loses, before stat caps')


def popup():
    with open(POPUP, encoding='utf-8') as handle:
        return handle.read()


class ThePopupScriptTests(SimpleTestCase):

    def test_the_box_is_drawn_in_the_swap_popup_only(self):
        script = popup()
        self.assertIn('if (itemNames && popupSetBonusBoxShown(key.toString(), orderByStat))', script)
        self.assertIn('gettext("Take set bonuses into account")', script)

    def test_the_hits_order_and_a_build_without_solution_hide_it(self):
        script = popup().replace('\r\n', '\n')
        self.assertIn("typeof popupSetBonusBox !== 'undefined' && popupSetBonusBox === true\n"
                      "        && !(slot == 'weapon' && orderByStat === false)", script)

    def test_the_choice_is_kept_on_the_device_and_off_by_default(self):
        script = popup()
        self.assertIn("'fm_swap_set_bonuses'", script)
        self.assertIn('localStorage.getItem(POPUP_SET_BONUSES_KEY) === \'1\'', script)
        self.assertIn('localStorage.setItem(POPUP_SET_BONUSES_KEY', script)

    def test_the_list_asks_for_it_beside_the_dracorune_copies(self):
        script = popup()
        self.assertIn('dracorune_variants: popupDracoruneVariantsOn(key.toString(), orderByStat), '
                      'set_bonuses: popupSetBonusesOn(key.toString(), orderByStat)', script)

    def test_every_language_has_the_strings(self):
        for language in LANGUAGES:
            with open(os.path.join(LOCALE, language, 'LC_MESSAGES', 'djangojs.po'),
                      encoding='utf-8') as handle:
                catalogue = handle.read()
            for text in STRINGS:
                with self.subTest(language=language, text=text):
                    found = re.search(r'msgid "%s"\r?\nmsgstr "(.*)"' % re.escape(text), catalogue)
                    self.assertIsNotNone(found)
                    self.assertEqual(language == 'en', found.group(1) == '')
                    self.assertNotIn('\u2014', found.group(1))
                    self.assertNotIn('\u2013', found.group(1))


def a_char(owner, solved, version='dofus3'):
    minimal = ModelResultMinimal(
        {slot: None for slot in slots_for(version)},
        {'options': dict(OPTIONS), 'char_level': 200,
         'base_stats_by_attr': {name: 0 for name, _key in STATS_NAMES}}, None)
    return Char.objects.create(
        name='Sets', char_name='sets', char_class='Iop', char_build='build', level=200,
        minimum_stats=pickle.dumps({}), minimum_crits=b'',
        stats_weight=pickle.dumps({'str': 1, 'vit': 1}), options=pickle.dumps({}),
        inclusions=pickle.dumps({}), exclusions=pickle.dumps([]),
        minimal_solution=pickle.dumps(minimal) if solved else b'',
        owner=owner, link_shared=False, game_version=version)


class TheSolutionPageTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('set-box', 'sb@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)

    def test_a_solved_build_shows_the_box(self):
        char = a_char(self.owner, True)
        response = self.client.get('/solution/%d/' % char.id, follow=True)
        self.assertEqual(200, response.status_code)
        found = re.search(r'var popupSetBonusBox = (.*);', response.content.decode('utf-8'))
        self.assertIsNotNone(found)
        self.assertIs(True, json.loads(found.group(1)))

    def test_a_page_that_does_not_set_it_hides_the_box(self):
        self.assertIn("typeof popupSetBonusBox !== 'undefined'", popup())


class TheSwapListAnswerTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.addCleanup(cache.clear)
        cache.clear()
        owner = User.objects.create_user('swap-sets', 'ss@x.test', 'pw-42-solid')
        self.client.force_login(owner)
        self.char = a_char(owner, True)

    def answer(self, **posted):
        data = {'slot': 'hat', 'page': '1', 'stat_filters_json': '[]', 'order_by_stat': 'true'}
        data.update(posted)
        response = self.client.post('/itemexchange/%d/' % self.char.id, data)
        self.assertEqual(200, response.status_code)
        return json.loads(response.content.decode('utf-8'))

    def test_unchecked_is_the_answer_without_the_box(self):
        without = self.answer()
        cache.clear()
        self.assertEqual(without, self.answer(set_bonuses='false'))

    def test_checked_answers_with_both_boxes(self):
        self.assertTrue(self.answer(set_bonuses='true', dracorune_variants='true')['items'])

    def test_a_build_without_solution_ignores_the_box(self):
        self.char.minimal_solution = b''
        self.char.save()
        without = self.answer()
        cache.clear()
        self.assertEqual(without, self.answer(set_bonuses='true'))

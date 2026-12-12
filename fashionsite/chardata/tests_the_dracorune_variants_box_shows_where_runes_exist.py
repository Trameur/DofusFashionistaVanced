# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The swap popup draws "Show Dracorune variants" for the slots a rune goes on, on versions with a runes file, and remembers it on the device."""

import json
import os
import pickle
import re

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from chardata.dracorune_fixtures import OPTIONS
from chardata.models import Char
from chardata.dracorune_locks import rune_slots
from fashionistapulp import dracorunes
from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE, STATS_NAMES, slots_for
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import set_current_game_version

HERE = os.path.dirname(__file__)
POPUP = os.path.join(HERE, 'static', 'chardata', 'solution_popup.js')
LOCALE = os.path.join(os.path.dirname(HERE), 'locale')
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
STRINGS = ('Show Dracorune variants', 'Only when ordered by stats')


def popup():
    with open(POPUP, encoding='utf-8') as handle:
        return handle.read()


class TheSlotsTheBoxShowsForTests(SimpleTestCase):

    def test_a_version_with_a_runes_file_lists_the_slots_of_its_rune_types(self):
        for version in ('beta', 'dofus3'):
            runes = dracorunes.load_runes(version)
            with self.subTest(version=version):
                found = rune_slots(version)
                self.assertEqual([slot for slot in slots_for(version)
                                  if SLOT_NAME_TO_TYPE[slot] in runes['item_types']], found)
                self.assertIn('hat', found)
                self.assertNotIn('dofus1', found)

    def test_a_version_without_one_lists_none(self):
        for version in ('dofus2', 'touch', 'retro'):
            with self.subTest(version=version):
                self.assertEqual([], rune_slots(version))


class ThePopupScriptTests(SimpleTestCase):

    def test_the_box_is_drawn_in_the_swap_popup_and_the_lock_picker_for_a_listed_slot(self):
        script = popup()
        self.assertIn("if ((itemNames || popupDracoruneLockPicker()) && popupDracoruneSlot(key.toString()))", script)
        self.assertIn('gettext("Show Dracorune variants")', script)

    def test_the_choice_is_kept_on_the_device(self):
        script = popup()
        self.assertIn("'fm_swap_dracorunes'", script)
        self.assertIn('localStorage.setItem(POPUP_DRACORUNES_KEY', script)

    def test_the_list_asks_for_the_copies_and_the_rows_are_read_by_their_key(self):
        script = popup()
        self.assertIn('dracorune_variants: popupDracoruneVariantsOn(', script)
        self.assertNotIn('[item.id]', script)
        self.assertIn('item.dracorune ? item.dracorune.key : null', script)

    def test_the_hits_order_disables_the_box(self):
        self.assertIn('gettext("Only when ordered by stats")', popup())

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


class TheSolutionPageTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('rune-box', 'rb@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)

    def page(self, version):
        minimal = ModelResultMinimal(
            {slot: None for slot in slots_for(version)},
            {'options': dict(OPTIONS), 'char_level': 200,
             'base_stats_by_attr': {name: 0 for name, _key in STATS_NAMES}}, None)
        char = Char.objects.create(
            name='Box', char_name='box', char_class='Iop', char_build='build', level=200,
            minimum_stats=pickle.dumps({}), minimum_crits=b'',
            stats_weight=pickle.dumps({}), options=pickle.dumps({}),
            inclusions=pickle.dumps({}), exclusions=pickle.dumps([]),
            minimal_solution=pickle.dumps(minimal),
            owner=self.owner, link_shared=False, game_version=version)
        prefix = '' if version == 'dofus3' else '/' + version
        response = self.client.get('%s/solution/%d/' % (prefix, char.id), follow=True)
        self.assertEqual(200, response.status_code)
        found = re.search(r'var popupDracoruneSlots = (.*);', response.content.decode('utf-8'))
        self.assertIsNotNone(found)
        return json.loads(found.group(1))

    def test_the_beta_page_lists_its_rune_slots(self):
        self.assertEqual(rune_slots('beta'), self.page('beta'))

    def test_a_page_without_a_runes_file_lists_none(self):
        self.assertEqual([], self.page('dofus2'))

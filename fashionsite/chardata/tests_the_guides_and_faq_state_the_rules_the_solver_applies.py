# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Caps, weapon hits and owned rolls: the text says what the solver does."""
import json
import re

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.utils import translation

from chardata.guides_content import get_guide
from chardata.inventory_solver import get_inventory_stat_overrides
from chardata.models import InventoryFolder, InventoryItem
from chardata.weapon_terms import VERSIONS as WEAPON_HIT_VERSIONS
from fashionistapulp.dofus_constants import get_stat_maximum
from fashionistapulp.structure import get_structure

LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
MODERN = ('dofus3', 'beta', 'dofus2', 'touch')
NO_IMPORT = {'en': 'no import', 'fr': 'aucun import', 'es': 'ni importación',
             'pt': 'nem importação', 'de': 'keinen Import'}
SCREENSHOT = {'en': 'screenshot', 'fr': "capture d'écran", 'es': 'captura de pantalla',
              'pt': 'captura de tela', 'de': 'Screenshot'}
ENCYCLOPEDIA = {'en': 'encyclopedia values', 'fr': "valeurs de l'encyclopédie",
                'es': 'valores de la enciclopedia', 'pt': 'valores da enciclopédia',
                'de': 'Werte der Enzyklopädie'}
WEAPON_QUESTION = 'How does the site choose a weapon?'


def _paragraphs(key, language, version):
    return re.findall(r'<p>.*?</p>', get_guide(key, language, version)['body'], re.S)


class CapsTests(SimpleTestCase):

    def test_the_caps_named_are_those_of_the_solver(self):
        for version in MODERN:
            caps = get_stat_maximum(version)
            for language in LANGUAGES:
                with self.subTest(version=version, language=language):
                    numbers = [re.findall(r'\d+', strong) for strong in re.findall(
                        r'<strong>(.*?)</strong>', get_guide(
                            'ap-mp-range-caps', language, version)['body'])]
                    self.assertIn([str(caps[key]) for key in ('AP', 'MP', 'Range')], numbers)

    def test_the_texts_except_the_servers_without_caps(self):
        lifted = get_stat_maximum('touch', temporix=True)
        for key in ('AP', 'MP', 'Range'):
            self.assertIsNone(lifted.get(key))
        for language in LANGUAGES:
            guide = get_guide('ap-mp-range-caps', language, 'touch')
            with self.subTest(language=language):
                self.assertIn('TemporiX', guide['desc'])
                self.assertIn('TemporiX', guide['lead'])
                self.assertIn('TemporiX', guide['body'])
                capped = [text for text in _paragraphs('best-turn-damage', language, 'touch')
                          if '<strong>%d</strong>' % get_stat_maximum('touch')['AP'] in text]
                self.assertEqual(1, len(capped))
                self.assertIn('TemporiX', capped[0])


class WeaponAnswerTests(TestCase):

    def test_the_answer_names_the_versions_that_price_weapon_hits(self):
        self.assertEqual(('dofus3',), tuple(WEAPON_HIT_VERSIONS))
        for language in LANGUAGES:
            prefix = '' if language == 'en' else '/' + language
            page = self.client.get(prefix + '/faq/').content.decode('utf-8')
            with translation.override(language):
                question = translation.gettext(WEAPON_QUESTION)
            answer = page[page.index(question) + len(question):]
            answer = answer[:answer.index('</p>')]
            with self.subTest(language=language):
                self.assertIn('Dofus 3', answer)


class OwnedRollsTests(TestCase):

    def test_the_newest_copy_counts_even_without_rolls(self):
        structure = get_structure()
        item = next(item for item in structure.get_items_list() if item.stats)
        stat = structure.get_stat_by_id(item.stats[0][0])
        owner = User.objects.create_user('owner')
        folder = InventoryFolder.objects.create(user=owner, name='f', game_version='dofus3')
        InventoryItem.objects.create(folder=folder, item_id=item.id,
                                     custom_stats=json.dumps({stat.key: 1}))
        self.assertEqual({item.id: {stat.id: 1}}, get_inventory_stat_overrides(folder))
        InventoryItem.objects.create(folder=folder, item_id=item.id)
        self.assertEqual({}, get_inventory_stat_overrides(folder))
        for language in LANGUAGES:
            with self.subTest(language=language):
                self.assertIn(ENCYCLOPEDIA[language],
                              get_guide('inventory-and-your-own-rolls', language)['body'])

    def test_the_guide_names_the_ways_the_inventory_page_offers(self):
        reader = User.objects.create_user('reader')
        InventoryFolder.objects.create(user=reader, name='f', game_version='dofus3')
        self.client.force_login(reader)
        page = self.client.get('/inventory/').content.decode('utf-8')
        self.assertIn('Add from a screenshot', page)
        self.assertIn('Add from text', page)
        for language in LANGUAGES:
            body = get_guide('inventory-and-your-own-rolls', language)['body']
            with self.subTest(language=language):
                self.assertNotIn(NO_IMPORT[language], body)
                self.assertIn(SCREENSHOT[language], body)

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A roll above what smithmagic reaches on any piece of the game, pasted, linked or sent as JSON, is listed with the limit and the piece comes in with its own roll."""
import json

from django.test import TestCase
from django.utils import translation

from chardata import fashionista_build, inventory_view, text_build_view
from chardata.lock_forbid import get_stat_overrides
from chardata.models import Char
from chardata.roll_limits import rolls_no_piece_reaches
from chardata.solution import get_solution
from fashionistapulp.structure import get_structure, set_current_game_version

LINK = 'https://www.dofusbook.net/fr/stuff/123-a'


class AnImportedRollAboveTheLimitLeavesThePieceItsOwnTests(TestCase):
    version = 'dofus3'
    prefix = ''

    def setUp(self):
        self.addCleanup(setattr, text_build_view, 'read_build', text_build_view.read_build)
        self.addCleanup(set_current_game_version, 'dofus3')
        self.structure = get_structure(self.version)
        self.stat = self.structure.get_stat_by_key('vit')
        self.item = next(item for item in self.structure.get_items_list()
                         if self.structure.get_type_name_by_id(item.type) == 'Hat'
                         and not item.removed and item.ankama_id and item.level <= 200
                         and self.structure.get_item_by_ankama_id(item.ankama_id) is item
                         and dict(item.stats).get(self.stat.id, 0) > 0)
        self.most = rolls_no_piece_reaches(self.structure, self.item, {'vit': 99999})['vit']

    def doors(self, value):
        """{door: (address, form)} bringing the piece in with this roll."""
        name = self.structure.get_item_name_in_language(self.item, 'en')
        text_build_view.read_build = lambda url, opener=None: {
            'game_version': self.version, 'source_host': 'www.dofusbook.net', 'build_id': '1',
            'name': 'Linked', 'level': 200, 'item_ids': [self.item.id], 'missing': [],
            'class_is_unknown': True, 'rolls': {self.item.id: [{'key': 'vit', 'value': value}]}}
        sent = {'format': 'fashionista-build', 'version': 1, 'game': self.version, 'class': 'Iop',
                'level': 200, 'items': [{'id': self.item.ankama_id, 'stats': [{'key': 'vit', 'value': value}]}]}
        return {'text': (self.prefix + '/import/text/', {'text': '%s\n%d Vitality' % (name, value)}),
                'link': (self.prefix + '/import/text/', {'text': LINK}),
                'json': (self.prefix + '/import/text/', {'text': json.dumps(sent)})}

    def brought_in(self, address, form):
        self.client.cookies.clear()
        answer = self.client.post(address, dict(form, confirm='1', char_class='Iop', level='200'))
        self.assertEqual(302, answer.status_code)
        char = Char.objects.order_by('-id').first()
        set_current_game_version(self.version)
        worn = next(piece for piece in get_solution(char).item_list if piece.item_added)
        self.assertEqual(self.item.id, worn.id)
        return get_stat_overrides(char).get(self.item.id, {}), worn.stats['vit']

    def test_the_piece_comes_in_with_its_own_roll(self):
        for value in (self.most + 1, 99999):
            for door, asked in self.doors(value).items():
                with self.subTest(door=door, value=value):
                    self.assertEqual(({}, dict(self.item.stats)[self.stat.id]), self.brought_in(*asked))

    def test_the_highest_roll_is_brought_in(self):
        for door, asked in self.doors(self.most).items():
            with self.subTest(door=door):
                self.assertEqual(({self.stat.id: self.most}, self.most), self.brought_in(*asked))

    def test_the_preview_names_the_roll_and_the_limit(self):
        for door, (address, form) in self.doors(self.most + 1).items():
            with self.subTest(door=door):
                page = self.client.post(address, form, follow=True)
                self.assertEqual(200, page.status_code)
                self.assertContains(page, 'id="import-oversized-rolls"')
                self.assertContains(page, inventory_view.refused_rolls_text(self.structure, {'vit': self.most}))

    def test_the_validator_warns_with_the_limit(self):
        payload = self.doors(self.most + 1)['json'][1]['text']
        answer = self.client.post('/api/v1/import/validate/', payload, content_type='application/json').json()
        self.assertEqual([('stat_out_of_reach', 'items[0].stats[0]', self.most)],
                         [(one['code'], one['path'], one.get('limit')) for one in answer['warnings']])


class RetroImportedRollAboveTheLimitLeavesThePieceItsOwnTests(
        AnImportedRollAboveTheLimitLeavesThePieceItsOwnTests):
    version = 'retro'
    prefix = '/retro'


class TouchImportedRollAboveTheLimitLeavesThePieceItsOwnTests(
        AnImportedRollAboveTheLimitLeavesThePieceItsOwnTests):
    version = 'touch'
    prefix = '/touch'


class TheReachMessageIsTranslatedTests(TestCase):

    def test_every_language_but_english_translates_the_warning(self):
        english = str(dict(fashionista_build.WARNINGS)['stat_out_of_reach'])
        for language in ('de', 'es', 'fr', 'pt'):
            with self.subTest(language=language), translation.override(language):
                self.assertNotEqual(english, translation.gettext(english))

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Two translated names can be the same even when the pieces are different."""
from unittest import mock

from django.core.cache import cache
from django.test import RequestFactory
from django.utils.translation import gettext, override

from chardata import text_build_extras, text_build_loose_names
from chardata.models import Char
from chardata.solution import get_solution, set_minimal_solution
from chardata.solution_view import _build_share_text
from chardata.tests_a_version_copy_keeps_everything_the_build_holds import _Copies
from chardata.text_build_import import LANGUES, read_items
from chardata.wear_conditions import reasons_not_worn
from fashionistapulp.structure import get_structure, set_current_game_version

NAME = 'Lunaria'


class ASharedNameTests(_Copies):

    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        self.change(mock.patch.object(text_build_extras, '_SHARED_NAMES', {}, create=True))
        self.change(mock.patch.object(text_build_loose_names, '_CACHE', {}))
        set_current_game_version('dofus3')
        self.structure = get_structure('dofus3')
        self.first, self.second = self.pieces('Dofus')[:2]
        self.shield = self.pieces('Shield')[0]
        self.vit = self.structure.get_stat_by_key('vit').id
        for item, level, high in ((self.first, 150, 30), (self.second, 80, 60), (self.shield, 40, 90)):
            self.change(mock.patch.dict(item.localized_names, dict.fromkeys(LANGUES, NAME)))
            self.change(mock.patch.object(item, 'level', level))
            self.change(mock.patch.object(item, 'stats', [(self.vit, high)]))
            self.change(mock.patch.object(item, 'stat_ranges', {self.vit: (high - 10, high)}))

    def change(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def pieces(self, kind):
        return [item for item in self.structure.get_unique_items_by_type_and_level(kind, 200)
                if not item.removed and self.structure.get_item_by_id(item.id) is item
                and not reasons_not_worn('dofus3', item, 'Cra', 200, 0, '')]

    def check_piece(self, text, wanted, language='en'):
        read = read_items(text, 'dofus3', language)
        self.assertEqual([wanted.id], read['item_ids'], text)
        self.assertFalse(read['matched'][0].get('ambiguous'), text)
        return read

    def test_the_slot_or_its_heading_comes_before_the_level(self):
        for text in ('Shield: Lunaria (lvl 150)', 'Escudo :\nLunaria',
                     'Schild: Lunaria', 'Lunaria (Bouclier)'):
            with self.subTest(text=text):
                self.check_piece(text, self.shield)

    def test_the_written_level_comes_before_a_roll_or_the_build_level(self):
        for text in ('Lunaria (80)', '[80] Lunaria', 'Lunaria - nivel 80', 'Lunaria\nLevel 80',
                     'Lunaria (Stufe 80)\n+25 Vitality'):
            with self.subTest(text=text):
                self.check_piece(text, self.second)

    def test_the_natural_range_comes_before_the_level_of_the_build(self):
        read = self.check_piece('Luna - Cra lvl 50 - Dofus 3\nLunaria\n+53 Vitality',
                                self.second)
        self.assertEqual({self.second.id: {self.vit: 53}}, read['overrides'])

    def test_the_build_level_can_leave_just_one_possible_dofus(self):
        self.check_piece('Luna - Cra lvl 100 - Dofus 3\nDofus: Lunaria', self.second)

    def test_a_tie_shows_the_first_match_and_wears_that_piece_on_confirmation(self):
        self.client.force_login(self.owner)
        fields = {'text': 'Luna - Cra lvl 200 - Dofus 3\nDofus: Lunaria'}
        preview = self.client.post('/import/text/', fields, HTTP_ACCEPT_LANGUAGE='en')
        self.assertContains(preview, 'closest match')
        self.assertContains(preview, '#%d' % self.first.id)
        self.assertFalse(Char.objects.exists())
        done = self.client.post('/import/text/', dict(fields, confirm='1', char_class='Cra', level=200))
        self.assertEqual(302, done.status_code)
        self.assertEqual([self.first.id], [piece.id for piece in get_solution(Char.objects.get()).item_list
                                          if piece.item_added])

    def test_a_copy_in_each_language_keeps_even_two_pieces_of_the_same_level(self):
        with mock.patch.object(self.second, 'level', self.first.level):
            char, minimal = self.build('dofus3', {'dofus1': self.first, 'dofus2': self.second},
                                       inclusions={}, exclusions=[])
            set_minimal_solution(char, minimal)
            for language in LANGUES:
                with self.subTest(language=language), override(language):
                    text = _build_share_text(RequestFactory().get('/'), char, get_solution(char),
                                             include_link=False)
                    read = read_items(text, 'dofus3', language)
                    self.assertEqual([self.first.id, self.second.id], read['item_ids'], text)
                    self.assertEqual([], read['ignored'])
                    self.assertFalse(any(piece['ambiguous'] for piece in read['matched']))

    def test_a_level_suffices_and_the_slot_alone_identifies_the_shield(self):
        char, minimal = self.build('dofus3', {'dofus1': self.second, 'shield': self.shield},
                                   inclusions={}, exclusions=[])
        set_minimal_solution(char, minimal)
        with override('es'):
            text = _build_share_text(RequestFactory().get('/'), char, get_solution(char),
                                     include_link=False)
            self.assertIn('Lunaria (%s 80)' % gettext('lvl'), text)
            self.assertIn('%s: Lunaria' % gettext('Shield'), text.splitlines())
            self.assertCountEqual([self.shield.id, self.second.id],
                                  read_items(text, 'dofus3', 'es')['item_ids'])

import json
from unittest import mock

from django.test import override_settings

from chardata import fashionista_build
from chardata.char_blobs import read_char_blob
from chardata.models import Char
from chardata.tests_a_classic_touch_build_refuses_new_temporix_pieces_but_keeps_saved_ones import invented_piece
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import ALL_SITES, LINK, _ImportPage
from chardata.text_build_import import _jets_de_la_piece, read_items
from fashionistapulp.structure import get_structure, set_current_game_version


class ImportedExosTests(_ImportPage):

    def setUp(self):
        super().setUp()
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('retro')
        self.structure = get_structure('retro')
        self.ring = invented_piece(self, self.structure, 810011, 'Moon Loop', 'Ring')
        self.hat = invented_piece(self, self.structure, 810012, 'Cloud Hood', 'Hat')
        self.mp = self.structure.get_stat_by_key('mp').id
        self.reach = self.structure.get_stat_by_key('range').id

    def read(self, text):
        pieces = {'Ring': [self.ring], 'Hat': [self.hat]}
        with mock.patch.object(self.structure, 'get_unique_items_by_type_and_level',
                               side_effect=lambda kind, level: pieces.get(kind, [])):
            return read_items(text, 'retro', 'fr')

    def test_the_second_line_is_refused_but_the_next_piece_can_take_it(self):
        read = self.read('Moon Loop\n+1 PM\n+1 PO\nCloud Hood\n+1 PO')
        self.assertEqual({self.ring.id: {self.mp: 1}, self.hat.id: {self.reach: 1}}, read['overrides'])
        self.assertEqual([('Moon Loop', 'range')], [(r['name'], r['key']) for r in read['refused_rolls']])

    def test_an_inline_exo_precedes_a_separate_line(self):
        read = self.read('Moon Loop exo PO\n+1 PM')
        self.assertEqual({self.ring.id: {self.reach: 1}}, read['overrides'])
        self.assertEqual(['mp'], [r['key'] for r in read['refused_rolls']])

    def test_reducing_a_malus_by_one_fills_the_piece_even_when_the_result_is_negative(self):
        self.ring.stats = [(self.mp, -2)]
        rolls = [{'key': 'mp', 'value': 1}, {'key': 'range', 'value': 1}]
        applied, detail = _jets_de_la_piece(self.structure, self.ring, rolls, 'retro')
        self.assertEqual({self.mp: -1}, applied)
        self.assertEqual([True, False], [line['applied'] for line in detail])

    def test_json_warns_about_the_extra_stat_and_saves_only_the_first(self):
        payload = {'format': 'fashionista-build', 'version': 1, 'game': 'retro', 'class': 'Iop',
                   'level': 60, 'items': [{'id': self.ring.ankama_id, 'stats': [
                       {'key': 'mp', 'value': 1}, {'key': 'range', 'value': 1}]}]}
        reading = fashionista_build.check(payload)
        self.assertIn(('exo_not_on_piece', 'items[0].stats[1]'),
                      [(w['code'], w['path']) for w in reading.warnings])
        preview, _token = self._preview_then_confirm(json.dumps(payload), level='60')
        self.assertEqual(['range'], [r['key'] for r in preview.context['refused_rolls']])
        self.assertContains(preview, fashionista_build.message('exo_not_on_piece'), count=1)
        char = Char.objects.get()
        self.assertEqual({self.ring.id: {self.mp: 1}},
                         read_char_blob(char.stat_overrides, {}, 'stat_overrides', char))

    @override_settings(BUILD_SITES_ENABLED=ALL_SITES)
    def test_the_link_and_the_text_share_one_place_for_an_exo(self):
        self._read_build_returns({
            'game_version': 'retro', 'source_host': 'www.dofusbook.net', 'build_id': '810011',
            'name': 'Moon Suit', 'level': 60, 'item_ids': [self.ring.id], 'missing': [],
            'base_points': {}, 'base_scrolled': {}, 'class_is_unknown': True,
            'rolls': {self.ring.id: [{'key': 'range', 'value': 1}]}})
        with mock.patch.object(self.structure, 'get_unique_items_by_type_and_level',
                               side_effect=lambda kind, level: [self.ring] if kind == 'Ring' else []):
            preview, _token = self._preview_then_confirm(LINK + '\nMoon Loop\n+1 MP', level='60')
        self.assertEqual(['mp'], [r['key'] for r in preview.context['refused_rolls']])
        char = Char.objects.get()
        self.assertEqual({self.ring.id: {self.reach: 1}},
                         read_char_blob(char.stat_overrides, {}, 'stat_overrides', char))

    def test_touch_keeps_its_own_rule(self):
        structure = get_structure('touch')
        ring = invented_piece(self, structure, 810013, 'Mist Loop', 'Ring')
        rolls = [{'key': 'mp', 'value': 1}, {'key': 'range', 'value': 1}]
        applied, _detail = _jets_de_la_piece(structure, ring, rolls, 'touch')
        self.assertEqual({structure.get_stat_by_key(key).id: 1 for key in ('mp', 'range')}, applied)

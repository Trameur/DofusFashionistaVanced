import json
from unittest import mock

from django.contrib.auth.models import User

from chardata import text_build_loose_names
from chardata.char_blobs import read_char_blob
from chardata.dofusbook_view import items_that_fit
from chardata.models import Char
from chardata.shared_builds_view import _open_build
from chardata.solution import get_solution
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import _ImportPage
from fashionistapulp import temporix
from fashionistapulp.item import Item
from fashionistapulp.structure import get_structure, set_current_game_version


def invented_piece(test, structure, number, name, kind):
    indexes = mock.patch.dict(text_build_loose_names._CACHE, clear=True)
    indexes.start()
    test.addCleanup(indexes.stop)
    item = Item()
    item.id = number
    item.ankama_id = number + 100
    item.type = structure.get_type_id_by_name(kind)
    item.level = 10
    item.name = name
    item.localized_names = dict.fromkeys(('en', 'fr', 'es', 'pt', 'de'), name)
    item.forgeable = kind in ('Hat', 'Cloak', 'Ring')
    for table, key in ((structure.items_dict, item.id), (structure.items_dict_ankama, item.ankama_id)):
        patcher = mock.patch.dict(table, {key: item})
        patcher.start()
        test.addCleanup(patcher.stop)
    return item


class ClassicTouchTests(_ImportPage):

    def setUp(self):
        super().setUp()
        self.client.force_login(User.objects.create_user('moon-guard'))
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('touch')
        self.structure = get_structure('touch')
        self.rare = invented_piece(self, self.structure, 810001, 'Cloud Buckler', 'Shield')
        self.plain = invented_piece(self, self.structure, 810002, 'Moss Buckler', 'Shield')
        self.payload = {'format': 'fashionista-build', 'version': 1, 'game': 'touch',
                        'class': 'Iop', 'level': 120, 'temporix': False,
                        'items': [self.rare.ankama_id, self.plain.ankama_id]}
        patcher = mock.patch.dict(temporix.TEMPORIX_ONLY_ANKAMA_IDS, {self.rare.ankama_id: self.rare.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_preview_explains_the_refusal_and_saves_the_next_shield(self):
        preview, _token = self._preview_then_confirm(json.dumps(self.payload), level='120')
        self.assertContains(preview, 'Cloud Buckler. Left out, this build cannot wear it: Unequippable item')
        char = Char.objects.get()
        saved = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        self.assertEqual(self.plain.id, saved.item_per_slot['shield'])

    def test_pasted_names_leave_the_exclusive_piece_out_of_the_preview(self):
        with mock.patch.object(self.structure, 'get_unique_items_by_type_and_level',
                               side_effect=lambda kind, level: [self.rare, self.plain] if kind == 'Shield' else []):
            page = self.client.post('/touch/import/text/', {'text': 'Cloud Buckler\nMoss Buckler'})
        self.assertContains(page, 'Cloud Buckler. Left out, this build cannot wear it: Unequippable item')
        self.assertEqual([self.plain.id], [piece['id'] for piece in page.context['matched']])

    def test_a_manual_replacement_cannot_add_the_exclusive_shield(self):
        self._preview_then_confirm(json.dumps(dict(self.payload, items=[self.plain.ankama_id])))
        char = Char.objects.get()
        before = bytes(char.minimal_solution)
        answer = self.client.post('/touch/exchange/%d/' % char.pk, {'slot': 'shield', 'itemName': self.rare.id})
        self.assertEqual(400, answer.status_code)
        char.refresh_from_db()
        self.assertEqual(before, bytes(char.minimal_solution))

    def test_the_only_piece_is_reported_as_unequippable(self):
        text = json.dumps(dict(self.payload, items=[self.rare.ankama_id]))
        preview = self._post({'text': text})
        self.assertContains(preview, 'Cloud Buckler')
        self.assertContains(preview, 'Left out, this build cannot wear it: Unequippable item')
        self.assertFalse(Char.objects.exists())

    def test_placement_checks_the_mode_before_taking_the_slot(self):
        ids = [self.rare.id, self.plain.id]
        self.assertEqual(([self.plain.id], []), items_that_fit(self.structure, ids, 'Iop', 0))
        self.assertEqual(([self.rare.id], [self.plain.id]),
                         items_that_fit(self.structure, ids, 'Iop', 0, temporix=True))

    def test_the_gallery_flags_a_saved_classic_piece_without_an_extra_query(self):
        self._preview_then_confirm(json.dumps(dict(self.payload, temporix=True)), level='120')
        char = Char.objects.get()
        saved = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        self.assertEqual(self.rare.id, saved.item_per_slot['shield'])
        set_current_game_version('touch')
        for mode in (True, False):
            saved.input['options']['temporix'] = mode
            solution = get_solution(char, saved)
            with self.assertNumQueries(0):
                meta = _open_build(char, card=False, page=(saved, solution))
            self.assertEqual(not mode, meta['has_condition_issues'])
            self.assertEqual(not mode, meta['is_invalid'])
            self.assertFalse(meta['cannot_render'])
            self.assertEqual(self.rare.id, saved.item_per_slot['shield'])

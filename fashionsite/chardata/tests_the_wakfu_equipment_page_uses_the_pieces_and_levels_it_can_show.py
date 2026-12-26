from unittest import mock

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase

from chardata import wakfu_build_options as options
from chardata import wakfu_solution_page as page
from chardata import wakfu_solution_view as view
from chardata.solution import set_minimal_solution
from chardata.tests_wakfu_pet_and_mount_levels_enter_every_total import (
    ACompanionCase, MOUNT_A, PET_A, PET_FEROX, PET_SMALL)
from chardata.tests_wakfu_solve_obeys_every_rule_on_invented_items import (
    ALPHA, AMULET_A, HELM_REMOVED, LEVEL)
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_invented_sublimations import block, use_block
from chardata.wakfu_solution import WakfuSolution
from chardata.wakfu_solution_for_tests import make_char


class EquipmentPageTests(ACompanionCase, TestCase):
    def setUp(self):
        use_block(self, block())
        owner = get_user_model().objects.create_user('picker')
        self.char = make_char(owner, level=LEVEL, class_id=ALPHA, preset='mule', elements=())
        for patch in (
                mock.patch.object(view, 'get_char_or_raise', return_value=self.char),
                mock.patch.object(view, 'get_structure', return_value=self.structure),
                mock.patch.object(view.wakfu_enchant, 'get_structure', return_value=self.structure),
                mock.patch.object(view.data, 'database_path', return_value=str(self.db)),
                mock.patch.object(view, '_context', side_effect=lambda *args: {'name': 'Build'}),
                mock.patch.object(view, 'set_response', side_effect=lambda *args: args[2])):
            patch.start()
            self.addCleanup(patch.stop)

    def test_only_the_lock_without_a_visible_piece_needs_a_separate_button(self):
        worn = {'HEAD': HELM_REMOVED, 'NECK': AMULET_A}
        options.change(self.char, locked=tuple((item, slot) for slot, item in worn.items()))
        set_minimal_solution(self.char, WakfuSolution(
            level=LEVEL, class_id=ALPHA, preset='mule', item_per_slot=worn))
        with wakfu_flag(True), mock.patch.object(page, '_labels', return_value={}), \
                mock.patch.object(page.wakfu_presets, 'summons', return_value=((), ())), \
                mock.patch.object(page, 'current_data_version', return_value='1.0'), \
                mock.patch.object(view.wakfu_search, 'key_now', return_value=None), \
                mock.patch.object(view.wakfu_build_tools, 'facts', return_value={}), \
                mock.patch.object(view, '_card', return_value={}):
            context = view.solution(RequestFactory().get('/'), self.char.pk)
            self.assertEqual([HELM_REMOVED], [one['id'] for one in context['locked_elsewhere']])
            request = RequestFactory().post('/', {'item_id': HELM_REMOVED})
            view.set_item_locked(request, self.char.pk)
            self.assertEqual(((AMULET_A, 'NECK'),), options.read(self.char).locked)

    def test_the_picker_labels_and_reads_each_companion_at_its_equipped_level(self):
        options.change(self.char, pet_level=0, mount_level=12, item_levels={PET_FEROX: 7})
        set_minimal_solution(self.char, WakfuSolution(
            level=LEVEL, class_id=ALPHA, item_per_slot={'PET': PET_SMALL}, levels={PET_SMALL: 5}))
        with wakfu_flag(True), mock.patch.object(
                page.Lines, 'of', side_effect=lambda kind, ident, level: [str(level)]):
            for slot, ident, level in (('PET', PET_A, 0), ('PET', PET_FEROX, 7),
                                       ('MOUNT', MOUNT_A, 12)):
                with self.subTest(slot=slot, ident=ident):
                    request = RequestFactory().get('/', {'slot': slot})
                    context = view.item_exchange(request, self.char.pk)
                    if slot == 'PET':
                        self.assertEqual(5, context['worn_piece']['level'])
                    card = next(one for one in context['items_page'] if one['id'] == ident)
                    self.assertEqual((level, str(level)), (card['level'], card['lines'][0]['text']))

import copy
import json
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase

from chardata import wakfu_build_options as options
from chardata import wakfu_enchant as enchant
from chardata import wakfu_enchant_view as view
from chardata.solution import set_minimal_solution
from chardata.tests_wakfu_runes_enter_every_total_and_gate import ARuneCase, MELEE, RED
from chardata.tests_wakfu_solve_obeys_every_rule_on_invented_items import ALPHA, HELM_A, LEVEL
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_invented_aptitudes import add_ability, add_category
from chardata.wakfu_invented_sublimations import block, use_block
from chardata.wakfu_solution import WakfuSolution
from chardata.wakfu_solution_for_tests import make_char

POINT, RETIRED = 31, 999999999


class WorkshopChoicesTests(ARuneCase, TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        add_category(cls.structure, 2, [1, 2, 3])
        add_ability(cls.structure, POINT, 2, 3, hp=10)

    def setUp(self):
        use_block(self, block())
        self.char = make_char(get_user_model().objects.create_user('smith'), level=LEVEL,
                              class_id=ALPHA, runes=options.OFF, sublimations=options.OFF)
        self.stored = WakfuSolution(
            level=LEVEL, class_id=ALPHA, item_per_slot={'HEAD': HELM_A}, aptitudes={POINT: 2})
        for module in (enchant, view):
            patch = mock.patch.object(module, 'get_structure', return_value=self.structure)
            patch.start()
            self.addCleanup(patch.stop)

    def test_new_runes_join_the_manual_points_on_the_same_helmet(self):
        set_minimal_solution(self.char, self.stored)
        snap = enchant.stored_result(self.char)
        enchant.save(self.char, snap, enchant.solver_choices(snap)._replace(aptitudes={POINT: 1}))
        options.change(self.char, runes=options.ON)
        found = copy.copy(self.stored)
        found.runes = {'HEAD': ((MELEE, RED, 1, 2, True),)}
        enchant.carry(self.char, found)
        after = enchant.from_solution(self.structure, found)
        self.assertEqual(enchant.Choices({'HEAD': ((RED, MELEE, 1),)}, {}, {}, {POINT: 1}),
                         enchant.choices_of(self.char, after))

    def post(self, action, data):
        request = RequestFactory().post('/', json.dumps(data), content_type='application/json')
        return action(request, self.char.pk)

    def test_the_initial_and_reset_choices_can_both_be_saved(self):
        self.stored.aptitudes[RETIRED] = 3
        set_minimal_solution(self.char, self.stored)
        texts = view.Texts({}, {}, 'Points')
        with wakfu_flag(True), mock.patch.object(view, 'get_char_or_raise', return_value=self.char), \
                mock.patch.object(view.data, 'database_path', return_value=str(self.db)), \
                mock.patch.object(view.data, 'index', return_value=SimpleNamespace(by_id={})), \
                mock.patch.object(view, '_texts', return_value=texts), \
                mock.patch.object(view, '_categories', return_value=[]), \
                mock.patch.object(view, '_offered', return_value=[]):
            page = json.loads(view.editor_context(self.char)['data'])
            for step in ('initial', 'reset'):
                with self.subTest(step=step):
                    choices = page['choices']
                    self.assertEqual({str(POINT): 2}, choices['aptitudes'])
                    choices['aptitudes'][str(POINT)] = 1
                    saved = self.post(view.enchant_save, dict(choices, result=page['result']))
                    self.assertEqual(200, saved.status_code)
                    token = json.loads(saved.content)['result']
                    reset = self.post(view.enchant_reset, {'result': token})
                    self.assertEqual(200, reset.status_code)
                    page = json.loads(reset.content)
            forged = dict(page['choices'], result=page['result'], aptitudes={str(RETIRED): 3})
            self.assertEqual(400, self.post(view.enchant_save, forged).status_code)

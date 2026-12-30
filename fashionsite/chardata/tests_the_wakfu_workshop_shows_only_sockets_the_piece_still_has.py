import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from chardata import wakfu_enchant, wakfu_enchant_view
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import IOP, make_char
from fashionistapulp.structure import get_structure, set_current_game_version
from fashionistapulp.wakfu_runes import SOCKET_COLOURS


class ReducedSocketTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        enabled = wakfu_flag(True)
        enabled.__enter__()
        self.addCleanup(enabled.__exit__, None, None, None)
        owner = get_user_model().objects.create_user('alder', password='workshop')
        self.client.force_login(owner)
        self.char = make_char(owner)
        self.position = 'LEGS'
        self.sockets = [[SOCKET_COLOURS[n], None, None] for n in (0, 1, 2, 0)]
        self.snap = dict(version=wakfu_enchant.RESULT_VERSION, level=self.char.level, class_id=IOP,
                         battleground=False, worn={self.position: 910030}, levels={},
                         runes={self.position: self.sockets}, sublimations={}, specials={},
                         aptitudes={}, passives=[], opt_in={}, fight=False, landing={})
        wakfu_enchant.store_result(self.char, self.snap)
        self.char.save(update_fields=['minimal_solution'])
        structure = get_structure('wakfu')
        catalogue = patch.dict(structure.items_dict, {910030: SimpleNamespace(shard_slots=(0, 2))})
        catalogue.start()
        self.addCleanup(catalogue.stop)

    def post(self, action, payload):
        with patch.object(wakfu_enchant_view, '_worn_names', return_value={}), \
                patch.object(wakfu_enchant_view, '_reading', return_value={'problems': []}):
            return self.client.post('/wakfu/enchant/%d/%s/' % (self.char.pk, action),
                                    json.dumps(payload), content_type='application/json')

    def editor_choices(self):
        def script(_structure, _snap, _char, choices, _texts, _names):
            return {'choices': wakfu_enchant_view._choices_json(choices)}

        with patch.multiple(wakfu_enchant_view, _texts=Mock(return_value=SimpleNamespace(
                characteristics='Characteristics')), _worn_names=Mock(return_value={}),
                _item_cards=Mock(return_value=[]), _categories=Mock(return_value=[]),
                _script_data=Mock(side_effect=script)):
            return json.loads(wakfu_enchant_view.editor_context(self.char)['data'])['choices']

    def test_editor_trims_saved_choices_and_a_save_still_rejects_extra_sockets(self):
        held = wakfu_enchant.solver_choices(self.snap)
        wakfu_enchant.save(self.char, self.snap, held)
        self.char.refresh_from_db()
        choices = self.editor_choices()
        self.assertEqual(self.sockets[:2], choices['runes'][self.position])
        current = wakfu_enchant.stored_result(self.char)
        self.assertEqual(4, len(wakfu_enchant.choices_of(self.char, current).runes[self.position]))
        choices['result'] = wakfu_enchant.revision(current, self.char)
        refused = self.post('save', dict(choices, runes={self.position: self.sockets}))
        self.assertEqual((400, 'malformed'), (refused.status_code, refused.json()['error']))
        self.assertEqual(200, self.post('save', choices).status_code)
        self.char.refresh_from_db()
        self.assertEqual(2, len(wakfu_enchant.choices_of(self.char, current).runes[self.position]))

    def test_reset_sends_the_trimmed_solver_choices_without_writing_the_snapshot(self):
        current = wakfu_enchant.stored_result(self.char)
        held = self.char.minimal_solution
        answer = self.post('reset', {'result': wakfu_enchant.revision(current, self.char)})
        self.assertEqual(200, answer.status_code)
        self.assertEqual(self.sockets[:2], answer.json()['choices']['runes'][self.position])
        self.char.refresh_from_db()
        self.assertEqual(held, self.char.minimal_solution)

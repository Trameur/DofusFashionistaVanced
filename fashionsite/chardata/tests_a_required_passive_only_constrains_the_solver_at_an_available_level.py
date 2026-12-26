import pickle
from types import SimpleNamespace
from unittest import mock

from django.test import TestCase

from chardata import fashion_action
from chardata.char_blobs import read_char_blob
from chardata.required_passives import known_required_passives
from fashionistapulp.model import ModelInput, REQUIRED_PASSIVES_OPTION
from fashionistapulp.structure import get_current_game_version, set_current_game_version


class RequiredPassiveLevelTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, get_current_game_version())
        set_current_game_version('dofus3')
        structure = mock.Mock()
        structure.passive_sources = {41: SimpleNamespace(items=[1, 2], sets=[]),
                                     42: SimpleNamespace(items=[3], sets=[(7, 2)])}
        structure.get_available_items_list.return_value = [
            SimpleNamespace(id=item, level=level) for item, level in
            [(1, 10), (2, 20), (3, 90), (4, 25), (5, 40)]]
        structure.get_sets_list.return_value = [SimpleNamespace(id=7, items=[4, 5])]
        for name, value in [('chardata.required_passives.get_structure', structure),
                            ('chardata.fashion_action.get_inclusions_dict', {})]:
            patcher = mock.patch(name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def options(self, char):
        with mock.patch.object(fashion_action, 'get_char_or_raise', return_value=char):
            return fashion_action.get_options(None, 1)

    def test_lowering_the_level_suspends_only_unavailable_choices_until_the_first_source_is_ready(self):
        saved = {REQUIRED_PASSIVES_OPTION: [42, 41]}
        char = SimpleNamespace(game_version='dofus3', level=90, options=pickle.dumps(saved))
        for level, required in [(90, (41, 42)), (10, (41,)), (1, ()), (39, (41,)), (40, (41, 42))]:
            with self.subTest(level=level):
                char.level = level
                options = self.options(char)
                self.assertEqual(required, options.get(REQUIRED_PASSIVES_OPTION, ()))
                kept = read_char_blob(char.options, {}, 'options')
                self.assertEqual(saved, kept)
                self.assertEqual((41, 42), known_required_passives(kept))

    def test_a_suspended_choice_gives_the_same_solver_key_as_no_choice(self):
        char = SimpleNamespace(game_version='dofus3', level=1, options=pickle.dumps({}))
        plain = self.options(char)
        char.options = pickle.dumps({REQUIRED_PASSIVES_OPTION: [42]})
        suspended = self.options(char)
        self.assertNotIn(REQUIRED_PASSIVES_OPTION, suspended)
        self.assertNotIn(REQUIRED_PASSIVES_OPTION, plain)

        def key(options):
            return ModelInput(1, {}, {}, {}, [], {}, options, 'Iop', 0).cache_key()

        self.assertEqual(key(plain), key(suspended))

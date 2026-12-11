# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A required passive is met by any piece or set that grants it, counts once when two sources are worn, and a build that never asked for one solves as before."""

import pickle
from collections import defaultdict
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase

from chardata import fashion_action
from chardata.char_blobs import read_char_blob
from chardata.coaching_view import create_build
from chardata.create_project_view import create_project
from chardata.models import Char
from chardata.options_view import parse_options_post
from chardata.required_passives import (FIELD, OFFERED_FIELD, known_required_passives,
                                        offered_passives, passive_entries)
from chardata.setup_options import edit_values, options_summary
from chardata.tests_the_hand_door_saves_no_minimum_as_the_setup_panel_says import one_element_box
from chardata.tests_the_setup_creation_doors_support import door_fields
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.item_effects import effect_term, load_effect_table
from fashionistapulp.model import (PASSIVE_PREFIX, REQUIRED_PASSIVES_OPTION, Model, ModelInput,
                                   required_passives)
from fashionistapulp.passives import PassiveSources, read_passive_sources
from fashionistapulp.structure import get_structure, set_current_game_version

EMERALD_GREEN = 8393
TURQUOISE_BLUE = 5952
RUBY_RED = 8396
DOFUS_PASSIVES = {8393: 'Emerald Dofus', 8395: 'Crimson Dofus', 8394: 'Ochre Dofus',
                  5952: 'Turquoise Dofus', 18665: 'Ivory Dofus', 18629: 'Ebony Dofus'}
OPTIONS = {'ap_exo': False, 'mp_exo': False, 'range_exo': False,
           'dofus': True, 'trophies': True, 'dragoturkey': True,
           'seemyool': True, 'rhineetle': True, 'prysmaradite': False,
           'shields': True}
WEIGHTS = {'vit': 1, 'str': 3, 'ap': 400, 'mp': 300, 'permedam': 2, 'perrandam': 2}


def _set_granting(structure, spell_id):
    return structure.get_set_by_id(structure.passive_sources[spell_id].sets[0][0])


def _slot(structure, item_id):
    return structure.get_type_name_by_id(structure.get_item_by_id(item_id).type).lower()


class PassiveSourcesAreReadFromTheLinesTests(SimpleTestCase):

    def test_an_invented_item_and_set_bonus_name_the_same_passive(self):
        dofus = SimpleNamespace(id=1, localized_extras={
            'en': ['{{spell,42,1::Green Glow}}:', 'Shield each turn.'],
            'fr': ['{{spell,42,1::Lueur Verte}} :', 'Bouclier.']})
        plain = SimpleNamespace(id=2, localized_extras={'en': ['Heals {{spell,42,1::Green Glow}}.']})
        relics = SimpleNamespace(id=7, localized_extras={
            3: {'en': ['{{spell,42,1::Green Glow}}:']},
            2: {'en': ['{{spell,42,1::Green Glow}}:']}})
        sources = read_passive_sources([dofus, plain], [relics])
        self.assertEqual([42], list(sources))
        self.assertEqual([1], sources[42].items)
        self.assertEqual([(7, 2)], sources[42].sets)
        self.assertEqual('Lueur Verte', sources[42].name('fr'))
        self.assertEqual('Green Glow', sources[42].name('de'))

    def test_dofus3_emerald_green_comes_from_the_emerald_dofus_and_two_elil_pieces(self):
        structure = get_structure('dofus3')
        passive = structure.passive_sources[EMERALD_GREEN]
        self.assertEqual([structure.get_item_by_name('Emerald Dofus').id], passive.items)
        self.assertEqual(1, len(passive.sets))
        self.assertEqual(2, passive.sets[0][1])
        self.assertEqual("Elil's Relics", _set_granting(structure, EMERALD_GREEN).name)

    def test_the_setup_page_offers_the_six_dofus_passives_a_set_also_grants(self):
        structure = get_structure('dofus3')
        offered = {spell_id: level for spell_id, level, _items, _sets in offered_passives(structure)}
        self.assertEqual(set(DOFUS_PASSIVES), set(offered))
        self.assertEqual(structure.get_item_by_name('Emerald Dofus').level, offered[EMERALD_GREEN])
        self.assertNotIn(RUBY_RED, offered)

    def test_an_offered_passive_names_its_sources(self):
        structure = get_structure('dofus3')
        entry = [entry for entry in passive_entries(structure, 'en')
                 if entry['spell_id'] == EMERALD_GREEN][0]
        self.assertEqual('Emerald Green', entry['name'])
        self.assertEqual("Emerald Dofus or 2 pieces of Elil's Relics", entry['sources'])
        self.assertEqual(FIELD % EMERALD_GREEN, entry['field'])

    def test_the_options_read_only_whole_spell_ids(self):
        self.assertEqual((), required_passives({}))
        self.assertEqual((), required_passives(None))
        self.assertEqual((5, 8393), required_passives(
            {REQUIRED_PASSIVES_OPTION: [8393, '7', True, 5, 8393]}))


class _Solves(SimpleTestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        set_current_game_version('dofus3')
        cls.structure = get_structure('dofus3')
        cls.model = Model()

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('dofus3')

    def setup_model(self, required=(), forbidden=(), locked=None, weights=WEIGHTS):
        base = {name: 0 for name, _key in STATS_NAMES}
        base.update({'AP': 7, 'MP': 3, 'Summon': 1, 'Prospecting': 100, 'Pods': 1000})
        options = dict(OPTIONS)
        if required:
            options[REQUIRED_PASSIVES_OPTION] = list(required)
        self.model.setup(ModelInput(200, base, {}, dict(locked or {}), set(forbidden),
                                    dict(weights), options, 'Iop', 995))
        return self.model

    def solve(self, **kwargs):
        model = self.setup_model(**kwargs)
        model.run()
        return model

    def worn(self, model):
        return set(model.get_result_minimal().item_per_slot.values())

    def set_pieces(self, spell_id):
        return set(_set_granting(self.structure, spell_id).items)


class ARequiredPassiveIsMetByAnySourceTests(_Solves):

    def test_requiring_emerald_green_wears_the_emerald_dofus_or_two_elil_pieces(self):
        model = self.solve(required=[EMERALD_GREEN])
        self.assertEqual('Optimal', model.get_solved_status())
        worn = self.worn(model)
        dofus = self.structure.get_item_by_name('Emerald Dofus').id
        self.assertTrue(dofus in worn or len(worn & self.set_pieces(EMERALD_GREEN)) >= 2, worn)

    def test_with_the_emerald_dofus_forbidden_two_elil_pieces_bring_the_passive(self):
        dofus = self.structure.get_item_by_name('Emerald Dofus').id
        model = self.solve(required=[EMERALD_GREEN], forbidden=[dofus])
        self.assertEqual('Optimal', model.get_solved_status())
        worn = self.worn(model)
        self.assertNotIn(dofus, worn)
        self.assertGreaterEqual(len(worn & self.set_pieces(EMERALD_GREEN)), 2)
        self.assertEqual(1, model.problem.pulp_vars['%s_%d' % (PASSIVE_PREFIX, EMERALD_GREEN)].varValue)

    def test_with_every_source_forbidden_the_solver_proves_no_set_fits(self):
        dofus = self.structure.get_item_by_name('Emerald Dofus').id
        model = self.solve(required=[EMERALD_GREEN],
                           forbidden=[dofus] + sorted(self.set_pieces(EMERALD_GREEN)))
        self.assertEqual('Infeasible', model.get_solved_status())

    def test_a_passive_one_item_grants_is_required_by_wearing_that_item(self):
        vulbis = self.structure.get_item_by_name('Vulbis Dofus').id
        self.assertEqual([vulbis], self.structure.passive_sources[RUBY_RED].items)
        self.assertEqual([], self.structure.passive_sources[RUBY_RED].sets)
        model = self.solve(required=[RUBY_RED])
        self.assertEqual('Optimal', model.get_solved_status())
        self.assertIn(vulbis, self.worn(model))


class APassiveCountsOnceTests(_Solves):

    def test_the_turquoise_dofus_and_two_tiama_pieces_earn_the_passive_once(self):
        dofus = self.structure.get_item_by_name('Turquoise Dofus').id
        pieces = sorted(item_id for item_id in self.set_pieces(TURQUOISE_BLUE)
                        if _slot(self.structure, item_id) != 'weapon')[:2]
        locked = {_slot(self.structure, item_id): item_id for item_id in pieces}
        locked['dofus1'] = dofus
        model = self.solve(locked=locked)
        self.assertEqual('Optimal', model.get_solved_status())
        self.assertTrue(set(locked.values()) <= self.worn(model))
        column = '%s_%d' % (PASSIVE_PREFIX, TURQUOISE_BLUE)
        self.assertEqual(1, model.problem.pulp_vars[column].varValue)
        self.assertEqual(1, model.problem.pulp_vars[column].upBound)
        table = load_effect_table('dofus3')
        term = effect_term(table['items'][str(self.structure.get_item_by_id(dofus).ankama_id)],
                           WEIGHTS, 200)
        self.assertGreater(term, 0)
        self.assertAlmostEqual(term, model.problem.obj_vars[column])
        self.assertNotIn('p_%d' % dofus, model.problem.obj_vars)
        tiama = _set_granting(self.structure, TURQUOISE_BLUE).id
        self.assertEqual([], [name for name in model.problem.obj_vars
                              if name.startswith('ss_%d_' % tiama)])


class AStartStoredBeforeThePassivesTests(_Solves):

    def test_a_start_without_passive_columns_is_priced_with_the_passive_its_dofus_gives(self):
        dofus = self.structure.get_item_by_name('Turquoise Dofus').id
        model = self.solve(locked={'dofus1': dofus})
        self.assertEqual('Optimal', model.get_solved_status())
        optimum = model.problem.objective_value
        start = {variable.name: variable.varValue for variable in model.problem.pulp_lp.variables()
                 if not variable.name.startswith(PASSIVE_PREFIX + '_')}
        self.assertEqual(1, model._start_with_passives(start)['%s_%d' % (PASSIVE_PREFIX, TURQUOISE_BLUE)])
        model = self.setup_model(locked={'dofus1': dofus})
        model.run(warm_start=start)
        self.assertAlmostEqual(optimum, model.problem.start_objective, places=3)


class ARequiredPassiveWithNoAvailableSourceTests(SimpleTestCase):

    def test_a_stored_passive_whose_sources_are_gone_is_not_reported_as_required(self):
        passive = PassiveSources(EMERALD_GREEN)
        passive.items.append(1)
        passive.sets.append((2, 2))
        structure = type('InventedStructure', (), {})()
        structure.passive_sources = {EMERALD_GREEN: passive}
        structure.get_available_items_list = lambda: []
        structure.get_sets_list = lambda: []
        self.assertEqual((), known_required_passives({REQUIRED_PASSIVES_OPTION: [EMERALD_GREEN]},
                                                     structure))


class ABuildWithoutTheOptionSolvesAsBeforeTests(_Solves):

    def expected_item_terms(self):
        table = load_effect_table('dofus3')
        expected = defaultdict(float)
        for key, entry in table['items'].items():
            term = effect_term(entry, WEIGHTS, 200)
            item = self.model._effect_table_item(key)
            if term and item is not None:
                expected[item.id] += term
        return expected

    def test_only_the_six_dofus_with_a_set_twin_move_their_weight_to_the_passive(self):
        model = self.setup_model()
        carriers = {self.structure.get_item_by_name(name).id: spell_id
                    for spell_id, name in DOFUS_PASSIVES.items()}
        for item_id, term in self.expected_item_terms().items():
            with self.subTest(item=item_id):
                if item_id in carriers:
                    self.assertNotIn('p_%d' % item_id, model.problem.obj_vars)
                    self.assertAlmostEqual(term, model.problem.obj_vars[
                        '%s_%d' % (PASSIVE_PREFIX, carriers[item_id])])
                else:
                    self.assertAlmostEqual(term, model.problem.obj_vars['p_%d' % item_id])

    def test_a_setup_without_the_option_leaves_every_passive_free_after_one_that_had_it(self):
        self.setup_model(required=[EMERALD_GREEN, RUBY_RED])
        model = self.setup_model()
        vulbis = self.structure.get_item_by_name('Vulbis Dofus').id
        self.assertEqual(0, model.problem.pulp_vars['p_%d' % vulbis].lowBound)
        self.assertEqual(0, model.problem.pulp_vars[
            '%s_%d' % (PASSIVE_PREFIX, EMERALD_GREEN)].lowBound)
        self.assertEqual([], [name for name, variable in model.problem.pulp_vars.items()
                              if (name.startswith('p_') or name.startswith(PASSIVE_PREFIX))
                              and variable.lowBound])


class TheOptionIsStoredWithTheBuildOptionsTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('dofus3')
        self.owner = User.objects.create_user('passives', 'passives@test.local', 'pw-passives-1')
        request = RequestFactory().post('/')
        request.user = self.owner
        self.char = create_build(request, 'Iop', 200, {'str'}, 'dofus3')

    def reloaded(self):
        return Char.objects.get(id=self.char.id)

    def solver_options(self):
        with mock.patch.object(fashion_action, 'get_char_or_raise', return_value=self.reloaded()):
            return fashion_action.get_options(None, self.char.id)

    def post(self, fields):
        request = RequestFactory().post('/', fields)
        request.user = self.owner
        return request

    def test_an_old_build_without_the_option_loads_and_solves_with_its_old_options(self):
        legacy = {'ap_exo': True, 'mp_exo': True, 'dofus': True, 'dragoturkey': True,
                  'seemyool': True, 'rhineetle': True, 'prysmaradite': True}
        Char.objects.filter(id=self.char.id).update(options=pickle.dumps(legacy))
        char = self.reloaded()
        options = self.solver_options()
        self.assertNotIn(REQUIRED_PASSIVES_OPTION, options)
        self.assertEqual({'ap_exo', 'range_exo', 'mp_exo', 'dofus', 'dragoturkey', 'seemyool',
                          'rhineetle', 'prysmaradite', 'shields', 'trophies'}, set(options))
        values = edit_values(char)
        self.assertEqual([None] * len(DOFUS_PASSIVES),
                         [values[FIELD % spell_id] for spell_id in DOFUS_PASSIVES])
        self.assertNotIn('Required passives', options_summary(char))

    def test_the_posted_section_stores_the_checked_passives_for_the_solver(self):
        options = parse_options_post(self.post({OFFERED_FIELD: '1', FIELD % EMERALD_GREEN: 'on',
                                                FIELD % RUBY_RED: 'on'}), self.char)
        self.assertEqual([EMERALD_GREEN], options[REQUIRED_PASSIVES_OPTION])
        stored = read_char_blob(self.char.options, {}, 'options', self.char)
        stored[REQUIRED_PASSIVES_OPTION] = options[REQUIRED_PASSIVES_OPTION]
        Char.objects.filter(id=self.char.id).update(options=pickle.dumps(stored))
        self.assertEqual((EMERALD_GREEN,), self.solver_options()[REQUIRED_PASSIVES_OPTION])
        self.assertIn('Required passives: Emerald Green', options_summary(self.reloaded()))
        self.assertEqual('on', edit_values(self.reloaded())[FIELD % EMERALD_GREEN])

    def test_a_section_posted_unchecked_or_not_posted_writes_nothing_for_a_build_that_never_had_one(self):
        self.assertNotIn(REQUIRED_PASSIVES_OPTION,
                         parse_options_post(self.post({OFFERED_FIELD: '1'}), self.char))
        self.assertNotIn(REQUIRED_PASSIVES_OPTION,
                         parse_options_post(self.post({FIELD % EMERALD_GREEN: 'on'}), self.char))

    def test_a_passive_unknown_to_the_version_never_reaches_the_solver(self):
        stored = read_char_blob(self.char.options, {}, 'options', self.char)
        stored[REQUIRED_PASSIVES_OPTION] = [999999999]
        Char.objects.filter(id=self.char.id).update(options=pickle.dumps(stored))
        self.assertNotIn(REQUIRED_PASSIVES_OPTION, self.solver_options())

    def test_the_setup_page_stores_the_passives_group_only_when_it_changed(self):
        def create(extra):
            fields = door_fields('optimize', 'Iop', 200, one_element_box('dofus3')) + extra
            data = {}
            for key, value in fields:
                data.setdefault(key, []).append(value)
            request = RequestFactory().post('/', data)
            request.user = self.owner
            request.game_version = 'dofus3'
            self.assertEqual(302, create_project(request).status_code)
            set_current_game_version('dofus3')
            char = Char.objects.order_by('-id').first()
            return read_char_blob(char.options, {}, 'options', char)

        checked = [(OFFERED_FIELD, '1'), (FIELD % EMERALD_GREEN, 'on')]
        self.assertNotIn(REQUIRED_PASSIVES_OPTION, create(checked))
        self.assertEqual([EMERALD_GREEN], create(checked + [('setup_options', 'passives')])[
            REQUIRED_PASSIVES_OPTION])

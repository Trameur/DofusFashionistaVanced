# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The build details page flags, without a solve, the minimums above their cap, the maximums under their minimum, the locks the build cannot wear and the settings changed since its set, at load and in the save answer."""
import json
import re

from django.apps import apps
from django.contrib.auth.models import User
from django.db import models
from django.test import RequestFactory, SimpleTestCase

from chardata import create_project_view
from chardata.coaching_view import create_build
from chardata.fashion_action import (_bind_search, _model_input, search_turn,
                                     settings_changed_since_the_set)
from chardata.models import Char
from chardata.presets import guard_plan
from chardata.solution import set_minimal_solution
from chardata.stats_weights import get_stats_weights
from chardata.temporix_mode import char_uses_temporix
from chardata.tests_every_preset_keeps_its_weights_and_minimums import _version_path
from chardata.tests_the_build_details_page_edits_the_locked_items import FEMALE_ONLY, _Locks, slot_fields
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from chardata.weights_minimums import edit_sections, minimum_keys, page_state
from fashionistapulp.dofus_constants import get_stat_maximum
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
INITIAL_STATE = re.compile(r'var initialState = (\{.*?\});\r?\n')


class _Checks(_Locks):

    def request(self, char):
        set_current_game_version(char.game_version)
        request = RequestFactory().get(_version_path(char.game_version, '/project/%d/' % char.pk))
        request.user = self.owner
        request.session = self.client.session
        request.game_version = char.game_version
        return request

    def give_a_set(self, char, search=True):
        """Stores a set the way a solve stopped on time stores it, keyed on the build's settings now."""
        char = self.reload(char)
        result = ModelResultMinimal({}, {}, {})
        if search:
            result.search = {'objective': 1.0, 'bound': 2.0, 'start': b'x', 'limit': 30}
            model_input = _model_input(self.request(char), char,
                                       get_stats_weights(char, persist=False))
            _bind_search(result, model_input, guard_plan(char), search_turn(char))
        set_minimal_solution(char, result)
        return char

    def untouched(self, char):
        """What the page posts on a save of untouched sections: identity, choices, turn reach and sex as stored."""
        state = create_project_view._get_state_from_char(self.reload(char))
        fields = [('priority', state['priority']), ('play_mode', state['play_mode']),
                  ('guard_pct', str(state['guard_pct'])), ('gender', str(state['gender']))]
        if state.get('turn_reach'):
            fields += [('turn_reach', state['turn_reach']),
                       ('turn_distance', str(state['turn_distance']))]
        return fields

    def checks(self, char, fields=()):
        return self.save(char, self.untouched(char) + list(fields)).json()['checks']

    def loaded_checks(self, char):
        return json.loads(INITIAL_STATE.search(self.edit_page(char)).group(1))['checks']

    def weight_key(self, char):
        rows = [row for section in edit_sections(self.reload(char)) for row in section['rows']]
        return [row['key'] for row in rows
                if row['weight'] and not row['aggregate'] and not row['derived']][0]

    def capped_minimum(self, char):
        """(stat key, cap) of a minimum the version bounds that a save stores as typed."""
        char = self.reload(char)
        structure = get_structure(char.game_version)
        caps = get_stat_maximum(char.game_version, temporix=char_uses_temporix(char))
        keys = set(minimum_keys(char.game_version))
        for name in ('Summon', '% Neutral Resist', '% Fire Resist'):
            stat = structure.get_stat_by_name(name)
            if name in caps and stat is not None and stat.key in keys:
                return stat.key, caps[name]
        self.fail('no capped minimum on %s' % char.game_version)


class EachCheckFiresAndClearsTests(_Checks):

    def test_a_minimum_above_its_cap_is_flagged_at_load_and_in_the_save_answer_and_clears_when_lowered(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.assertEqual([], self.checks(char)['weights'])
                key, cap = self.capped_minimum(char)
                fired = self.checks(char, [('setup_weights', 'minimums'), ('min_%s' % key, str(cap + 5))])
                self.assertEqual(1, len(fired['weights']))
                self.assertIn('(%d)' % cap, fired['weights'][0])
                self.assertNotIn('<', fired['weights'][0])
                self.assertEqual(fired, self.loaded_checks(char))
                cleared = self.checks(char, [('setup_weights', 'minimums'), ('min_%s' % key, str(cap))])
                self.assertEqual([], cleared['weights'])
                self.assertEqual([], self.loaded_checks(char)['weights'])

    def test_a_maximum_under_its_minimum_is_flagged_and_clears_when_raised(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                rows = [('setup_weights', 'minimums'), ('min_vit', '3000'), ('max_posted', '1'),
                        ('max_stat', 'vit'), ('max_mode', 'absolute')]
                fired = self.checks(char, rows + [('max_value', '2000')])
                self.assertEqual(1, len(fired['weights']))
                self.assertIn('3000', fired['weights'][0])
                self.assertIn('2000', fired['weights'][0])
                self.assertEqual(fired['weights'], self.loaded_checks(char)['weights'])
                cleared = self.checks(char, rows + [('max_value', '4000')])
                self.assertEqual([], cleared['weights'])

    def test_the_messages_are_the_failure_page_ones_in_french(self):
        char = self.create('dofus3')
        key, cap = self.capped_minimum(char)
        set_current_game_version('dofus3')
        response = self.client.post('/fr/saveproject/%d/' % char.pk, dict(
            self.identity(char) + self.untouched(char)
            + [('setup_weights', 'minimums'), ('min_%s' % key, str(cap + 5))]))
        self.assertEqual(200, response.status_code)
        self.assertTrue(response.json()['checks']['weights'][0].startswith('Diminue ces '))

    def test_a_lock_the_build_cannot_wear_is_flagged_and_clears_when_it_can_again(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                slot, female = FEMALE_ONLY[version]
                locked = self.checks(char, [('gender', '1')] + slot_fields({slot: female}))
                self.assertEqual([], locked['locks'])
                fired = self.checks(char, [('gender', '0')])
                self.assertEqual([slot], fired['locks'])
                self.assertTrue(self.reload(char).inclusions)
                self.assertEqual([slot], self.loaded_checks(char)['locks'])
                self.assertEqual([], self.checks(char, [('gender', '1')])['locks'])


class TheChangedFlagFollowsTheSolverInputTests(_Checks):

    def other_range_exo(self, char):
        stored = self.options(char).get('range_exo')
        if char.game_version == 'retro':
            return '0' if stored not in (None, False, 0, '0') else '1'
        return 'no' if stored in (True, 'yes') else 'yes'

    def changes(self, char):
        char = self.reload(char)
        weight = self.weight_key(char)
        shown = page_state(char)['weights']
        return {
            'weight': [('setup_weights', 'weights'),
                       ('weight_%s' % weight, str(int(shown[weight]) + 7))],
            'minimum': [('setup_weights', 'minimums'), ('min_vit', '1234')],
            'option': [('setup_options', 'exos'), ('range_exo', self.other_range_exo(char))],
            'lock': slot_fields({'amulet': self.wearable(char, 'amulet').id}),
            'forbid': [('setup_forbids', 'items'),
                       ('forbid_add', str(self.wearable(char, 'belt').id))],
        }

    def test_a_save_of_untouched_sections_keeps_the_flag_off(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.give_a_set(self.create(version))
                self.assertFalse(self.loaded_checks(char)['changed'])
                self.assertFalse(self.checks(char)['changed'])
                self.assertFalse(self.checks(char)['changed'])
                self.assertFalse(self.loaded_checks(char)['changed'])

    def test_each_kind_of_change_turns_the_flag_on(self):
        for version in VERSIONS:
            for kind in ('weight', 'minimum', 'option', 'lock', 'forbid'):
                with self.subTest(version=version, kind=kind):
                    char = self.give_a_set(self.create(version))
                    before = self.reload(char).minimal_solution
                    self.assertTrue(self.checks(char, self.changes(char)[kind])['changed'])
                    self.assertTrue(self.loaded_checks(char)['changed'])
                    self.assertEqual(bytes(before), bytes(self.reload(char).minimal_solution))

    def test_a_build_with_no_set_shows_no_changed_notice(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.assertFalse(self.reload(char).minimal_solution)
                self.assertFalse(self.loaded_checks(char)['changed'])
                self.assertFalse(self.checks(char, self.changes(char)['weight'])['changed'])
                self.assertIsNone(settings_changed_since_the_set(self.request(char), self.reload(char)))

    def test_a_set_that_kept_no_search_key_shows_no_changed_notice(self):
        char = self.give_a_set(self.create('dofus3'), search=False)
        self.assertFalse(self.checks(char, self.changes(char)['weight'])['changed'])
        self.assertIsNone(settings_changed_since_the_set(self.request(char), self.reload(char)))


def row_counts():
    return {model._meta.label: model.objects.count() for model in apps.get_models()}


def char_columns(char):
    char = Char.objects.get(pk=char.pk)
    return {field.name: getattr(char, field.attname) for field in Char._meta.concrete_fields
            if not isinstance(field, models.AutoField)}


class TheHelperWritesNothingTests(_Checks):

    def test_rows_and_the_builds_stored_columns_are_byte_identical_after_the_checks(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.give_a_set(self.create(version))
                self.checks(char, [('setup_weights', 'minimums'), ('min_vit', '1234')])
                char = self.reload(char)
                counts, columns = row_counts(), char_columns(char)
                request = self.request(char)
                self.assertTrue(settings_changed_since_the_set(request, char))
                create_project_view.live_checks(request, char, {})
                self.assertEqual(counts, row_counts())
                self.assertEqual(columns, char_columns(char))


class ThePageAnswersInEveryVersionTests(_Checks):

    def test_the_details_page_carries_the_checks_in_every_version(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.give_a_set(self.create(version))
                html = self.edit_page(char)
                self.assertEqual({'weights': [], 'locks': [], 'changed': False},
                                 self.loaded_checks(char))
                self.assertRegex(html, r'<p[^>]*id="setup-checks-weights"[^>]*></p>')
                self.assertIn('data-changed-message="Settings changed since this set"', html)

    def test_a_wakfu_build_opens_its_details_page_with_the_checks(self):
        set_current_game_version('wakfu')
        request = RequestFactory().post('/')
        request.user = self.owner
        char = create_build(request, 'Iop', 200, {'str'}, 'wakfu')
        request = RequestFactory().get('/wakfu/project/%d/' % char.pk)
        request.user = self.owner
        request.session = self.client.session
        request.game_version = 'wakfu'
        response = create_project_view.setup(request, char.id)
        self.assertEqual(200, response.status_code)
        state = json.loads(INITIAL_STATE.search(response.content.decode('utf-8')).group(1))
        self.assertFalse(state['checks']['changed'])


class TheScriptShowsTheChecksTests(SimpleTestCase):

    def test_unsaved_changes_win_over_the_changed_notice_and_nothing_shows_without_either(self):
        result = run_script(self, """
return [setupStatusText(true, true, 'U', 'C'), setupStatusText(false, true, 'U', 'C'),
        setupStatusText(false, false, 'U', 'C'), setupStatusText(true, false, 'U', 'C')];
""")
        self.assertEqual(['U', 'C', '', 'U'], result)

    def test_a_flagged_section_opens_on_load_and_after_a_save_that_brings_a_new_check(self):
        result = run_script(self, """
var none = {weights: [], locks: [], changed: false};
var flagged = {weights: ['Lower these minimums'], locks: ['hat'], changed: true};
return [setupChecksToOpen(null, flagged, false), setupChecksToOpen(null, none, false),
        setupChecksToOpen(none, flagged, true), setupChecksToOpen(flagged, flagged, true),
        setupChecksToOpen(none, flagged, false),
        setupChecksToOpen(flagged, {weights: ['Raise these maximums'], locks: ['hat', 'amulet']}, true)];
""")
        self.assertEqual([['setup-preview-details', 'locks'], [],
                          ['setup-preview-details', 'locks'], [], [],
                          ['setup-preview-details', 'locks']], result)

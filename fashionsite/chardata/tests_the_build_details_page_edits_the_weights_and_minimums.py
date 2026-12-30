# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Weights and Minimums section of the build details page saves only the groups it marks, as /weightsminspost/ saves them, and recomputes only when asked."""
import io
import json
import os
import pickle
import re

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.char_blobs import read_char_blob
from chardata.min_stats import MAXIMUMS_KEY, get_min_stats, get_min_stats_by_key
from chardata.models import Char
from chardata.presets import (ELEMENT_BOXES, GUARD_DEFAULT_PERCENT, PERCENT_RESIST_KEYS, PLAY_MODE_BY_KEY,
                              _standard_weights, apply_edit_choices, apply_setup_choices,
                              balanced_weights, default_build_weights, guard_plan,
                              option_column_modes, setup_boxes, solved_aspects, stored_choices)
from chardata.setup_preview import build_preview_state, edit_state
from chardata.smart_build import get_char_aspects, inert_aspects
from chardata.stats_weights import get_stats_weights
from chardata.tests_every_preset_keeps_its_weights_and_minimums import VERSIONS, _version_path
from chardata.tests_the_hand_door_saves_no_minimum_as_the_setup_panel_says import one_element_box
from chardata.tests_the_setup_creation_doors_support import door_fields
from chardata.tests_the_setup_preview_matches_the_build_the_door_creates import classes_of
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from chardata.weights_minimums import (_caps, combined_rows, edit_sections, other_saved_rows,
                                       page_state)
from fashionistapulp.structure import set_current_game_version
from fashionistapulp.temporix import version_has_temporix

WEIGHTS_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'chardata',
                              'weights_minimums.js')


def json_script(html, element_id):
    found = re.search(r'<script[^>]*\bid="?%s[\s">][^>]*>(.*?)</script>' % element_id, html, re.S)
    return json.loads(found.group(1))


def opening_tag(html, element_id):
    found = re.search(r'<[a-z]+[^>]*\bid="?%s[\s">][^>]*>' % element_id, html)
    return found.group(0) if found else ''


def damage_row(char):
    """Whether the version draws Damage as the sum of the elemental damages, with a minimum box."""
    return any(row['derived'] for section in edit_sections(char) for row in section['rows'])


def page_fields(char):
    """The weight_ and min_ fields the edit page posts for every row it draws, at the stored values."""
    state = page_state(char)

    def shown(value):
        return '' if value is None or value == '' else str(value)

    fields = []
    for section in edit_sections(char):
        for row in section['rows']:
            if row['aggregate']:
                continue
            if row['weight'] and not row['derived']:
                fields.append(('weight_%s' % row['key'], shown(state['weights'].get(row['key'], 0))))
            if row['minimum']:
                fields.append(('min_%s' % row['key'], shown(state['minimums'].get(row['key']))))
    for row in list(combined_rows(char)) + list(other_saved_rows(char)):
        fields.append(('min_%s' % row['key'], shown(state['minimums'].get(row['key']))))
    return fields


def maximum_fields(state):
    fields = [('max_posted', '1')]
    for entry in state['maximums']:
        fields += [('max_stat', entry['key']), ('max_mode', entry['mode']),
                   ('max_value', str(entry['value']))]
    return fields


class _EditWeights(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user('edit-weights', 'edit-weights@test.local',
                                             'pw-edit-weights-4')

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.client.force_login(self.owner)

    def post(self, version, path, fields):
        data = {}
        for key, value in fields:
            data.setdefault(key, []).append(value)
        set_current_game_version(version)
        return self.client.post(_version_path(version, path), data)

    def create(self, version, level=200, char_class=None, door='byhand'):
        char_class = char_class or sorted(classes_of(version))[0]
        fields = door_fields(door, char_class, level, one_element_box(version))
        self.assertEqual(302, self.post(version, '/createproject/', fields).status_code)
        return Char.objects.filter(owner=self.owner).order_by('-id').first()

    def reload(self, char):
        set_current_game_version(char.game_version)
        return Char.objects.get(pk=char.pk)

    def identity(self, char, level=None, boxes=None):
        char = self.reload(char)
        boxes = sorted(get_char_aspects(char)) if boxes is None else sorted(boxes)
        fields = [('project', char.name), ('charname', char.char_name),
                  ('level', str(char.level if level is None else level)),
                  ('class', char.char_class)]
        return fields + [('check_%s' % aspect, 'on') for aspect in boxes]

    def save(self, char, fields, level=None, boxes=None):
        response = self.post(char.game_version, '/saveproject/%d/' % char.pk,
                             self.identity(char, level, boxes) + list(fields))
        self.assertEqual(200, response.status_code)
        return response.json()

    def weights_page_post(self, char, fields):
        response = self.post(char.game_version, '/weightsminspost/%d/' % char.pk, fields)
        self.assertEqual(200, response.status_code)

    def blobs(self, char):
        char = self.reload(char)
        return char.stats_weight, char.minimum_stats

    def stored(self, char):
        char = self.reload(char)
        return get_stats_weights(char, persist=False), get_min_stats(char)

    def rows(self, char):
        """(two editable weight keys, one editable minimum key) of the version."""
        rows = [row for section in edit_sections(self.reload(char)) for row in section['rows']]
        weights = [row['key'] for row in rows
                   if row['weight'] and not row['aggregate'] and not row['derived']]
        minimums = [row['key'] for row in rows if row['minimum'] and not row['aggregate']]
        return weights[:2], 'vit' if 'vit' in minimums else minimums[0]

    def hand_edit(self, char):
        weights, minimum = self.rows(char)
        shown = page_state(self.reload(char))['weights']
        self.weights_page_post(char, [('weight_%s' % weights[0], str(shown[weights[0]] + 13)),
                                      ('min_%s' % minimum, '777'),
                                      ('max_posted', '1'), ('max_stat', minimum),
                                      ('max_mode', 'absolute'), ('max_value', '2000')])


class TheEditPageDrawsTheSectionTests(_EditWeights):

    def test_the_edit_page_draws_the_stored_weights_minimums_and_maximums_without_field_names(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.hand_edit(char)
                response = self.client.get(_version_path(version, '/project/%d/' % char.pk))
                html = response.content.decode('utf-8')
                self.assertRegex(opening_tag(html, 'setup-preview'), r'data-edit="?true')
                self.assertTrue(opening_tag(html, 'section-maximums'))
                self.assertTrue(opening_tag(html, 'button-reset-weights'))
                char = self.reload(char)
                self.assertEqual(json.loads(json.dumps(edit_state(char))),
                                 json_script(html, 'wm-state'))
                block = html[html.index(opening_tag(html, 'setup-preview')):html.index(opening_tag(html, 'wm-state'))]
                self.assertEqual([], re.findall(r'name="?(?:weight|min|max)_\w+', block))

    def test_the_page_state_carries_the_block_the_discard_restores(self):
        char = self.create('dofus3')
        self.hand_edit(char)
        state = self.save(char, [])
        char = self.reload(char)
        self.assertEqual(json.loads(json.dumps(edit_state(char))),
                         state['weights'])

    def test_the_creation_page_still_draws_the_read_only_panel_without_maximums(self):
        html = self.client.get('/setup/').content.decode('utf-8')
        self.assertNotIn('data-edit', opening_tag(html, 'setup-preview'))
        self.assertFalse(opening_tag(html, 'section-maximums'))
        self.assertFalse(opening_tag(html, 'button-reset-weights'))


class TheEditSaveStoresWhatTheWeightsPageStoresTests(_EditWeights):

    def test_touched_weights_and_minimums_are_stored_as_weightsminspost_stores_them(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                edited = self.create(version)
                reference = self.create(version)
                weights, minimum = self.rows(edited)
                shown = page_state(self.reload(edited))['weights']
                fields = [('weight_%s' % weights[0], str(shown[weights[0]] + 5)),
                          ('weight_%s' % weights[1], str(shown[weights[1]] + 9)),
                          ('min_%s' % minimum, '1234')]
                self.save(edited, [('setup_weights', 'weights'),
                                   ('setup_weights', 'minimums')] + fields)
                self.weights_page_post(reference, fields)
                self.assertEqual(self.stored(reference), self.stored(edited))

    def test_untouched_fields_keep_the_hand_edits(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.hand_edit(char)
                weights, minimum = self.rows(char)
                before_weights, before_minimums = self.stored(char)
                self.save(char, [('setup_weights', 'weights'),
                                 ('weight_%s' % weights[1], str(int(before_weights[weights[1]]) + 3))])
                after_weights, after_minimums = self.stored(char)
                self.assertEqual(before_weights[weights[0]], after_weights[weights[0]])
                self.assertEqual(int(before_weights[weights[1]]) + 3, after_weights[weights[1]])
                self.assertEqual(before_minimums, after_minimums)

    def test_a_field_of_a_group_that_is_not_marked_is_not_stored(self):
        char = self.create('dofus3')
        weights, minimum = self.rows(char)
        before = self.blobs(char)
        self.save(char, [('setup_weights', 'weights'), ('min_%s' % minimum, '4321')])
        self.assertEqual(before, self.blobs(char))
        self.save(char, [('setup_weights', 'minimums'), ('weight_%s' % weights[0], '999')])
        self.assertEqual(before, self.blobs(char))

    def test_a_save_without_the_groups_leaves_the_weights_and_minimums_blobs_byte_identical(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.hand_edit(char)
                weights, minimum = self.rows(char)
                before = self.blobs(char)
                self.save(char, [('weight_%s' % weights[0], '1'), ('min_%s' % minimum, '1')])
                self.assertEqual(before, self.blobs(char))
                self.save(char, [], level=150)
                self.assertEqual(before, self.blobs(char))

    def test_the_reset_stores_what_the_weights_page_reset_stores(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                edited = self.create(version)
                reference = self.create(version)
                for char in (edited, reference):
                    self.hand_edit(char)
                weights, _minimum = self.rows(edited)
                fields = [('weights_reset', '1'), ('weight_%s' % weights[1], '55')]
                self.save(edited, [('setup_weights', 'weights')] + fields)
                self.weights_page_post(reference, fields)
                self.assertEqual(self.stored(reference)[0], self.stored(edited)[0])

    def test_maximums_round_trip(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                edited = self.create(version)
                reference = self.create(version)
                _weights, minimum = self.rows(edited)
                rows = [('max_posted', '1'), ('max_stat', minimum), ('max_mode', 'absolute'),
                        ('max_value', '2500')]
                state = self.save(edited, [('setup_weights', 'minimums')] + rows)
                self.weights_page_post(reference, rows)
                self.assertEqual(self.stored(reference)[1], self.stored(edited)[1])
                self.assertEqual([{'key': minimum, 'value': 2500, 'mode': 'absolute'}],
                                 state['weights']['maximums'])
                before = self.blobs(edited)
                self.save(edited, [])
                self.assertEqual(before, self.blobs(edited))
                self.save(edited, [('setup_weights', 'minimums'), ('max_posted', '1')])
                self.assertNotIn(MAXIMUMS_KEY, self.stored(edited)[1])

    def test_the_temporix_clamp_applies_after_the_options_in_the_same_save(self):
        for version in [version for version in VERSIONS if version_has_temporix(version)]:
            with self.subTest(version=version):
                char = self.create(version)
                cap = _caps(self.reload(char))['ap']
                self.save(char, [('setup_options', 'temporix'), ('temporix', 'on'),
                                 ('setup_weights', 'minimums'), ('min_ap', str(cap + 2))])
                self.assertEqual(cap + 2, self.stored(char)[1]['AP'])
                self.save(char, [('setup_options', 'temporix'),
                                 ('setup_weights', 'minimums'), ('min_vit', '100')])
                self.assertEqual(cap, self.stored(char)[1]['AP'])

    def test_turning_temporix_off_leaves_the_stored_minimums_byte_identical(self):
        for version in [version for version in VERSIONS if version_has_temporix(version)]:
            with self.subTest(version=version):
                char = self.create(version)
                cap = _caps(self.reload(char))['ap']
                self.save(char, [('setup_options', 'temporix'), ('temporix', 'on'),
                                 ('setup_weights', 'minimums'), ('min_ap', str(cap + 2))])
                before = self.blobs(char)[1]
                self.save(char, [('setup_options', 'temporix')])
                self.assertEqual(before, self.blobs(char)[1])
                self.assertEqual(cap + 2, self.stored(char)[1]['AP'])


class TheRecomputeIsAskedForTests(_EditWeights):

    def focus_box(self, char):
        return 'vit' if 'vit' not in get_char_aspects(self.reload(char)) else 'res'

    def preview(self, char, boxes, level=None, extra=''):
        char = self.reload(char)
        query = '&'.join(['class=%s' % char.char_class, 'level=%d' % (level or char.level)]
                         + ['check_%s=on' % box for box in sorted(boxes)]) + extra
        set_current_game_version(char.game_version)
        return self.client.get(_version_path(char.game_version,
                                             '/setuppreview/%d/?%s' % (char.pk, query)))

    def test_a_box_change_previews_the_recompute_and_only_recompute_overwrites(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.hand_edit(char)
                boxes = set(get_char_aspects(self.reload(char))) | {self.focus_box(char)}
                before = self.blobs(char)
                typed = page_state(self.reload(char))['minimums']
                response = self.preview(char, boxes)
                self.assertEqual(200, response.status_code)
                preview = response.json()
                self.assertEqual(before, self.blobs(char))
                self.assertNotEqual(page_state(self.reload(char))['weights'], preview['weights'])
                self.save(char, [], boxes=boxes)
                self.assertEqual(before, self.blobs(char))
                self.save(char, [('reapply', 'reapply')], boxes=boxes)
                char = self.reload(char)
                stored = json.loads(json.dumps(edit_state(char)))
                self.assertEqual((preview['weights'], preview['caps']), (stored['weights'], stored['caps']))
                self.assertEqual(typed, stored['minimums'])

    def test_the_recompute_keeps_the_maximums_and_leaves_the_options_untouched(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.hand_edit(char)
                options = self.reload(char).options
                maximums = self.stored(char)[1][MAXIMUMS_KEY]
                self.save(char, [('reapply', 'reapply')], boxes={'wis'})
                self.assertEqual(options, self.reload(char).options)
                self.assertEqual(maximums, self.stored(char)[1][MAXIMUMS_KEY])

    def test_the_edit_recompute_gives_the_weights_of_the_creation_recompute_and_keeps_the_typed_minimum(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                for priority in ('balanced', 'damage'):
                    self.hand_edit(char)
                    typed = self.stored(char)[1]
                    edit = self.reload(char)
                    creation = self.reload(char)
                    boxes = set(get_char_aspects(edit)) | {'vit'}
                    apply_edit_choices(edit, boxes, priority, recompute=True)
                    apply_setup_choices(creation, boxes, priority, reset=True)
                    self.assertEqual(read_char_blob(creation.stats_weight, None, 'stats_weight'),
                                     read_char_blob(edit.stats_weight, None, 'stats_weight'))
                    self.assertEqual(typed, get_min_stats(edit))

    def test_a_recompute_posting_every_row_the_page_posts_stores_the_shown_values(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.hand_edit(char)
                if damage_row(char):
                    self.weights_page_post(char, [('min_dam', '50')])
                state = page_state(self.reload(char))
                self.save(char, [('reapply', 'reapply'), ('setup_weights', 'weights'),
                                 ('setup_weights', 'minimums')]
                          + page_fields(self.reload(char)) + maximum_fields(state))
                after = page_state(self.reload(char))
                self.assertEqual(state['minimums'], after['minimums'])
                self.assertEqual(state['maximums'], after['maximums'])
                for name, _value in page_fields(self.reload(char)):
                    if name.startswith('weight_'):
                        key = name[len('weight_'):]
                        self.assertEqual(state['weights'][key], after['weights'][key], key)
                if damage_row(char):
                    self.assertEqual(50, get_min_stats_by_key(self.reload(char))['dam'])

    def test_keeping_the_edits_after_a_priority_change_adds_only_the_priority_push(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.hand_edit(char)
                if damage_row(char):
                    self.weights_page_post(char, [('min_dam', '50')])
                char = self.reload(char)
                kept = dict(get_stats_weights(char, persist=False))
                boxes = get_char_aspects(char)
                quiet = sorted(key for key, value in _standard_weights(char, boxes).items()
                               if value == _standard_weights(
                                   char, solved_aspects(boxes, 'damage')).get(key)
                               and key in kept)[0]
                kept[quiet] = 12.25
                char.stats_weight = pickle.dumps(kept)
                char.save()
                minimums = self.blobs(char)[1]
                answer = self.save(char, [('priority', 'damage'), ('keep_choices', '1')])
                self.assertEqual('damage', answer['priority'])
                char = self.reload(char)
                stored = get_stats_weights(char, persist=False)
                self.assertEqual(12.25, stored[quiet])
                self.assertNotEqual(kept, stored)
                self.assertEqual(kept, balanced_weights(char, stored))
                self.assertEqual(('effective_hp', GUARD_DEFAULT_PERCENT), guard_plan(char))
                self.assertEqual(minimums, self.blobs(char)[1])

    def prioritized(self, version, priority):
        char = self.create(version)
        self.save(char, [('priority', priority), ('reapply', 'reapply')])
        self.hand_edit(char)
        char = self.reload(char)
        self.assertEqual(priority, stored_choices(char)[0])
        return char

    def test_keeping_the_edits_from_one_priority_to_another_keeps_the_balanced_base(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.prioritized(version, 'damage')
                before = balanced_weights(char, get_stats_weights(char, persist=False))
                self.save(char, [('priority', 'defense'), ('keep_choices', '1')])
                char = self.reload(char)
                self.assertEqual('defense', stored_choices(char)[0])
                self.assertEqual(before, balanced_weights(char, get_stats_weights(char, persist=False)))

    def test_keeping_the_edits_from_a_priority_to_no_priority_takes_its_push_off(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.prioritized(version, 'damage')
                before = balanced_weights(char, get_stats_weights(char, persist=False))
                self.save(char, [('priority', 'balanced'), ('keep_choices', '1')])
                char = self.reload(char)
                self.assertIsNone(guard_plan(char))
                self.assertEqual(before, get_stats_weights(char, persist=False))

    def test_keeping_the_edits_after_a_mode_change_leaves_the_weights_alone(self):
        char = self.create('dofus3')
        self.hand_edit(char)
        before = self.blobs(char)
        answer = self.save(char, [('play_mode', 'pvm_solo'), ('keep_choices', '1')])
        self.assertEqual('pvm_solo', answer['play_mode'])
        self.assertEqual(before, self.blobs(char))

    def base(self, char):
        char = self.reload(char)
        return balanced_weights(char, get_stats_weights(char, persist=False))

    def test_keeping_the_edits_after_a_mode_change_with_a_priority_keeps_the_balanced_base(self):
        for version in VERSIONS:
            modes = [key for key, _label in option_column_modes(version) if PLAY_MODE_BY_KEY[key].boxes]
            if not modes:
                continue
            with self.subTest(version=version):
                char = self.prioritized(version, 'damage')
                before = self.base(char)
                answer = self.save(char, [('play_mode', modes[0]), ('keep_choices', '1')])
                self.assertEqual(modes[0], answer['play_mode'])
                self.assertEqual('damage', stored_choices(self.reload(char))[0])
                self.assertEqual(before, self.base(char))

    def test_keeping_the_edits_after_an_element_box_change_with_a_priority_keeps_the_balanced_base(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.prioritized(version, 'damage')
                boxes = set(get_char_aspects(self.reload(char)))
                offered = (setup_boxes(version) - set(inert_aspects(version))) & set(ELEMENT_BOXES)
                boxes.add(sorted(offered - boxes)[0])
                before = self.base(char)
                self.save(char, [('keep_choices', '1')], boxes=boxes)
                self.assertEqual(boxes, set(get_char_aspects(self.reload(char))))
                self.assertEqual(before, self.base(char))

    def test_a_weight_lower_than_the_priority_push_survives_an_element_box_change(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.prioritized(version, 'defense')
                boxes = set(get_char_aspects(char))
                plain = _standard_weights(char, boxes)
                pushed = _standard_weights(char, solved_aspects(boxes, 'defense'))
                key = max(PERCENT_RESIST_KEYS, key=lambda name: pushed.get(name, 0) - plain.get(name, 0))
                self.assertGreater(pushed[key] - plain.get(key, 0), 4)
                weights = dict(get_stats_weights(char, persist=False), **{key: 3})
                char.stats_weight = pickle.dumps(weights)
                char.save()
                offered = (setup_boxes(version) - set(inert_aspects(version))) & set(ELEMENT_BOXES)
                self.save(char, [('keep_choices', '1')], boxes=boxes | {sorted(offered - boxes)[0]})
                self.assertEqual(3, self.stored(char)[0][key])

    def test_a_reset_kept_with_a_priority_change_stores_the_posted_weights(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.prioritized(version, 'damage')
                built = self.reload(char)
                defaults = default_build_weights(Char(
                    char_class=built.char_class, level=built.level, game_version=version,
                    aspects=built.aspects, options=pickle.dumps({'priority': 'defense'})))
                posted = [(name, str(defaults.get(name[len('weight_'):], 0)))
                          for name, _value in page_fields(self.reload(char))
                          if name.startswith('weight_')]
                self.save(char, [('priority', 'defense'), ('keep_choices', '1'),
                                 ('setup_weights', 'weights'), ('weights_reset', '1')] + posted)
                stored = self.stored(char)[0]
                for name, value in posted:
                    self.assertEqual(int(value), stored[name[len('weight_'):]], name)

    def test_a_weight_typed_with_a_priority_change_is_stored_as_typed(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.prioritized(version, 'damage')
                key = 'vit'
                before = self.base(char)
                typed = int(page_state(self.reload(char))['weights'][key]) + 7
                self.save(char, [('priority', 'defense'), ('keep_choices', '1'),
                                 ('setup_weights', 'weights'), ('weight_%s' % key, str(typed))])
                self.assertEqual(typed, self.stored(char)[0][key])
                after = self.base(char)
                self.assertEqual({k: v for k, v in before.items() if k != key},
                                 {k: v for k, v in after.items() if k != key})

    def test_a_damage_minimum_typed_on_the_edit_page_is_stored(self):
        versions = [version for version in VERSIONS if damage_row(self.create(version))]
        self.assertTrue(versions)
        for version in versions:
            with self.subTest(version=version):
                char = self.create(version)
                self.save(char, [('setup_weights', 'minimums'), ('min_dam', '50')])
                self.assertEqual(50, get_min_stats_by_key(self.reload(char))['dam'])
                self.save(char, [('setup_weights', 'minimums'), ('min_dam', '')])
                self.assertNotIn('dam', get_min_stats_by_key(self.reload(char)))

    def test_the_preview_route_writes_nothing_and_answers_only_the_owner(self):
        char = self.create('dofus3')
        boxes = set(get_char_aspects(self.reload(char)))
        self.assertEqual(400, self.preview(char, boxes, extra='&level=7').status_code)
        self.assertEqual(400, self.preview(char, boxes, extra='&temporix=on').status_code)
        stranger = User.objects.create_user('edit-weights-stranger', 's@test.local', 'pw-stranger-4')
        self.client.force_login(stranger)
        self.assertEqual(403, self.preview(char, boxes).status_code)

    def test_the_page_says_whether_the_weights_are_the_ones_of_the_preset(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                for door in ('optimize', 'byhand'):
                    char = self.create(version, door=door)
                    path = _version_path(version, '/project/%d/' % char.pk)
                    self.assertIn('data-as-preset',
                                  opening_tag(self.client.get(path).content.decode(), 'setup-preview'))
                    self.hand_edit(char)
                    self.assertNotIn('data-as-preset',
                                     opening_tag(self.client.get(path).content.decode(), 'setup-preview'))

    def test_a_recompute_of_a_build_made_by_hand_leaves_it_without_minimums(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                boxes = set(get_char_aspects(self.reload(char))) | {self.focus_box(char)}
                shown = self.preview(char, boxes).json()
                fields = [('weight_%s' % key, str(value)) for key, value in shown['weights'].items()]
                fields += [('min_%s' % key, '') for key in shown['minimums']] + [('max_posted', '1')]
                self.save(char, [('reapply', 'reapply'), ('setup_weights', 'weights'),
                                 ('setup_weights', 'minimums')] + fields, boxes=boxes)
                after = page_state(self.reload(char))
                self.assertEqual(shown['weights'], after['weights'])
                self.assertEqual({''}, set(after['minimums'].values()))

    def test_the_preview_reads_the_build_temporix_when_the_query_does_not_say(self):
        for version in [version for version in VERSIONS if version_has_temporix(version)]:
            with self.subTest(version=version):
                char = self.create(version)
                self.save(char, [('setup_options', 'temporix'), ('temporix', 'on')])
                char = self.reload(char)
                boxes = set(get_char_aspects(char))
                self.assertEqual(_caps(char), self.preview(char, boxes).json()['caps'])
                self.assertEqual(build_preview_state(char, char.char_class, char.level, boxes),
                                 self.preview(char, boxes).json())


class TheSectionScriptPostsOnlyWhatChangedTests(TestCase):

    ROWS = """
        var baseline = {ap: {weight: '100', min: '11', aggregate: false},
                        vit: {weight: '40', min: '', aggregate: false},
                        res: {weight: '20', min: '', aggregate: true}};
        function copy(rows) { return JSON.parse(JSON.stringify(rows)); }
        var maximums = [{key: 'vit', mode: 'absolute', value: '2000'}];
    """

    def post(self, body):
        return run_script(self, self.ROWS + body)

    def test_an_untouched_section_posts_no_group(self):
        self.assertEqual({'reapply': False, 'groups': [], 'fields': []}, self.post(
            'return setupBlockPost({baseline: baseline, current: copy(baseline),'
            ' maximumsBefore: maximums, maximumsNow: copy(maximums), recompute: false, reset: false});'))

    def test_a_touched_weight_posts_the_weights_group_and_that_field_only(self):
        self.assertEqual({'reapply': False, 'groups': ['weights'], 'fields': [['weight_vit', '45']]},
                         self.post('var now = copy(baseline); now.vit.weight = "45";'
                                   'return setupBlockPost({baseline: baseline, current: now,'
                                   ' maximumsBefore: maximums, maximumsNow: copy(maximums),'
                                   ' recompute: false, reset: false});'))

    def test_a_second_save_posts_the_fields_put_back_while_the_first_waits(self):
        self.assertEqual([['min_ap', '11'], ['weight_vit', '40']], self.post("""
            var now = copy(baseline);
            now.vit.weight = '64';
            now.ap.min = '';
            var env = {baseline: baseline, current: now, maximumsBefore: [], maximumsNow: []};
            env.pending = setupBlockPost(env).fields.map(function(field) { return field[0]; });
            env.current = copy(baseline);
            return setupBlockPost(env).fields;
        """))

    def test_a_changed_maximum_posts_the_minimums_group_with_every_row(self):
        self.assertEqual({'reapply': False, 'groups': ['minimums'],
                          'fields': [['max_posted', '1'], ['max_stat', 'vit'],
                                     ['max_mode', 'truncate'], ['max_value', '2000']]},
                         self.post('var now = copy(maximums); now[0].mode = "truncate";'
                                   'return setupBlockPost({baseline: baseline, current: copy(baseline),'
                                   ' maximumsBefore: maximums, maximumsNow: now,'
                                   ' recompute: false, reset: false});'))

    def test_a_recompute_posts_reapply_and_every_shown_value(self):
        self.assertEqual({'reapply': True, 'groups': ['weights', 'minimums'],
                          'fields': [['weight_ap', '100'], ['min_ap', '11'], ['weight_vit', '40'],
                                     ['min_vit', ''], ['max_posted', '1'], ['max_stat', 'vit'],
                                     ['max_mode', 'absolute'], ['max_value', '2000']]},
                         self.post('return setupBlockPost({baseline: baseline, current: copy(baseline),'
                                   ' maximumsBefore: maximums, maximumsNow: copy(maximums),'
                                   ' recompute: true, reset: false});'))

    BLOCK = """
        function box(value) { return {length: value === undefined ? 0 : 1, val: function() { return value; }}; }
        function row(key, sum, weight, min) {
            return {is: function(selector) { return selector === '[data-sum]' && sum; },
                    find: function(selector) {
                        return selector === '.wm-weight-input' ? box(weight) : box(min); },
                    attr: function() { return key; },
                    hasClass: function() { return false; }};
        }
        function block(rows) {
            return {find: function() { return {not: function() { return {each: function(callback) {
                rows.forEach(function(element) { callback.call(element); }); }}; }}; }};
        }
        $ = function(element) { return element; };
    """

    def test_the_damage_sum_row_gives_its_minimum_and_no_weight(self):
        self.assertEqual({'dam': {'min': '50', 'aggregate': False},
                          'vit': {'weight': '40', 'min': '', 'aggregate': False}}, self.post(
            self.BLOCK + "return setupBlockRows(block([row('dam', true, undefined, '50'),"
                         " row('vit', false, '40', '')]));"))

    def test_a_typed_damage_minimum_posts_the_minimums_group(self):
        self.assertEqual({'reapply': False, 'groups': ['minimums'], 'fields': [['min_dam', '50']]},
                         self.post(self.BLOCK + """
            var before = setupBlockRows(block([row('dam', true, undefined, ''), row('vit', false, '40', '')]));
            var now = setupBlockRows(block([row('dam', true, undefined, '50'), row('vit', false, '40', '')]));
            return setupBlockPost({baseline: before, current: now,
                                   maximumsBefore: [], maximumsNow: [], recompute: false, reset: false});"""))

    def test_a_decimal_maximum_posts_the_whole_number_the_badge_counts(self):
        self.assertEqual([['max_posted', '1'], ['max_stat', 'vit'], ['max_mode', 'absolute'],
                          ['max_value', '2001']],
                         self.post('var now = copy(maximums); now[0].value = "2000.5";'
                                   'return setupBlockPost({baseline: baseline, current: copy(baseline),'
                                   ' maximumsBefore: maximums, maximumsNow: now,'
                                   ' recompute: false, reset: false}).fields;'))

    def test_a_reset_posts_every_weight_and_the_reset_flag(self):
        self.assertEqual({'reapply': False, 'groups': ['weights'],
                          'fields': [['weight_ap', '100'], ['weight_vit', '40'],
                                     ['weights_reset', '1']]},
                         self.post('return setupBlockPost({baseline: baseline, current: copy(baseline),'
                                   ' maximumsBefore: maximums, maximumsNow: copy(maximums),'
                                   ' recompute: false, reset: true});'))

    def test_the_folded_summary_counts_minimums_maximums_and_edited_weights(self):
        weights_script = io.open(WEIGHTS_SCRIPT, encoding='utf-8').read()
        self.assertEqual('1 minimum, 1 maximum, 1 weight edited', self.post(
            weights_script + 'return wmBlockSummary(setupBlockCounts(baseline, maximums, {ap: 100, vit: 30}));'))
        self.assertEqual('', self.post(weights_script + 'return wmBlockSummary(setupBlockCounts('
                                       '{vit: {weight: "30", min: "", aggregate: false}}, [], {vit: 30}));'))

    def test_the_gate_asks_only_for_a_new_preset_that_differs_from_the_shown_values(self):
        self.assertEqual([{'ask': False, 'answered': 'a'}, {'ask': False, 'answered': 'b'},
                          {'ask': True, 'answered': 'a'}],
                         self.post('return [setupEditGateStep("a", "a", false, false),'
                                   ' setupEditGateStep("a", "b", true, false),'
                                   ' setupEditGateStep("a", "c", false, false)];'))

    def test_the_gate_asks_nothing_when_no_value_was_edited(self):
        self.assertEqual({'ask': False, 'answered': 'a'},
                         self.post('return setupEditGateStep("a", "c", false, true);'))

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Weights and Minimums section of the build details page saves only the groups it marks, as /weightsminspost/ saves them, and recomputes only when asked."""
import io
import json
import os
import re

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.char_blobs import read_char_blob
from chardata.min_stats import MAXIMUMS_KEY, get_min_stats
from chardata.models import Char
from chardata.presets import apply_edit_choices, apply_setup_choices
from chardata.setup_preview import build_preview_state
from chardata.smart_build import get_char_aspects
from chardata.stats_weights import get_stats_weights
from chardata.tests_every_preset_keeps_its_weights_and_minimums import VERSIONS, _version_path
from chardata.tests_the_hand_door_saves_no_minimum_as_the_setup_panel_says import one_element_box
from chardata.tests_the_setup_creation_doors_support import door_fields
from chardata.tests_the_setup_preview_matches_the_build_the_door_creates import classes_of
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from chardata.weights_minimums import _caps, edit_sections, page_state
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

    def create(self, version, level=200, char_class=None):
        char_class = char_class or sorted(classes_of(version))[0]
        fields = door_fields('byhand', char_class, level, one_element_box(version))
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
                self.assertEqual(json.loads(json.dumps(dict(page_state(char), caps=_caps(char)))),
                                 json_script(html, 'wm-state'))
                block = html[html.index(opening_tag(html, 'setup-preview')):html.index(opening_tag(html, 'wm-state'))]
                self.assertEqual([], re.findall(r'name="?(?:weight|min|max)_\w+', block))

    def test_the_page_state_carries_the_block_the_discard_restores(self):
        char = self.create('dofus3')
        self.hand_edit(char)
        state = self.save(char, [])
        char = self.reload(char)
        self.assertEqual(json.loads(json.dumps(dict(page_state(char), caps=_caps(char)))),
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
                response = self.preview(char, boxes)
                self.assertEqual(200, response.status_code)
                preview = response.json()
                self.assertEqual(before, self.blobs(char))
                self.assertNotEqual(page_state(self.reload(char))['weights'], preview['weights'])
                self.save(char, [], boxes=boxes)
                self.assertEqual(before, self.blobs(char))
                self.save(char, [('reapply', 'reapply')], boxes=boxes)
                char = self.reload(char)
                self.assertEqual(json.loads(json.dumps(dict(page_state(char), caps=_caps(char)))),
                                 preview)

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

    def test_the_edit_recompute_gives_the_weights_and_minimums_of_the_creation_recompute(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.hand_edit(char)
                for priority in ('balanced', 'damage'):
                    edit = self.reload(char)
                    creation = self.reload(char)
                    boxes = set(get_char_aspects(edit)) | {'vit'}
                    apply_edit_choices(edit, boxes, priority, recompute=True)
                    apply_setup_choices(creation, boxes, priority, reset=True)
                    self.assertEqual(read_char_blob(creation.stats_weight, None, 'stats_weight'),
                                     read_char_blob(edit.stats_weight, None, 'stats_weight'))
                    self.assertEqual(read_char_blob(creation.minimum_stats, None, 'minimum_stats'),
                                     read_char_blob(edit.minimum_stats, None, 'minimum_stats'))

    def test_keeping_the_edits_after_a_priority_change_stores_the_priority_and_the_shown_values(self):
        char = self.create('dofus3')
        self.hand_edit(char)
        char = self.reload(char)
        state = page_state(char)
        shown = [('weight_%s' % key, str(value)) for key, value in sorted(state['weights'].items())]
        shown += [('min_%s' % key, str(value)) for key, value in sorted(state['minimums'].items())]
        maximums = [('max_posted', '1')]
        for entry in state['maximums']:
            maximums += [('max_stat', entry['key']), ('max_mode', entry['mode']),
                         ('max_value', str(entry['value']))]
        answer = self.save(char, [('priority', 'damage'), ('reapply', 'reapply'),
                                  ('setup_weights', 'weights'), ('setup_weights', 'minimums')]
                           + shown + maximums)
        self.assertEqual('damage', answer['priority'])
        after = page_state(self.reload(char))
        self.assertEqual(state['minimums'], after['minimums'])
        self.assertEqual(state['maximums'], after['maximums'])
        for key in [key for section in edit_sections(self.reload(char))
                    for row in section['rows'] if row['weight'] and not row['aggregate']
                    for key in [row['key']]]:
            self.assertEqual(state['weights'][key], after['weights'][key], key)

    def test_the_preview_route_writes_nothing_and_answers_only_the_owner(self):
        char = self.create('dofus3')
        boxes = set(get_char_aspects(self.reload(char)))
        self.assertEqual(400, self.preview(char, boxes, extra='&level=7').status_code)
        self.assertEqual(400, self.preview(char, boxes, extra='&temporix=on').status_code)
        stranger = User.objects.create_user('edit-weights-stranger', 's@test.local', 'pw-stranger-4')
        self.client.force_login(stranger)
        self.assertEqual(403, self.preview(char, boxes).status_code)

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
                         self.post('return [setupEditGateStep("a", "a", false),'
                                   ' setupEditGateStep("a", "b", true),'
                                   ' setupEditGateStep("a", "c", false)];'))

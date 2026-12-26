# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read
from chardata.tests_the_build_details_page_edits_the_weights_and_minimums import _EditWeights
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class PreviewChangesTests(_EditWeights):

    def test_an_old_strength_preview_does_not_replace_intelligence_weights(self):
        char = self.create('dofus3', 100)
        url = '/saveproject/%d/' % char.pk
        query = {'class': char.char_class, 'level': 170, 'check_str': 'on', 'setup_details': ['v1', 'level']}
        self.client.post(url, dict(query, level=100, setup_details=['v1', 'aspects'], reapply='reapply'))
        preview = '/setuppreview/%d/' % char.pk
        stale = self.client.get(preview, query).json()['weights']
        self.client.post(url, dict(query, check_str='off', check_int='on',
                                   setup_details=['v1', 'aspects'], reapply='reapply'))
        fresh = self.client.get(preview, query).json()['weights']
        self.assertNotEqual(stale, fresh)
        automatic, post = run_script(self, """
            var weights = %s;
            var preset = setupStateRows({weights: weights, minimums: {}}, weights);
            var shown = JSON.parse(JSON.stringify(preset));
            var env = {baseline: preset, current: shown, preset: preset, recompute: true,
                       followed: [], maximumsBefore: [], maximumsNow: []};
            var automatic = setupBlockPost(env);
            shown.vit.weight = 37;
            return [automatic, setupBlockPost(env)];
        """ % json.dumps(stale))
        self.assertTrue(automatic['reapply'])
        self.assertEqual([], automatic['fields'])
        saved = self.client.post(url, dict(query, reapply='reapply')).json()
        self.assertEqual(fresh, saved['weights']['weights'])
        self.assertEqual([['weight_vit', '37']], post['fields'])
        saved = self.client.post(url, dict(query, reapply='reapply', setup_weights=post['groups'],
                                           **dict(post['fields']))).json()
        self.assertEqual(37, saved['weights']['weights']['vit'])
        for key in ('int', 'str'):
            self.assertEqual(fresh[key], saved['weights']['weights'][key])

    def test_a_minimum_put_back_after_the_preview_is_still_posted(self):
        fields = run_script(self, """
            var before = {ap: {weight: 0, min: 8}, mp: {weight: 0, min: 4},
                          range: {weight: 0, min: ''}, vit: {weight: 0, min: 90}};
            var moved = setupFollowingMinimums(before, {ap: 10, mp: 5, range: 4}, ['ap', 'mp', 'range']);
            var shown = setupStateRows({weights: {}, minimums: moved}, before);
            ['ap', 'mp', 'range'].forEach(function(key) { shown[key].min = before[key].min; });
            return setupBlockPost({baseline: before, current: shown, followed: [], maximumsBefore: [],
                                   maximumsNow: [], manualMinimums: ['min_ap', 'min_mp', 'min_range']}).fields;
        """)
        self.assertEqual([['min_ap', '8'], ['min_mp', '4'], ['min_range', '']], fields)
        char = self.create('dofus3', level=100, door='optimize')
        response = self.save(char, [('setup_details', 'v1'), ('setup_details', 'level'),
                                    ('setup_weights', 'minimums'), *fields], level=170)
        minimums = response['weights']['minimums']
        self.assertEqual((8, 4, ''), (minimums['ap'], minimums['mp'], minimums['range']))

    def test_a_maximum_added_elsewhere_survives_the_next_save(self):
        char = self.create('dofus3')
        saved = self.save(char, [('setup_weights', 'minimums'), ('max_posted', '1'),
                                 ('max_stat', 'vit'), ('max_value', '800')])['weights']['maximums']
        source = _read('static', 'chardata', 'setup.js')
        start = source.index('window.setupWeightsRestore =')
        restore = source[start:source.index('\n    };', start) + len('\n    };')]
        result = run_script(self, restore + """
            var saved = %s, shown = [], $block = {}, appliedRows = null, manualMinimums = {};
            var sent = {rows: {}, maximums: [], applied: null, minimums: {}};
            var baseline, storedMaximums, storedAsPreset, presetRows = null, recompute, followed = [];
            var $form = {find: () => ({remove() {}})}, $ = {extend: Object.assign};
            var api = {applyState(state) { shown = state.maximums; }};
            function setupBlockRows() { return {}; }
            function setupBlockMaximums() { return shown; }
            function schedule() {}
            window.setupWeightsRestore({weights: {}, minimums: {}, maximums: saved}, true, ['level']);
            var other = [{key: 'ap', value: 11, mode: 'absolute'}];
            return [shown, setupBlockPost({baseline: {}, current: {}, maximumsBefore: storedMaximums,
                                          maximumsNow: shown}).fields, setupRestoreMaximums(saved, [], other)];
        """ % json.dumps(saved))
        self.assertEqual([saved, [], saved + [{'key': 'ap', 'value': 11, 'mode': 'absolute'}]], result)
        updated = self.save(char, [('setup_weights', 'minimums'), ('max_posted', '1'), ('max_changed', 'ap'),
                                   ('max_stat', 'ap'), ('max_value', '11')])
        self.assertEqual({'vit': 800, 'ap': 11},
                         {row['key']: row['value'] for row in updated['weights']['maximums']})

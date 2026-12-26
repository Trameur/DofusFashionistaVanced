from django.test import TestCase

from chardata.tests_the_build_details_page_edits_the_weights_and_minimums import (
    _EditWeights, json_script)
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class AStaleDetailsTabKeepsTheWeightsSavedInAnotherTabTests(_EditWeights):

    def tab(self, char):
        response = self.client.get('/project/%d/' % char.pk)
        self.assertEqual(200, response.status_code)
        state = json_script(response.content.decode('utf-8'), 'wm-state')
        return state.get('weight_snapshot', 'old page')

    def test_a_stale_recompute_saves_the_level_and_the_weight_the_player_typed(self):
        char = self.create('dofus3', 100)
        older = self.tab(char)
        self.assertEqual(older, self.tab(char))
        other_tab = self.save(char, [('setup_details', 'v1'), ('setup_weights', 'weights'),
                                     ('weight_vit', '173')])
        self.assertEqual(173, other_tab['weights']['weights']['vit'])

        saved = self.save(char, [('setup_details', 'v1'), ('setup_details', 'level'),
                                 ('reapply', 'reapply'), ('reapply_if_weights', older),
                                 ('setup_weights', 'weights'), ('weight_wis', '271')],
                          level=180)
        self.assertEqual(180, saved['char_level'])
        self.assertEqual(173, saved['weights']['weights']['vit'])
        self.assertEqual(271, saved['weights']['weights']['wis'])

    def test_two_quick_recomputes_can_both_follow_the_preset(self):
        char = self.create('dofus3', 100)
        snapshot = self.tab(char)
        fields = [('setup_details', 'v1'), ('setup_details', 'level'),
                  ('reapply', 'reapply'), ('reapply_if_weights', snapshot)]
        first = self.save(char, fields, level=150)
        second = self.save(char, fields, level=180)
        char = self.reload(char)
        query = dict(self.identity(char), setup_details=['v1', 'level'])
        preset = self.client.get('/setuppreview/%d/' % char.pk, query).json()
        self.assertEqual(180, second['char_level'])
        self.assertNotEqual(first['weights']['weights'], second['weights']['weights'])
        self.assertEqual(preset['weights'], second['weights']['weights'])

    def test_an_explicit_recompute_can_replace_a_weight_saved_in_another_tab(self):
        char = self.create('dofus3', 100)
        self.tab(char)
        self.save(char, [('setup_details', 'v1'), ('setup_weights', 'weights'),
                         ('weight_vit', '173')])
        saved = self.save(char, [('setup_details', 'v1'), ('setup_details', 'level'),
                                 ('reapply', 'reapply')], level=180)
        self.assertEqual(180, saved['char_level'])
        self.assertNotEqual(173, saved['weights']['weights']['vit'])


class TheDetailsScriptPostsTheWeightsItRecomputedFromTests(TestCase):

    def test_an_automatic_recompute_posts_its_snapshot_and_only_the_typed_weight(self):
        automatic, explicit, queued = run_script(self, """
            var before = {vit: {weight: 1}, wis: {weight: 2}};
            var preset = {vit: {weight: 3}, wis: {weight: 4}};
            var after = {vit: {weight: 3}, wis: {weight: 271}};
            var post = {baseline: before, current: after, preset: preset, recompute: true,
                        followed: [], maximumsBefore: [], maximumsNow: []};
            return [setupBlockPost(Object.assign({}, post, {weightSnapshot: 'shown'})),
                    setupBlockPost(post),
                    setupBlockPost(Object.assign({}, post, {weightSnapshot: 'shown',
                                                          current: preset, pending: ['weight_wis']}))];
        """)
        self.assertTrue(automatic['reapply'])
        self.assertEqual(['weights'], automatic['groups'])
        self.assertEqual([['weight_wis', '271'], ['reapply_if_weights', 'shown']], automatic['fields'])
        self.assertEqual([['weight_wis', '271']], explicit['fields'])
        self.assertEqual([['weight_wis', '4'], ['reapply_if_weights', 'shown']], queued['fields'])

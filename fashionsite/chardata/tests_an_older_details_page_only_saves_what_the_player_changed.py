# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json
import re
from urllib.parse import parse_qs

from django.test import TestCase

from chardata.tests_the_build_details_page_edits_the_locked_items import _Locks
from chardata.tests_the_setup_preview_matches_the_build_the_door_creates import classes_of
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE
from fashionistapulp.structure import get_structure


class TwoDetailsPagesTests(_Locks):

    def tab(self, char):
        html = self.edit_page(char)
        state = json.loads(re.search(r'\bvar\s+initialState\s*=\s*(\{.*?\});', html, re.S).group(1))
        fields = {'project': state['proj_name'], 'charname': state['char_name'],
                  'level': state['char_level'], 'class': state['char_class'],
                  'char_gender': state['gender'], 'priority': state['priority'],
                  'play_mode': state['play_mode'], 'weights_only_choice': '1',
                  'turn_reach': state['turn_reach'], 'aim': state.get('aim', {}).get('target', '')}
        fields.update({'check_' + key: 'on' for key, on in state['char_build_aspects'].items() if on})
        fields.update({key: value for key, value in state['more']['values'].items() if value is not None})
        fields.update(state['base']['values'])
        if not fields['choose_stats']:
            del fields['choose_stats']
        if state['weights_only']:
            fields['weights_only'] = 'on'
        if state['priority'] != 'balanced':
            fields['guard_pct'] = state['guard_pct']
        return fields

    def submit(self, char, tab, *groups, **changes):
        data = dict(tab, setup_details=['v1', *groups], **changes)
        response = self.client.post('/saveproject/%d/' % char.pk, data)
        self.assertEqual(200, response.status_code)
        return response.json()

    def test_a_manual_weight_does_not_lower_the_level_or_unlock_the_new_hat(self):
        char = self.create('dofus3', 100)
        first, old = self.tab(char), self.tab(char)
        self.submit(char, first, 'level', 'project', level=200, project='Copper Cove')
        hats = get_structure('dofus3').get_unique_items_by_type_and_level(SLOT_NAME_TO_TYPE['hat'], 200)
        hat = self.wearable(char, 'hat', skip={item.id for item in hats if item.level != 200})
        self.save(char, [('setup_locks', 'slots'), ('setup_locks_slot', 'hat'), ('lock_hat', hat.id)])
        self.assertEqual(hat.id, self.locks(char)['hat'])

        state = self.submit(char, old, setup_weights='weights', weight_vit='37')
        self.assertEqual(37, state['weights']['weights']['vit'])
        self.assertEqual(('Copper Cove', 200), (state['proj_name'], state['char_level']))
        self.assertEqual(hat.id, self.locks(char)['hat'])
        lowered = self.submit(char, old, 'level', level=90)
        self.assertIsNone(lowered['locks']['pieces']['hat'])

    def test_a_level_preview_and_save_use_the_new_class_and_keep_the_other_tabs_choices(self):
        char = self.create('dofus3', 100)
        old = self.tab(char)
        other = next(key for key in classes_of('dofus3') if key != char.char_class)
        first = {key: value for key, value in old.items() if not key.startswith('check_')}
        first.update({'class': other, 'check_str': 'on', 'priority': 'defense'})
        self.submit(char, first, 'build', 'charname', 'project', 'turn', 'guard_pct', 'weights_only',
                    charname='Brume', project='Iris', gender='1', turn_reach='melee',
                    weights_only='on', guard_pct='15', reapply='reapply')
        query = {key: value for key, value in old.items()
                 if key in ('class', 'priority', 'play_mode') or key.startswith('check_')}
        query.update(level=170, setup_details=['v1', 'level'])
        preview = self.client.get('/setuppreview/%d/' % char.pk, query).json()
        saved = self.submit(char, old, 'level', 'proposed', level=170, project='Old 170', reapply='reapply')
        self.assertEqual((other, 170, 'Brume', 'Iris', 1),
                         tuple(saved[key] for key in ('char_class', 'char_level', 'char_name', 'proj_name', 'gender')))
        self.assertEqual({'str'}, {key for key, on in saved['char_build_aspects'].items() if on})
        self.assertEqual(('defense', 15, True, 'melee'),
                         tuple(saved[key] for key in ('priority', 'guard_pct', 'weights_only', 'turn_reach')))
        self.assertEqual(preview['weights'], saved['weights']['weights'])

    def test_points_do_not_replace_a_new_scroll_or_another_cap(self):
        char = self.create('dofus3')
        old = self.tab(char)
        self.submit(char, old, setup_base_stats=['table', 'point_caps'], setup_base_stats_row='vit',
                    setup_base_field=['scrolled_vit', 'point_cap_agi'], scrolled_vit=35, point_cap_agi=85)
        saved = self.submit(char, old, setup_base_stats=['table', 'point_caps'], setup_base_stats_row='vit',
                            setup_base_field=['points_vit', 'point_cap_vit'], points_vit=17, point_cap_vit=60)
        values = saved['base']['values']
        self.assertEqual((35, 17, '85', '60'),
                         tuple(values[key] for key in ('scrolled_vit', 'points_vit', 'point_cap_agi', 'point_cap_vit')))

    def test_the_same_field_wins_and_the_unmarked_form_still_writes_everything(self):
        char = self.create('dofus3', 100)
        old = self.tab(char)
        self.submit(char, old, 'project', 'level', project='Cloud', level=150)
        saved = self.submit(char, old, 'project', project='Rain')
        self.assertEqual(('Rain', 150), (saved['proj_name'], saved['char_level']))
        legacy = self.client.post('/saveproject/%d/' % char.pk, old).json()
        self.assertEqual((old['project'], 100), (legacy['proj_name'], legacy['char_level']))


class DetailsMarkersTests(TestCase):

    def test_a_second_save_repeats_the_changes_including_a_reverted_value(self):
        first, second, kept, last = run_script(self, """
            var now = {level: 100, project: 'Snow', aim: 'm1', weights_only: true};
            var page = setupDetailTracker(function() { return Object.assign({}, now); });
            now.level = 200;
            now.aim = '';
            var one = page.sending();
            now.level = 100;
            now.weights_only = false;
            var two = page.sending();
            now.project = 'Rain';
            var kept = page.restore(function() {});
            return [one, two, kept, page.sending()];
        """)
        self.assertEqual(['v1', 'level', 'aim'], parse_qs(first)['setup_details'])
        self.assertEqual(['v1', 'level', 'aim', 'weights_only'], parse_qs(second)['setup_details'])
        self.assertEqual(['project'], kept)
        self.assertEqual(['v1', 'project'], parse_qs(last)['setup_details'])

    def test_the_preview_and_post_agree_on_a_changed_build_and_a_proposed_name(self):
        query, post = run_script(self, """
            var criteria = {className: 'Fable', boxes: ['str'], priority: 'balanced', level: '100'};
            var page = setupDetailTracker(function() {
                return Object.assign(setupDetailGroups(criteria), {project: criteria.className + ' 100'});
            });
            criteria.className = 'Ink';
            return [page.query(criteria), page.sending('Ink 100')];
        """)
        self.assertEqual(['v1', 'class'], parse_qs(query)['setup_details'])
        self.assertEqual(['v1', 'class', 'proposed'], parse_qs(post)['setup_details'])

    def test_a_recompute_leaves_untouched_limits_to_the_locked_build(self):
        fields = run_script(self, """
            var before = {vit: {weight: 1, min: 50}, ap: {weight: 2, min: 7}};
            var after = {vit: {weight: 5, min: 50}, ap: {weight: 2, min: 10}};
            return setupBlockPost({baseline: before, current: after, preset: after, recompute: true,
                                   followed: ['ap'], maximumsBefore: [], maximumsNow: []}).fields;
        """)
        self.assertEqual([], fields)

    def test_a_quick_second_save_can_undo_a_change_of_gender(self):
        self.assertEqual(['1', '0'], run_script(self, """
            var shown = '1';
            var sex = sexField(0, {shown: function() { return shown; }, marker: function() {}});
            var first = sex.sending();
            shown = '0';
            return [first, sex.sending()];
        """))

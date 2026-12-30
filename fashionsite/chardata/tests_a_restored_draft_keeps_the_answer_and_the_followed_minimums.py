# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A restored draft does not ask again about edits already kept, and its automatic minimums still follow the choices."""
import re

from django.test import SimpleTestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read
from chardata.tests_a_save_left_without_an_answer_is_corrected_by_the_next_save import run_page
from chardata.tests_the_build_details_draft_session_follows_edits_saves_and_discards import SESSION
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script

REOPEN = """
    function reopen(state, notes) {
        var draft = {boxes: page.boxes, weights: page.weights, minimums: page.minimums,
                     notes: copy(window.setupWeightsDraft.read())};
        handlers = {};
        timers = [];
        question.hidden = true;
        page.open(state);
        page.boxes = draft.boxes;
        happen('form');
        Object.keys(draft.weights).forEach(function(key) {
            if (draft.weights[key] !== page.weights[key]) {
                page.type(key, draft.weights[key]);
            }
            if (draft.minimums[key] !== page.minimums[key]) {
                page.minimums[key] = draft.minimums[key];
                happen('block .wm-min-input', {closest: key});
            }
        });
        if (notes !== false) {
            window.setupWeightsDraft.apply(draft.notes);
        }
    }
"""

HAND_OVER = """
    var env, applied = [];
    var nothing = new Proxy(function() {}, {
        get: function(target, name) {
            return name === 'length' ? 1 : name === Symbol.toPrimitive ? function() { return ''; } : nothing;
        },
        apply: function() { return nothing; }
    });
    $ = Object.assign(function() { return nothing; }, {each: function(list, run) {
        list.forEach(function(entry, i) { run(i, entry); });
    }});
    document.getElementById = function(id) { return id === 'main_form' ? {elements: []} : null; };
    window.location = {hash: ''};
    window.setTimeout = function() {};
    window.setupWeightsDraft = {read: function() { return 'noted'; },
                                apply: function(notes) { applied.push(notes); }};
    setupOpenSession = function() { return null; };
    setupDraftSession = function(given) { env = given; return {}; };
    (function() {PAGE_BLOCK})();
    env.restore([['level', '200', '150']], {fields: [['level', '200', '150']], weights: 'kept'});
    env.restore([], {fields: [['level', '200', '150']], weights: 'partial'});
    return [env.weights(), applied];
"""


class RestoredDraftTests(SimpleTestCase):

    def test_edits_already_kept_are_not_asked_about_again(self):
        first, again, records = run_page(self, REOPEN + """
            page.open(stateOf(['str'], {str: 250}, 'first'));
            page.tick('int');
            await page.wait();
            var first = page.asked();
            page.keep();
            reopen(stateOf(['str'], {str: 250}, 'first'));
            await page.wait();
            return [first, page.asked(), records];
        """)
        self.assertEqual([True, False, 1], [first, again, records])

    def test_a_question_still_open_is_asked_again(self):
        self.assertTrue(run_page(self, REOPEN + """
            page.open(stateOf(['str'], {str: 250}, 'first'));
            page.tick('int');
            await page.wait();
            reopen(stateOf(['str'], {str: 250}, 'first'));
            await page.wait();
            return page.asked();
        """))

    def test_an_edit_made_over_a_recompute_is_saved_as_shown(self):
        asked, shown, sent = run_page(self, REOPEN + """
            page.open(stateOf(['str'], {}, 'first'));
            page.tick('int');
            await page.wait();
            page.type('str', 40);
            reopen(stateOf(['str'], {}, 'first'));
            await page.wait();
            return [page.asked(), page.weights, page.save()];
        """)
        self.assertFalse(asked)
        self.assertEqual({'weight_' + key: value for key, value in shown.items()},
                         {name: value for name, value in sent.items() if name.startswith('weight_')})

    def test_an_untouched_recompute_is_applied_by_the_save_that_follows_the_restore(self):
        direct, restored = run_page(self, REOPEN + """
            page.open(stateOf(['str'], {}, 'first'));
            page.tick('int');
            await page.wait();
            reopen(stateOf(['str'], {}, 'first'));
            await page.wait();
            var restored = page.save();
            page.open(stateOf(['str'], {}, 'first'));
            page.boxes = ['str'];
            page.tick('int');
            await page.wait();
            return [page.save(), restored];
        """)
        self.assertIn('reapply', direct)
        self.assertIn('reapply', restored)

    def test_a_draft_without_its_followed_minimums_is_still_restored(self):
        self.assertFalse(run_page(self, REOPEN + """
            page.open(stateOf(['str'], {}, 'first'));
            window.setupWeightsDraft.apply({answered: true});
            await page.wait();
            return page.asked();
        """))

    def test_a_minimum_the_site_moved_still_follows_the_next_choice(self):
        self.assertEqual(['1200', '1300'], run_page(self, REOPEN + """
            page.open(stateOf(['str'], {}, 'first'));
            page.tick('int');
            await page.wait();
            reopen(stateOf(['str'], {}, 'first'));
            await page.wait();
            var restored = page.minimums.hp;
            page.tick('agi');
            await page.wait();
            return [restored, page.minimums.hp];
        """))

    def test_a_minimum_the_player_confirmed_does_not_follow_after_the_restore(self):
        shown, sent = run_page(self, REOPEN + """
            page.open(stateOf(['str'], {}, 'first'));
            page.minimums.hp = '1100';
            happen('block .wm-min-input', {closest: 'hp'});
            page.tick('int');
            await page.wait();
            reopen(stateOf(['str'], {}, 'first'));
            await page.wait();
            return [page.minimums.hp, page.save()];
        """)
        self.assertEqual(['1100', '1100'], [shown, sent.get('min_hp')])

    def test_the_page_hands_the_notes_over_only_when_every_drafted_field_came_back(self):
        source = _read('static', 'chardata', 'setup.js').replace('\r\n', '\n')
        blocks = re.findall(r"^\$\(document\)\.ready\(function\(\) \{\n(    var \$jumps = .*?)^\}\);", source, re.S | re.M)
        self.assertEqual(1, len(blocks))
        self.assertEqual(['noted', ['kept']], run_script(self, HAND_OVER.replace('PAGE_BLOCK', blocks[0])))

    def test_the_stored_draft_carries_what_the_weights_section_says(self):
        self.assertEqual({'answered': True}, run_script(self, SESSION + """
            var storage = memoryStorage();
            var env = sessionEnv(storage, {level: '200'});
            env.weights = function() { return {answered: true}; };
            var session = setupDraftSession(env);
            session.start();
            env.state.level = '150';
            session.record(true);
            return JSON.parse(storage.getItem('draft')).weights;
        """))

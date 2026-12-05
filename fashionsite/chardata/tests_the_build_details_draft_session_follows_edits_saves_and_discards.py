# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The draft the build details page keeps in the tab follows each edit, comes back after a reload as one value per radio group, and is gone after a save, a discard or a refusal."""
import os
import re
from html.parser import HTMLParser

from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase

from chardata.coaching_view import create_build
from chardata.tests_the_build_details_page_keeps_an_unsaved_draft_and_opens_the_named_section import STORAGE
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from fashionistapulp.structure import set_current_game_version

HERE = os.path.dirname(os.path.abspath(__file__))
RESPONSIVE = os.path.join(HERE, 'static', 'chardata', 'responsive.css')
SETUP_CSS = os.path.join(HERE, 'static', 'chardata', 'setup.css')
SETUP_JS = os.path.join(HERE, 'static', 'chardata', 'setup.js')

SESSION = STORAGE + """
function sessionEnv(storage, state) {
    var env = {storage: storage, key: 'draft', state: state, prompts: [], inPlace: [], dotted: [], restored: []};
    env.snapshot = function() { return JSON.parse(JSON.stringify(env.state)); };
    env.locks = function() { return null; };
    env.forbids = function() { return null; };
    env.dots = function(draft) { env.dotted.push(draft.fields.map(function(entry) { return entry[0]; })); };
    env.question = function(on, inPlace) {
        env.prompts.push(on);
        if (!on) { env.inPlace.push(!!inPlace); }
    };
    env.restore = function(fits, draft) {
        env.restored.push(fits);
        fits.forEach(function(entry) { env.state[entry[0]] = entry[2]; });
    };
    return env;
}
function stored(storage) {
    var draft = storage.getItem('draft');
    return draft === null ? null : JSON.parse(draft).fields;
}
function keepDraft(storage, fields) {
    setupDraftWrite(storage, 'draft', {fields: fields, locks: null, forbids: null});
}
function radios(checked) {
    return ['damage', 'heal', 'defense'].map(function(value) {
        return {type: 'radio', name: 'priority', value: value, checked: value === checked};
    });
}
"""


class ARadioGroupIsOneDraftedValueTests(SimpleTestCase):

    def test_each_radio_group_is_one_field_named_after_the_group_holding_the_checked_value(self):
        result = run_script(self, SESSION + """
var els = radios('heal').concat([
    {type: 'text', id: 'level', name: 'level', value: '200'},
    {type: 'checkbox', name: 'check_str', value: 'on', checked: true},
    {type: 'checkbox', name: 'check_int', value: 'on', checked: false}]);
var map = setupDraftFieldMap(els);
var none = setupDraftFieldMap(radios(null));
return [Object.keys(map).sort(), setupDraftValue(map.priority), setupDraftValue(map.level),
        setupDraftValue(map['check_str=on']), setupDraftValue(map['check_int=on']),
        setupDraftValue(none.priority)];
""")
        self.assertEqual([['check_int=on', 'check_str=on', 'level', 'priority'], 'heal', '200', '1', '0', ''], result)

    def test_restoring_a_group_checks_the_one_option_named_and_nothing_else(self):
        result = run_script(self, SESSION + """
var els = radios('damage');
var entry = setupDraftFieldMap(els).priority;
var fired = [];
function fire(el) { fired.push(el.value); }
var done = setupDraftSet(entry, 'defense', fire);
var unknown = setupDraftSet(entry, 'nothing', fire);
var already = setupDraftSet(setupDraftFieldMap(radios('defense')).priority, 'defense', fire);
return [done, unknown, already, els.map(function(el) { return el.checked; }), fired];
""")
        self.assertEqual([True, False, False, [True, False, True], ['defense']], result)

    def test_a_choice_saved_since_the_draft_was_made_is_not_overwritten_by_a_restore(self):
        result = run_script(self, SESSION + """
var storage = memoryStorage();
var first = sessionEnv(storage, {priority: 'damage'});
var one = setupDraftSession(first);
one.start();
first.state.priority = 'heal';
one.record(true);
var second = sessionEnv(storage, {priority: 'defense'});
var two = setupDraftSession(second);
two.start();
two.answer(true);
return [stored(storage), second.restored, second.state.priority];
""")
        self.assertEqual([None, [[]], 'defense'], result)

    def test_a_choice_still_as_it_was_when_the_draft_began_is_restored(self):
        result = run_script(self, SESSION + """
var storage = memoryStorage();
var first = sessionEnv(storage, {priority: 'damage'});
var one = setupDraftSession(first);
one.start();
first.state.priority = 'heal';
one.record(true);
var second = sessionEnv(storage, {priority: 'damage'});
var two = setupDraftSession(second);
two.start();
two.answer(true);
return [second.state.priority, stored(storage)];
""")
        self.assertEqual(['heal', [['priority', 'damage', 'heal']]], result)


class TheDraftFollowsEditsSavesAndDiscardsTests(SimpleTestCase):

    def test_an_edit_is_kept_and_a_reload_offers_it_back_and_restores_what_still_fits(self):
        result = run_script(self, SESSION + """
var storage = memoryStorage();
var first = sessionEnv(storage, {name: 'a', level: '200'});
var one = setupDraftSession(first);
one.start();
first.state.name = 'b';
first.state.level = '150';
one.record(true);
var second = sessionEnv(storage, {name: 'a', level: '200'});
var two = setupDraftSession(second);
var offered = second.prompts.slice();
two.start();
two.answer(true);
return [offered, second.prompts, second.restored, second.state, stored(storage)];
""")
        both = [['level', '200', '150'], ['name', 'a', 'b']]
        self.assertEqual([[True], [True, False], [both], {'name': 'b', 'level': '150'}, both], result)

    def test_a_fresh_open_has_no_prompt_no_draft_and_no_edited_field_whatever_is_stored(self):
        result = run_script(self, SESSION + """
var storage = memoryStorage();
var env = sessionEnv(storage, {'min_ap': '12', 'min_mp': '6', 'wm-maximums': '[["str","max","300"]]'});
var session = setupDraftSession(env);
session.start();
return [env.prompts, env.dotted, storage.getItem('draft'), session.held()];
""")
        self.assertEqual([[False], [[]], None, None], result)

    def test_declining_the_prompt_removes_the_stored_draft(self):
        result = run_script(self, SESSION + """
var storage = memoryStorage();
keepDraft(storage, [['a', '1', '2']]);
var env = sessionEnv(storage, {a: '1'});
var session = setupDraftSession(env);
session.start();
session.answer(false);
return [env.prompts, env.restored, storage.getItem('draft'), session.held()];
""")
        self.assertEqual([[True, False], [], None, None], result)

    def test_a_save_removes_the_draft_and_hides_the_prompt_the_player_never_answered(self):
        result = run_script(self, SESSION + """
var storage = memoryStorage();
keepDraft(storage, [['a', '1', '2']]);
var env = sessionEnv(storage, {a: '1'});
var session = setupDraftSession(env);
session.start();
var before = [env.prompts.slice(), stored(storage)];
session.settled();
session.rebaseline();
return [before, env.prompts, storage.getItem('draft'), session.held()];
""")
        self.assertEqual([[[True], [['a', '1', '2']]], [True, False], None, None], result)

    def test_a_discard_after_an_edit_removes_the_draft_and_starts_from_the_values_shown(self):
        result = run_script(self, SESSION + """
var storage = memoryStorage();
var env = sessionEnv(storage, {a: '1'});
var session = setupDraftSession(env);
session.start();
env.state.a = '2';
session.record(true);
var kept = stored(storage);
env.state.a = '1';
session.settled();
session.rebaseline();
env.state.a = '3';
session.record(true);
return [kept, stored(storage), env.dotted[env.dotted.length - 1]];
""")
        self.assertEqual([[['a', '1', '2']], [['a', '1', '3']], ['a']], result)

    def test_the_first_edit_while_the_prompt_is_open_replaces_the_older_draft(self):
        result = run_script(self, SESSION + """
var storage = memoryStorage();
keepDraft(storage, [['a', '1', '2']]);
var env = sessionEnv(storage, {a: '1', b: 'x'});
var session = setupDraftSession(env);
session.start();
env.state.b = 'y';
session.record(true);
return [env.prompts, stored(storage), session.held()];
""")
        self.assertEqual([[True, False], [['b', 'x', 'y']], None], result)

    def test_a_record_not_made_by_the_player_leaves_the_older_draft_and_the_prompt(self):
        result = run_script(self, SESSION + """
var storage = memoryStorage();
keepDraft(storage, [['a', '1', '2']]);
var env = sessionEnv(storage, {a: '1', b: 'x'});
var session = setupDraftSession(env);
session.start();
env.state.b = 'y';
session.record(false);
return [env.prompts, stored(storage), session.held() !== null];
""")
        self.assertEqual([[True], [['a', '1', '2']], True], result)

    def test_a_save_answer_before_the_page_is_ready_leaves_the_draft_waiting(self):
        result = run_script(self, SESSION + """
var storage = memoryStorage();
keepDraft(storage, [['a', '1', '2']]);
var env = sessionEnv(storage, {a: '1'});
var session = setupDraftSession(env);
session.settled();
return [env.prompts, stored(storage), session.held() !== null];
""")
        self.assertEqual([[True], [['a', '1', '2']], True], result)

    def test_a_prompt_declined_by_an_edit_or_ended_by_a_save_keeps_its_place_and_one_answered_by_a_button_leaves(self):
        result = run_script(self, SESSION + """
function offered(storage) {
    keepDraft(storage, [['a', '1', '2']]);
    var env = sessionEnv(storage, {a: '1', b: 'x'});
    var session = setupDraftSession(env);
    session.start();
    return [env, session];
}
var edited = offered(memoryStorage());
edited[0].state.b = 'y';
edited[1].record(true);
var saved = offered(memoryStorage());
saved[1].settled();
var restored = offered(memoryStorage());
restored[1].answer(true);
var dropped = offered(memoryStorage());
dropped[1].answer(false);
return [edited[0].inPlace, saved[0].inPlace, restored[0].inPlace, dropped[0].inPlace];
""")
        self.assertEqual([[True], [True], [False], [False]], result)

    def test_each_record_hands_the_edited_fields_to_the_dots_and_nothing_else(self):
        result = run_script(self, SESSION + """
var storage = memoryStorage();
var env = sessionEnv(storage, {a: '1', b: '1'});
var session = setupDraftSession(env);
session.start();
env.state.b = '2';
session.record(true);
env.state.b = '1';
session.record(true);
return env.dotted;
""")
        self.assertEqual([[], ['b'], []], result)


class TheSavedSummaryIsNeverAnEditTests(SimpleTestCase):

    def test_the_weights_summary_badge_is_not_an_edit_unless_it_asks_to_keep_edits(self):
        result = run_script(self, """
return [
    setupBadgeMeansEdit({id: 'setup-preview-badge', hidden: false, text: '12 minimums, 2 maximums', asking: false}),
    setupBadgeMeansEdit({id: 'setup-preview-badge', hidden: false, text: 'Keep your edits?', asking: true}),
    setupBadgeMeansEdit({id: 'setup-more-badge', hidden: false, text: '2 changed', asking: false}),
    setupBadgeMeansEdit({id: 'locks-badge', hidden: true, text: '2 changed', asking: false}),
    setupBadgeMeansEdit({id: 'forbids-badge', hidden: false, text: '', asking: false})];
""")
        self.assertEqual([False, True, True, False, False], result)


class TheDotsReadTheBadgesAndTheEventsTheRightWayTests(SimpleTestCase):

    def test_a_badge_element_is_read_as_its_id_its_hidden_flag_its_trimmed_text_and_whether_it_asks(self):
        result = run_script(self, """
return [
    setupBadgeOf({id: 'setup-preview-badge', hidden: false, textContent: '  3 minimums  ', className: 'setup-badge'}),
    setupBadgeOf({id: 'setup-preview-badge', hidden: true, textContent: 'Keep your edits?', className: 'setup-badge setup-asking'}),
    setupBadgeOf({id: 'x', textContent: null, className: 'not-setup-asking-at-all'})];
""")
        self.assertEqual([
            {'id': 'setup-preview-badge', 'hidden': False, 'text': '3 minimums', 'asking': False},
            {'id': 'setup-preview-badge', 'hidden': True, 'text': 'Keep your edits?', 'asking': True},
            {'id': 'x', 'hidden': False, 'text': '', 'asking': False}], result)

    def test_the_saved_weights_summary_read_from_its_element_gives_no_dot_but_a_changed_options_badge_does(self):
        result = run_script(self, """
function dot(el) { return setupBadgeMeansEdit(setupBadgeOf(el)); }
return [
    dot({id: 'setup-preview-badge', hidden: false, textContent: '12 minimums, 2 maximums', className: 'setup-badge'}),
    dot({id: 'setup-preview-badge', hidden: false, textContent: 'Keep your edits?', className: 'setup-badge setup-asking'}),
    dot({id: 'setup-more-badge', hidden: false, textContent: '2 changed', className: 'setup-badge'}),
    dot({id: 'setup-more-badge', hidden: true, textContent: '2 changed', className: 'setup-badge'})];
""")
        self.assertEqual([False, True, True, False], result)

    def test_an_event_from_the_player_carries_an_original_event_and_one_a_script_triggers_does_not(self):
        result = run_script(self, """
return [setupIsPlayerEvent({type: 'input', originalEvent: {type: 'input'}}),
        setupIsPlayerEvent({type: 'change'}),
        setupIsPlayerEvent(null)];
""")
        self.assertEqual([True, False, False], result)


class _Tree(HTMLParser):

    VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}

    def __init__(self):
        super().__init__()
        self.stack = []
        self.parents = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get('id'):
            self.parents[attrs['id']] = list(self.stack)
        if tag not in self.VOID:
            self.stack.append((tag, attrs.get('id'), attrs.get('class') or ''))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return


class TheDetailsPageKeepsTheSaveBarAndThePromptApartTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('savebar', 'savebar@test.local', 'pw-savebar-42')
        self.client.force_login(self.owner)
        set_current_game_version('dofus3')
        request = RequestFactory().post('/')
        request.user = self.owner
        self.char = create_build(request, 'Iop', 200, {'str'}, 'dofus3')

    def html(self, prefix=''):
        return self.client.get('%s/project/%d/' % (prefix, self.char.id)).content.decode('utf-8')

    def test_the_save_bar_is_a_child_of_the_form_so_it_stays_over_every_section(self):
        tree = _Tree()
        tree.feed(self.html())
        parents = tree.parents['save-mode']
        self.assertEqual(('form', 'main_form'), parents[-1][:2])
        self.assertEqual([], [name for _, _, name in parents if 'setup-zone' in name])

    def test_the_prompt_can_be_declined_with_a_label_the_save_bar_does_not_use(self):
        for prefix, no in (('', 'No'), ('/fr', 'Non')):
            with self.subTest(prefix=prefix):
                html = self.html(prefix)
                decline = re.search(r'id="?setup-draft-drop"?[^>]*>([^<]*)<', html).group(1).strip()
                discard = re.search(r'id="?button-discard-changes"?[^>]*value=\'?"?([^\'">]*)', html).group(1).strip()
                self.assertEqual(no, decline)
                self.assertNotEqual(discard, decline)

    def test_the_unsaved_status_is_outside_the_scrolling_row_of_chips_so_a_phone_always_shows_it(self):
        tree = _Tree()
        tree.feed(self.html())
        self.assertNotIn('setup-jumps', [ident for _, ident, _ in tree.parents['setup-jumps-unsaved']])

    def test_the_unsaved_status_is_a_live_region_rendered_empty_with_its_message_beside_it(self):
        for prefix, message in (('', 'Unsaved changes'), ('/fr', 'Modifications non enregistrées')):
            with self.subTest(prefix=prefix):
                html = self.html(prefix)
                status = re.search(r'<span[^>]*id="?setup-jumps-unsaved"?[^>]*></span>', html).group(0)
                self.assertIn('role=status', status.replace('"', ''))
                self.assertNotIn('hidden', status)
                self.assertIn('data-message="%s"' % message, status)

    def test_the_two_fold_buttons_wrap_together_in_one_group(self):
        html = self.html()
        group = re.search(r'<span class="?setup-jumps-folds"?>(.*?)</span>', html, re.S).group(1)
        self.assertEqual(['setup-open-all', 'setup-close-all'], re.findall(r'id="?(setup-[a-z-]+all)"?', group))


class TheRowUnderTheLeftColumnIsAsTallAsTheSaveBarTests(SimpleTestCase):

    def read(self, path):
        with open(path, encoding='utf-8') as handle:
            return handle.read()

    def test_the_grid_reserves_the_height_the_save_bar_reports_and_only_falls_back_to_a_fixed_height_without_it(self):
        self.assertIn('grid-template-rows: auto 1fr var(--setup-savebar-h, 4.5rem);', self.read(SETUP_CSS))
        script = self.read(SETUP_JS)
        self.assertIn("setProperty('--setup-savebar-h', bar.offsetHeight + 'px')", script)
        self.assertIn("document.getElementById('save-mode')", script)

    def test_a_prompt_that_stays_in_place_is_made_invisible_and_not_removed_from_the_flow(self):
        rule = re.search(r'\.setup-draft\.setup-draft-passed \{([^}]*)\}', self.read(SETUP_CSS)).group(1)
        self.assertIn('visibility: hidden', rule)
        self.assertNotIn('display', rule)


class ThePhoneOverflowClipReachesOnlyTheBuildDetailsPageTests(SimpleTestCase):

    def sheet(self):
        with open(RESPONSIVE, encoding='utf-8') as handle:
            return handle.read()

    def test_the_rule_every_page_shares_still_hides_the_horizontal_overflow_without_clipping(self):
        shared = re.search(r'^\s*html, body \{([^}]*)\}', self.sheet(), re.M).group(1)
        self.assertIn('overflow-x: hidden', shared)
        self.assertNotIn('clip', shared)

    def test_only_a_page_with_the_jump_chips_clips_so_its_save_bar_can_stick(self):
        clipped = re.findall(r'^\s*([^{}\n]*)\{[^}]*overflow-x: clip', self.sheet(), re.M)
        self.assertEqual(['html:has(#setup-jumps), html:has(#setup-jumps) body '], clipped)

    def test_the_comment_on_the_fixed_weights_bar_says_what_is_true_of_the_other_pages(self):
        text = self.sheet()
        self.assertNotIn('overflow-x on body breaks sticky', text)
        self.assertIn('overflow-x hidden on body breaks sticky', text)

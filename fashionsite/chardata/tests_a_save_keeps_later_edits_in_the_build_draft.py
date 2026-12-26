from django.test import TestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read
from chardata.tests_the_build_details_draft_session_follows_edits_saves_and_discards import SESSION
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class DraftDuringSaveTests(TestCase):

    def test_a_later_name_can_be_restored_over_the_acknowledged_name_after_reload(self):
        page = _read('templates', 'chardata', 'projdetails.html')
        callbacks = _function(page, 'saveButtonClicked') + '\n' + _function(page, 'showSavedOptions')
        result = run_script(self, SESSION + callbacks + """
var storage = memoryStorage(), field = 'input-proj-name';
var env = sessionEnv(storage, {'input-proj-name': 'Old', 'input-char-level': '20'});
var session = setupDraftSession(env);
window.setupDraft = {sending: session.sending, snapshot: env.snapshot, restored: session.rebaseline};
var ourProjectName = null;
var detailTracker = setupDetailTracker(function() { return {project: env.state[field]}; });
var $ = function() { return {serialize: function() { return 'project=A'; }}; };
function areAspectsValid() { return true; }
function setChangesPendingStateEngine() {}
function showDetails(saved, kept) {
    if (kept.indexOf('project') < 0) { env.state[field] = saved.proj_name; }
    env.state['input-char-level'] = String(saved.char_level);
}
session.start();
env.state[field] = 'A';
saveButtonClicked();
env.state[field] = 'B';
session.record(true);
session.settled();
showSavedOptions({proj_name: 'A', char_level: 21}, true);
var draft = stored(storage);
var next = sessionEnv(storage, {'input-proj-name': 'A', 'input-char-level': '21'});
var reloaded = setupDraftSession(next);
reloaded.start();
reloaded.answer(true);
return [draft, next.prompts, next.state[field]];
""")
        self.assertEqual([[['input-proj-name', 'A', 'B']], [True, False], 'B'], result)

    def test_the_last_queued_save_uses_the_returned_name_and_keeps_a_reverted_option(self):
        result = run_script(self, SESSION + """
var storage = memoryStorage();
var env = sessionEnv(storage, {'input-proj-name': 'Old', priority: 'first'});
var session = setupDraftSession(env);
session.start();
session.sending();
env.state['input-proj-name'] = ' A ';
env.state.priority = 'second';
session.sending();
env.state['input-proj-name'] = 'B';
env.state.priority = 'first';
session.settled();
session.rebaseline(env.snapshot(), {proj_name: 'A'});
return stored(storage);
""")
        self.assertEqual([['input-proj-name', 'A', 'B'], ['priority', 'second', 'first']], result)

    def test_resetting_the_forbidden_items_takes_the_earlier_removal_out_of_the_draft(self):
        source = _read('static', 'chardata', 'setup.js').replace('\r\n', '\n')
        start = source.index("    byId('forbids-reset-yes').on('click'")
        handler = source[start:source.index('\n    });\n', start) + len('\n    });\n')]
        result = run_script(self, SESSION + """
var storage = memoryStorage(), click, removed = ['7'];
var env = sessionEnv(storage, {});
env.forbids = function() { return {add: [], remove: removed, resourceAdd: [], resourceRemove: []}; };
var session = setupDraftSession(env);
window.setupDraft = {record: function() { session.record(false); }};
window.setupForbidsRestore = function() { removed = []; };
var section = {resetting: function() { return {}; }}, view = {notes: function() {}};
function askReset() {}
function byId() {
    return {0: {getAttribute: function() { return 'reset'; }, focus: function() {}},
            on: function(event, fn) { click = fn; }};
}
var answer = {done: function(fn) { fn({forbids: {}}); return answer; },
              fail: function() { return answer; }, always: function(fn) { fn(); return answer; }};
var $ = {post: function() { return answer; }};
""" + handler + """
session.start();
var before = storage.getItem(env.key) !== null;
click.call({disabled: false}, {preventDefault: function() {}});
return [before, storage.getItem(env.key)];
""")
        self.assertEqual([True, None], result)

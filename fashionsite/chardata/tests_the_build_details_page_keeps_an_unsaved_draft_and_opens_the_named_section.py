# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The build details page names its sections in jump chips, opens the one a link names, keeps unsaved edits in the tab across a reload and forgets them once saved."""
import re

from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase

from chardata import tests_the_setup_page_draws_the_live_weights_panel as live_weights
from chardata.coaching_view import create_build
from chardata.tests_the_build_details_page_edits_the_forbidden_items import CONTROLLER as FORBIDS
from chardata.tests_the_build_details_page_edits_the_locked_items import CONTROLLER as LOCKS
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from fashionistapulp.structure import set_current_game_version

SECTIONS = ('character', 'intent', 'weights', 'options', 'characteristics', 'locks', 'forbids')

STORAGE = """
function memoryStorage() {
    var kept = {};
    return {
        getItem: function(key) { return key in kept ? kept[key] : null; },
        setItem: function(key, value) { kept[key] = String(value); },
        removeItem: function(key) { delete kept[key]; },
        kept: kept
    };
}
"""


class TheHelpersReadTheHashAndTheDraftTests(SimpleTestCase):

    def test_each_old_page_anchor_names_a_section_and_anything_else_names_none(self):
        result = run_script(self, """
return ['#weights', '#minimums', '#options', '#characteristics', '#locks', '#forbids', 'character',
        '#nothing', '', null, '#constructor'].map(setupSectionOf);
""")
        self.assertEqual(['weights', 'minimums', 'options', 'characteristics', 'locks', 'forbids',
                          'character', None, None, None, None], result)

    def test_a_change_lists_its_field_once_with_the_value_before_and_after_in_the_order_made(self):
        result = run_script(self, """
var base = {a: '1', b: '0', c: 'x'};
var first = setupDraftChanges(base, {a: '1', b: '1', c: 'y'}, []);
var again = setupDraftChanges(base, {a: '2', b: '1', c: 'x'}, ['b']);
return [first, again, setupDraftChanges(base, {a: '1', b: '0', c: 'x'}, ['a'])];
""")
        self.assertEqual([[['b', '0', '1'], ['c', 'x', 'y']], [['b', '0', '1'], ['a', '1', '2']], []], result)

    def test_a_draft_replays_only_the_fields_still_at_the_value_it_started_from(self):
        result = run_script(self, """
return setupDraftFits([['a', '1', '2'], ['b', '0', '1'], ['gone', '0', '1']], {a: '1', b: '5'});
""")
        self.assertEqual([['a', '1', '2']], result)

    def test_an_empty_draft_is_removed_and_a_real_one_is_kept_and_read_back(self):
        result = run_script(self, STORAGE + """
var storage = memoryStorage();
var draft = {fields: [['a', '1', '2']], locks: {slots: [], overrides: {}},
             forbids: {add: [], remove: [], resourceAdd: [], resourceRemove: []}};
setupDraftWrite(storage, 'k', draft);
var kept = setupDraftRead(storage, 'k');
setupDraftWrite(storage, 'k', {fields: [], locks: null, forbids: null});
storage.setItem('broken', '{not json');
return [kept, storage.getItem('k'), setupDraftRead(storage, 'broken'), setupDraftRead(null, 'k'),
        setupDraftWrite(null, 'k', draft), setupDraftEmpty({forbids: {resourceRemove: ['1:r']}})];
""")
        self.assertEqual([{'fields': [['a', '1', '2']], 'locks': {'slots': [], 'overrides': {}},
                           'forbids': {'add': [], 'remove': [], 'resourceAdd': [], 'resourceRemove': []}},
                          None, None, None, False, False], result)

    def test_a_tab_without_session_storage_keeps_no_draft_and_raises_nothing(self):
        result = run_script(self, """
var host = {};
Object.defineProperty(host, 'sessionStorage', {get: function() { throw new Error('denied'); }});
return setupOpenSession(host);
""")
        self.assertIsNone(result)


class TheLockDraftRoundTripsTests(SimpleTestCase):

    def test_a_lock_draft_replays_its_pieces_and_overrides_on_a_fresh_section(self):
        result = run_script(self, LOCKS + """
section.pick('amulet', {id: 22, name: 'Amulet'});
section.unlock('ring1');
section.override(11, 118, 55);
var draft = JSON.parse(JSON.stringify(section.draft()));
var fresh = lockSection({slots: data.slots, state: JSON.parse(JSON.stringify(stored))}, fakeView());
fresh.applyDraft(draft);
return [draft, fresh.marked(), fresh.piece('amulet'), fresh.overrideOf(11, 118)];
""")
        draft, marked, amulet, override = result
        self.assertEqual([['amulet', '', {'id': 22, 'name': 'Amulet'}], ['ring1', '990000001', None]],
                         draft['slots'])
        self.assertEqual({'11:118': 55}, draft['overrides'])
        self.assertEqual({'slots': [['amulet', '22'], ['ring1', '']], 'overrides': ['11:118:55']}, marked)
        self.assertEqual({'id': 22, 'name': 'Amulet'}, amulet)
        self.assertEqual(55, override)

    def test_a_slot_saved_elsewhere_since_the_draft_is_left_as_saved(self):
        result = run_script(self, LOCKS + """
section.pick('amulet', {id: 22, name: 'Amulet'});
var draft = JSON.parse(JSON.stringify(section.draft()));
var moved = JSON.parse(JSON.stringify(stored));
moved.pieces.amulet = {id: 33, name: 'Other'};
var fresh = lockSection({slots: data.slots, state: moved}, fakeView());
fresh.applyDraft(draft);
return [fresh.piece('amulet'), fresh.marked().slots];
""")
        self.assertEqual([{'id': 33, 'name': 'Other'}, []], result)


class TheForbidDraftRoundTripsTests(SimpleTestCase):

    def test_a_forbid_draft_replays_its_pieces_and_resources_on_a_fresh_section(self):
        result = run_script(self, FORBIDS + """
section.forbid({id: 22, name: 'Amulet', type: 'Amulet'});
section.unforbid(11);
section.unforbidResource('1:resource');
section.forbidResource({key: '2:resource', name: 'Oak', image_url: null});
var draft = JSON.parse(JSON.stringify(section.draft()));
var fresh = forbidSection({state: JSON.parse(JSON.stringify(stored)), max_resources: 2}, fakeView());
fresh.applyDraft(draft);
return [draft, log.markers, fresh.has(22), fresh.has(11)];
""")
        draft, markers, has_amulet, has_hat = result
        self.assertEqual([{'id': 22, 'name': 'Amulet', 'type': 'Amulet'}], draft['add'])
        self.assertEqual(['11'], draft['remove'])
        self.assertEqual(['1:resource'], draft['resourceRemove'])
        self.assertEqual(['2:resource'], [entry['key'] for entry in draft['resourceAdd']])
        self.assertEqual({'add': ['22'], 'remove': ['11'], 'resourceAdd': ['2:resource'],
                          'resourceRemove': ['1:resource']}, markers)
        self.assertEqual([True, False], [has_amulet, has_hat])

    def test_a_dofus_owned_by_an_options_box_stays_out_of_the_draft(self):
        result = run_script(self, FORBIDS + """
section.unforbid(42);
return section.draft();
""")
        self.assertEqual({'add': [], 'remove': [], 'resourceAdd': [], 'resourceRemove': []}, result)


class TheDetailsPageDrawsTheJumpChipsAndTheSaveBarTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('jumps', 'jumps@test.local', 'pw-jumps-42')
        self.client.force_login(self.owner)

    def build(self, version='dofus3'):
        set_current_game_version(version)
        request = RequestFactory().post('/')
        request.user = self.owner
        return create_build(request, 'Iop', 200, {'str'}, version)

    def test_each_section_has_one_chip_leading_to_its_anchor_in_every_version(self):
        for version, prefix in (('dofus3', ''), ('beta', '/beta'), ('dofus2', '/dofus2'),
                                ('touch', '/touch'), ('retro', '/retro')):
            with self.subTest(version=version):
                char = self.build(version)
                html = self.client.get('%s/project/%d/' % (prefix, char.pk)).content.decode('utf-8')
                nav = re.search(r'<nav[^>]*id="?setup-jumps"?[^>]*>(.*?)</nav>', html, re.S)
                self.assertIsNotNone(nav)
                self.assertEqual(['#' + name for name in SECTIONS], re.findall(r'href="?(#[a-z]+)"?', nav.group(1)))
                self.assertIn('data-char="%d"' % char.pk, nav.group(0))
                for root in ('id="character"', 'id="table-checkboxes"', 'id="setup-preview"', 'id="setup-more"',
                             'id="characteristics"', 'id="locks"', 'id="forbids"'):
                    self.assertIn(root, html)

    def test_every_id_the_draft_script_looks_up_only_here_is_on_the_page_in_every_version(self):
        for version, prefix in (('dofus3', ''), ('beta', '/beta'), ('dofus2', '/dofus2'),
                                ('touch', '/touch'), ('retro', '/retro')):
            with self.subTest(version=version):
                html = self.client.get('%s/project/%d/' % (prefix, self.build(version).pk)).content.decode('utf-8')
                drawn = set(re.findall(r'id="?([\w-]+)', html))
                self.assertEqual([], sorted(set(live_weights.TheFieldsTheScriptReadsAreInTheFormTests.DETAILS_ONLY) - drawn))

    def test_the_save_bar_holds_the_three_buttons_and_the_draft_prompt_starts_hidden(self):
        html = self.client.get('/project/%d/' % self.build().pk).content.decode('utf-8')
        bar = re.search(r'<div[^>]*id="?save-mode"?[^>]*>', html).group(0)
        self.assertIn('setup-savebar', bar)
        for button in ('button-discard-changes', 'button-save', 'button-save-and-tailor'):
            self.assertIn('id="%s"' % button, html)
        prompt = re.search(r'<div[^>]*id="?setup-draft"?[^>]*>', html).group(0)
        self.assertIn('hidden', prompt)

    def test_the_creation_page_has_no_chips_no_draft_and_no_wizard_door(self):
        html = self.client.get('/setup/').content.decode('utf-8')
        self.assertNotIn('id="setup-jumps"', html)
        self.assertNotIn('id="setup-draft"', html)
        self.assertNotIn('name="wizard"', html)
        self.assertNotIn('Continue to Wizard', html)

    def test_the_chips_and_the_prompt_are_translated(self):
        char = self.build()
        html = self.client.get('/fr/project/%d/' % char.pk).content.decode('utf-8')
        for french in ('Objectifs', 'Modifications non enregistrées', 'Restaurer tes modifications non enregistrées ?'):
            self.assertIn(french, html)

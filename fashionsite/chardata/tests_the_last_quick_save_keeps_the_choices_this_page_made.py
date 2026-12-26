# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import json
import re

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read
from chardata.tests_tailor_saves_the_pending_edits_of_the_weights_page_first import _PAGE_STUB
from chardata.tests_the_build_details_page_edits_the_forbidden_items import (
    _Forbids, item_fields, resource_fields)
from chardata.tests_the_build_details_page_edits_the_locked_items import _Locks, slot_fields
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class QuickSaveTests(_Forbids):

    def queued(self, hat, belt, key, fail):
        setup = _read('static', 'chardata', 'setup.js')
        markers = re.findall(r'markers: (function\(now\) \{.*?\n        \}),', setup, re.S)
        self.assertEqual(2, len(markers))
        engine = _read('static', 'chardata', 'stateengine.js')
        save = _function(_read('templates', 'chardata', 'projdetails.html'), 'saveButtonClicked')
        return run_script(self, _PAGE_STUB + engine + save + """
            var [hat, belt, key, fail] = %s;
            var fields = [], requests = [], stub = $, post = $.post;
            var $root = {find: function() { return {remove: function() {}}; }};
            $ = function(selector) {
                if (selector === '#main_form') return {serialize: function() { return new URLSearchParams(fields).toString(); }};
                if (typeof selector !== 'string' || selector[0] !== '<') return stub(selector);
                return {attr: function(pair) {
                    fields.push([pair.name, pair.value]);
                    return {appendTo: function() {}};
                }};
            };
            $.each = function(items, fn) { items.forEach(function(value, i) { fn(i, value); }); };
            $.post = function(request) { requests.push(Array.from(new URLSearchParams(request.data))); return post(request); };
            window.savesStateEngine = savesStateEngine;
            function noop() {}
            var view = {cell: noop, note: noop, notes: noop, badge: noop, markers: noop, pending: noop,
                        draw: noop, total: noop, limit: noop, box: noop, boxed: noop};
            var locks = lockSection({slots: ['hat', 'amulet'], state: {pieces: {hat: {id: hat}}}}, view);
            var bans = forbidSection({state: {items: [], resources: [{key: key}]}, max_resources: 5}, view);
            var writeLocks = %s;
            var writeBans = %s;
            function areAspectsValid() { return true; }
            function setupLocksSending() { locks.sending(); writeLocks(locks.marked()); }
            function setupForbidsSending() { bans.sending(); writeBans(bans.marked()); }
            function send() { fields = []; saveStateEngine('/save/', saveButtonClicked); }
            locks.unlock('hat');
            bans.forbid({id: belt, type: 'Belt'});
            bans.unforbidResource(key);
            send();
            locks.pick('hat', {id: hat});
            bans.unforbid(belt);
            bans.forbidResource({key: key});
            send();
            if (fail) pendingTimeout(); else pendingPost({});
            send();
            pendingPost({});
            pendingPost({});
            return requests;
        """ % (json.dumps([hat, belt, key, fail]), *markers))

    def test_a_reversal_survives_three_saves_and_leaves_another_tabs_edits_alone(self):
        for fail in (False, True):
            with self.subTest(first_failed=fail):
                char = self.create('dofus3')
                hat = _Locks.wearable(self, char, 'hat').id
                amulet = _Locks.wearable(self, char, 'amulet').id
                belt, other = self.pieces(char, 2, 'Belt')
                key, second = self.resources('dofus3', 2)
                self.save(char, slot_fields({'hat': hat}) + resource_fields(add=[key]))
                first, middle, last = self.queued(hat, belt, key, fail)
                self.assertIn(['lock_hat', ''], first)
                self.assertIn(['forbid_add', str(belt)], first)
                self.assertIn(['resource_remove', key], first)
                if not fail:
                    self.save(char, first)
                self.save(char, slot_fields({'amulet': amulet}) + item_fields(add=[other])
                          + resource_fields(add=[second]))
                for fields in (middle, last):
                    self.assertIn(['lock_hat', str(hat)], fields)
                    self.assertIn(['forbid_remove', str(belt)], fields)
                    self.assertIn(['resource_add', key], fields)
                    self.assertNotIn(['setup_locks_slot', 'amulet'], fields)
                    self.save(char, fields)
                locked = _Locks.locks(self, char)
                self.assertEqual((hat, amulet), (locked['hat'], locked['amulet']))
                self.assertNotIn(belt, self.excluded(char))
                self.assertIn(other, self.excluded(char))
                self.assertEqual(sorted([key, second]), self.banned(char))

    def test_a_dofus_box_also_posts_a_reversal_without_marking_other_boxes(self):
        self.assertEqual({'add': [], 'remove': ['blue']}, run_script(self, """
            var saved = {blue: 'on', green: 'on'};
            var keys = Object.keys(saved);
            var first = setupMoreDofusChanges(keys, saved, {blue: null, green: 'on'});
            return setupMoreDofusChanges(keys, saved, saved, new Set(first.add));
        """))

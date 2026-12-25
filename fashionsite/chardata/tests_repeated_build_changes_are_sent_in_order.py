# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Repeated clicks keep the order of the player's saves and create just one copy."""
import re

from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts
from chardata.tests_tailor_saves_the_pending_edits_of_the_weights_page_first import _PAGE_STUB


class BuildWriteTests(SimpleTestCase):

    _node = scripts.FailedChangeTests._node

    def test_saves_wait_for_success_or_failure_and_keep_the_submitted_values(self):
        source = scripts._read('static', 'chardata', 'stateengine.js')
        self.assertEqual([1, 2, ['yes', 'no', 'yes'], ['last'], True], self._node(_PAGE_STUB + source + """
            var sent = [], saved = [], value, post = $.post;
            $.post = function(request) {
                sent.push(request.data);
                return post(request);
            };
            function save(choice) {
                value = choice;
                setChangesPendingStateEngine(true);
                saveStateEngine('/options/', function() { return value; }, function(data) { saved.push(data); });
            }
            save('yes'); save('no'); save('yes');
            var before = sent.length;
            pendingPost('first');
            var after = sent.length;
            pendingTimeout();
            pendingPost('last');
            console.log(JSON.stringify([before, after, sent, saved, !changesPendingStateEngine]));"""))

    def test_a_queued_save_and_tailor_waits_for_its_own_reply_after_a_timeout(self):
        source = scripts._read('static', 'chardata', 'stateengine.js')
        self.assertEqual([1, 2, 0, 1, 1], self._node(_PAGE_STUB + source + """
            setupStateEngine(function() {}, '/options/', {}, null, null);
            setChangesPendingStateEngine(true);
            $('#button-save').trigger('click');
            setChangesPendingStateEngine(true);
            $('#button-save-and-tailor').trigger('click');
            var before = calls.posts.length;
            pendingTimeout();
            var sent = calls.posts.length, early = calls.tailored;
            pendingPost({});
            console.log(JSON.stringify([before, sent, early, calls.tailored, calls.alerts]));"""))

    def test_lock_unlock_and_forbid_wait_for_the_same_slot(self):
        source = scripts._read('templates', 'chardata', 'solution.html')
        start = source.index('function postSlotChange(')
        buttons = source[start:source.index('$.each(itemNames,', start)]
        start = source.index('$.each(itemIsEmptyLocked,')
        buttons += source[start:source.index('$(".solution-weapon-forge-select', start)]
        harness = """
            var itemIsEmptyLocked = {hat: false}, isGuest = false;
            var itemIsLocked = {hat: false}, itemIsForbidden = {hat: false}, itemIds = {hat: 1}, itemNames = {};
            var apiBase = '', clicks = {}, posts = [], waiting = [], next, e = {stopPropagation: function() {}};
            var reject;
            function sayNotSaved() {}
            function updateLockButtonState() {}
            function updateForbidButtonState() {}
            function $() { return {
                find: function(name) { return {click: function(fn) { clicks[name] = fn; },
                    css: function() { return this; }, attr: function() {}, remove: function() {}}; },
                queue: function(fn) {
                    waiting.push(fn);
                    if (waiting.length === 1) run();
                }
            }; }
            function run() { waiting[0](function() { waiting.shift(); if (waiting.length) run(); }); }
            $.each = function(items, fn) { fn('hat'); };
            $.post = function(request) {
                if (!(request.timeout > 0)) throw new Error('Missing slot timeout');
                var data = request.data;
                posts.push('locked' in data ? data.locked : data.forbidden);
                return {fail: function(fn) { reject = fn; return this; }, always: function(fn) { next = fn; }};
            };
        """ + buttons
        self.assertEqual([1, [True, False, True, True, False], False, True, False], self._node(harness + """
            clicks['.solution-item-lock-button'](e);
            clicks['.solution-item-lock-button'](e);
            clicks['.solution-item-forbid-button'](e);
            var first = posts.length;
            next(); next(); next();
            clicks['.solution-item-lock-empty-button'](e);
            clicks['.solution-item-lock-empty-button'](e);
            next(); next();
            console.log(JSON.stringify([first, posts, itemIsLocked.hat, itemIsForbidden.hat, itemIsEmptyLocked.hat]));"""))

        for button in ('lock', 'forbid', 'lock-empty'):
            with self.subTest(button=button):
                self.assertEqual([[True, False], False, False, False], self._node(harness + """
                    var click = clicks['.solution-item-%s-button'];
                    click(e); click(e);
                    reject({status: 503}); next(); next();
                    console.log(JSON.stringify([posts, itemIsLocked.hat, itemIsForbidden.hat, itemIsEmptyLocked.hat]));
                """ % button))

    def test_duplicate_waits_for_reload_and_can_be_retried_after_a_refusal(self):
        source = scripts._read('templates', 'chardata', 'load_projects.html')
        handler = source[source.index('function sayNotSaved('):source.index('function compareProjects(')]
        handler += scripts._function(source, 'updateButtonStates')
        handler = re.sub(r'{%.*?%}', '', handler)
        self.assertEqual([1, True, False, False, 3, 1], self._node("""
            var count = 0, reloads = 0, ok, fail, disabled, location = {reload: function() { reloads++; }};
            function $(selector) {
                return {length: 1, each: function(fn) { fn(); }, val: function() { return '7'; },
                        prop: function(k, v) { if (selector === '#button-duplicate-project') disabled = v; },
                        filter: function() { return this; }, text: function() {}, empty: function() {}};
            }
            $.post = function(url, data, success) {
                count++;
                ok = success;
                return {fail: function(fn) { fail = fn; }};
            };
        """ + handler + """
            duplicateProj(); updateButtonStates(); duplicateProj();
            var sent = count, busy = disabled;
            ok('too_many');
            var refused = disabled;
            duplicateProj(); fail();
            var failed = disabled;
            duplicateProj(); ok('ok'); duplicateProj();
            console.log(JSON.stringify([sent, busy, refused, failed, count, reloads]));"""))

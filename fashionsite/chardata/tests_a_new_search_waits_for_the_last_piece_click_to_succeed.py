# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import TestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class SearchAfterClicksTests(TestCase):

    _node = scripts.FailedChangeTests._node

    def clicks(self, actions):
        page = scripts._read('templates', 'chardata', 'solution.html')
        base = scripts._read('templates', 'chardata', 'base.html')
        run = scripts._function(base, 'loadingAndRun')
        start = page.index('changePiece = function(')
        buttons = page[start:page.index('$.each(itemNames,', start)]
        start = page.index('$(".solution-additions-bar").change', start)
        bars = page[start:page.index('$(".item-external-link").click', start)]
        listeners = '\n'.join(line for line in page.splitlines()
                              if 'document.addEventListener' in line and 'waitForSlotChanges' in line)
        return self._node("""
            var changePiece, location = {reload: function() { events.push('reload'); }};
            var apiBase = '', itemIds = {hat: 21, ring: 22}, itemNames = {};
            var itemIsLocked = {hat: false, ring: false}, itemIsForbidden = {hat: false, ring: false};
            var itemIsEmptyLocked = {}, events = [], clicks = {}, queues = {}, replies = [], capture = {};
            var document = {addEventListener: function(type, fn, early) { if (early) capture[type] = fn; }};
            function updateLockButtonState() {}
            function updateForbidButtonState() {}
            function sayNotSaved() { events.push('error'); }
            function confirmRun() { return true; }
            function loadingAndRunUnchecked() { events.push('loading'); }
            function $(name) {
                if (typeof name !== 'string') return name;
                var slot = name.split('-').pop();
                return {
                    change: function(fn) { clicks.bar = fn; },
                    find: function(selector) { return {
                        remove: function() {},
                        click: function(fn) { clicks[slot + selector] = fn; }
                    }; },
                    queue: function(fn) {
                        var queue = queues[slot] || (queues[slot] = []);
                        function next() { queue.shift(); if (queue.length) queue[0](next); }
                        if (queue.push(fn) === 1) fn(next);
                    }
                };
            }
            $.each = function(items, fn) { Object.keys(items).forEach(function(key) { fn(key, items[key]); }); };
            $.post = function(request) {
                if (!(request.timeout > 0 && request.timeout <= 30000)) throw Error('unbounded write');
                events.push(request.url.split('/')[1]);
                var errors = [], ends = [];
                replies.push(function(failed) {
                    if (failed) errors.forEach(function(fn) { fn({status: 0}); });
                    else if (request.success) request.success();
                    ends.forEach(function(fn) { fn(); });
                });
                return {fail: function(fn) { errors.push(fn); return this; },
                        always: function(fn) { ends.push(fn); return this; }};
            };
            function piece(slot, action) {
                clicks[slot + '.solution-item-' + action + '-button']({stopPropagation: function() {}});
            }
            function launch(type) {
                var stopped = false, prevented = false;
                var target = {tagName: type === 'click' ? 'A' : 'FORM',
                              closest: function() { return this; },
                              click: function() { launch('click'); },
                              requestSubmit: function() { launch('submit'); }};
                if (capture[type]) capture[type]({type: type, target: target,
                    preventDefault: function() { prevented = true; },
                    stopImmediatePropagation: function() { stopped = true; }});
                if (!stopped) {
                    if (type === 'click') loadingAndRun();
                    else loadingAndRunUnchecked();
                }
                if (!prevented) events.push(type);
            }
        """ + run + buttons + listeners + bars + actions + """
            console.log(JSON.stringify(events));
        """)

    def test_tailor_waits_for_both_slots_and_a_later_click_and_runs_once(self):
        self.assertEqual(['setitemlocked', 'setitemlocked', 'setitemforbidden', 'last', 'loading', 'click'],
                         self.clicks("""
            piece('hat', 'lock'); piece('hat', 'forbid');
            launch('click'); launch('click');
            piece('ring', 'lock');
            replies[0](); replies[2]();
            events.push('last');
            replies[1]();
        """))

    def test_a_timeout_cancels_the_search_but_does_not_block_the_next_one(self):
        self.assertEqual(['setitemlocked', 'error', 'setitemforbidden', 'retry', 'loading', 'click'],
                         self.clicks("""
            piece('hat', 'lock'); piece('hat', 'forbid');
            launch('click'); replies[0](true); replies[1]();
            events.push('retry'); launch('click');
        """))

    def test_a_failed_last_click_leaves_the_result_visible(self):
        self.assertEqual(['setitemlocked', 'setitemforbidden', 'error'], self.clicks("""
            piece('hat', 'lock'); piece('hat', 'forbid');
            launch('click'); replies[0](); replies[1](true);
        """))

    def test_a_bar_on_a_piece_also_delays_the_search_form(self):
        self.assertEqual(['setpieceadditions', 'reply', 'loading', 'submit'], self.clicks("""
            var data = {slot: 'hat', item: 21, bar: 'blue'};
            clicks.bar.call({closest: function() { return this; }, prop: function() { return true; },
                data: function(k, v) { if (arguments.length > 1) data[k] = v; return data[k]; }});
            launch('submit'); events.push('reply'); replies[0]();
        """))

    def test_a_piece_reload_yields_to_the_search_and_is_cancelled_on_failure(self):
        actions = """
            piece('hat', 'lock');
            changePiece('/remove/1/', {slot: 'ring'}, sayNotSaved);
            launch('click'); replies[1]();
        """
        self.assertEqual(['setitemlocked', 'remove', 'loading', 'click'], self.clicks(actions + 'replies[0]();'))
        self.assertEqual(['setitemlocked', 'remove', 'error'], self.clicks(actions + 'replies[0](true);'))
        self.assertEqual(['remove', 'reload'], self.clicks("""
            changePiece('/remove/1/', {slot: 'ring'}, sayNotSaved); replies[0]();
        """))

    def test_without_writes_the_browser_continues_in_the_same_event(self):
        self.assertEqual(['loading', 'click', 'now'], self.clicks("launch('click'); events.push('now');"))

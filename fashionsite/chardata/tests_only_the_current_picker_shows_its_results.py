# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Only the current picker can show its results, and a failed monster search can be tried again."""

import re

from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class PickerReplyTests(SimpleTestCase):

    _node = scripts.FailedChangeTests._node

    def test_an_item_chosen_during_a_save_survives_the_reply_but_not_discard_or_removal(self):
        source = scripts._read('static', 'chardata', 'setup.js')
        locks = source[source.index('function lockSlotChanges('):source.index('function forbidChanges(')]
        self.assertEqual([[31, 1], None, None, 47, 53], self._node("""
            var window = {}, saved = {pieces: {hat: null}}, clicks = {}, pending = 0, choose, replies = [];
            var data = {slots: ['hat'], images: {}, state: saved};
            var document = {getElementById: function(id) {
                if (id === 'locks-data') return {textContent: JSON.stringify(data)};
                if (id === 'locks') return {getAttribute: function() {}};
                return id;
            }};
            function $(id) {
                var box = {length: 1, ready: function(fn) { fn(); },
                    on: function(event, fn) { clicks[id] = fn; }, is: function() { return false; },
                    val: function() {}, data: function() {}};
                'find remove text toggle prop attr appendTo hide empty removeData each'.split(' ').forEach(function(key) {
                    box[key] = function() { return box; };
                });
                return box;
            }
            $.each = function(list, fn) { list.forEach(function(value, index) { fn(index, value); }); };
            $.post = function(url, fields, reply) { replies.push(reply); };
            function setupPreviewBadge(count) { return count; }
            function clearSwitchDiv() {}
            function popupSwitch() {}
            function popupDracoruneVariantsOn() { return false; }
            function setChangesPendingStateEngine() { pending++; }
            function populateSwitchDivInitial(slot, level, item, char, query, pick) { choose = pick; }
            function shown() {
                var slots = window.setupLocksDraft.read().slots;
                return slots.length ? slots[0][2].id : null;
            }
        """ + locks + """
            window.setupLocksSending();
            clicks['button-add-hat']({stopPropagation: function() {}});
            choose(31); window.setupLocksRestore(saved, true); replies[0]({id: 31});
            var seen = [[shown(), pending]];
            choose(37); window.setupLocksRestore(saved, false); replies[1]({id: 37});
            seen.push(shown());
            choose(41); clicks['button-remove-hat'](); replies[2]({id: 41});
            seen.push(shown());
            choose(43); choose(47); replies[4]({id: 47}); replies[3]({id: 43});
            seen.push(shown());
            choose(53); window.setupLocksRestore(saved, false, true); replies[5]({id: 53});
            seen.push(shown());
            console.log(JSON.stringify(seen));"""))

    def test_a_closed_swap_or_lock_list_cannot_replace_the_next_slot(self):
        source = scripts._read('static', 'chardata', 'solution_popup.js')
        popup = scripts._function(source, 'popupSwitch') + '\n' + scripts._function(source, 'populateSwitchDiv')
        self.assertEqual(['boots'], self._node(popup + """
            var posts = [], seen = [], apiBase = '', popupInventoryOnly = false, popupSourceFilter = '';
            var box = {style: {display: 'block'}}, document = {getElementById: function() { return box; }};
            function noop() {}
            var window_pos = noop, setPopUpDivSize = noop, blanket_size = noop, setPage = noop;
            var toggle_expand_header = noop, toggle_expand_violate = noop, getStatFiltersPayload = noop;
            var popupDracoruneVariantsOn = noop, popupSetBonusesOn = noop, popupDracoruneLockPicker = noop;
            function toggleDiv(id) { if (id === 'popUpDiv') box.style.display = 'none'; }
            function $(name) { return {click: noop, empty: noop}; }
            $.each = noop;
            $.post = function(url, data, ok) {
                var post = {ok: ok, fail: function(fn) { post.error = fn; }};
                posts.push(post);
                return post;
            };
            function populateItems(items, violations, id, term, slot) { seen.push(slot); }
            function sayListNotLoaded() { seen.push('failed'); }
            populateSwitchDiv('hat', 1, {}, 7);
            popupSwitch(0);
            posts[0].error({});
            populateSwitchDiv('ring', 1, null, 7);
            populateSwitchDiv('boots', 1, {}, 7);
            posts[2].ok({});
            posts[1].ok({});
            console.log(JSON.stringify(seen));"""))

    def test_item_results_stay_until_replaced_or_dismissed(self):
        for name in ('inventory.html', 'forgemagie.html', 'workshop.js', 'wakfu-inventory.js', 'wakfu-setup.js'):
            with self.subTest(picker=name):
                source = scripts._read('templates' if name.endswith('.html') else 'static', 'chardata', name)
                if name == 'workshop.js':
                    source = scripts._function(source, 'wireSearch')
                if name == 'wakfu-setup.js':
                    source = source[source.index("var box = document.getElementById('wk-items')"):]
                variables = re.search(r'var (?:searchTimer|timer) = null;\s*(?:var \w+ = 0;)?', source).group(0)
                input_name = 'searchInput' if name.endswith('.html') else '(?:input|search)'
                field = re.search(r"^( *)%s\.addEventListener\('input', function.*?^\1\}\);" % input_name,
                                  source, re.M | re.S).group(0)
                hide = {'forgemagie.html': 'hideSearchResults', 'wakfu-setup.js': 'close'}.get(name, 'hideResults')
                functions = scripts._function(source, hide)
                if name == 'forgemagie.html':
                    functions += '\n' + scripts._function(source, 'searchItems')
                self.assertEqual([1, 1, 1, 3, None], self._node("""
                    var input = {addEventListener: function(name, fn) { type = fn; }}, type, wait, reply;
                    var searchInput = input, search = input, results = {style: {}}, searchResults = results, found = results;
                    var cfg = {searchUrl: ''}, config = cfg, searchUrl = '', SEARCH_POOL = '', box = {dataset: {}}, searchStatus = {};
                    var document = {getElementById: function() { return {value: 1}; }};
                    function searchingInventory() { return false; }
                    function clearTimeout() {}
                    function setTimeout(fn) { wait = fn; }
                    function fetch() {
                        return {then: function(fn) { reply = fn; return this; }, catch: function() {}};
                    }
                    function show(items) {
                        results.textContent = items[0];
                        results.style.display = 'block';
                        results.hidden = false;
                    }
                    function visible() {
                        return results.hidden || results.style.display === 'none' ? null : results.textContent;
                    }
                    var renderSearchResults = show, renderResults = show;
                """ + variables + '\n' + functions + '\n' + field + """
                    input.value = 'ha'; type(); wait(); reply({items: [1]});
                    input.value = 'hat'; type();
                    var seen = [visible()];
                    wait();
                    var late = reply;
                    input.value = 'boots'; type();
                    seen.push(visible());
                    late({items: [2]});
                    seen.push(visible());
                    wait(); reply({items: [3]});
                    seen.push(visible());
                    input.value = 'ring'; type(); wait();
                    input.value = ''; type(); reply({items: [4]});
                    seen.push(visible());
                    console.log(JSON.stringify(seen));"""))

    def test_monster_results_and_grades_stay_while_the_next_search_waits(self):
        for name in ('compare_target.js', 'spells.html'):
            with self.subTest(picker=name):
                source = scripts._read('templates' if name.endswith('.html') else 'static', 'chardata', name)
                start = source.index("search.on('input'" if name == 'spells.html' else "search.addEventListener('input'")
                field = source[start:source.index('});', start) + 3]
                self.assertEqual([[1, True], [1, True], [3, False], [None, False]], self._node("""
                    var lastQuery = '', searchController, searchRequest, searchTimer, searchStatus = {};
                    var type, wait, reply, shown, grades;
                    function listen(name, fn) { type = fn; }
                    var search = {addEventListener: listen, on: listen, val: function() { return this.value; }};
                    function text(s) { return s; }
                    var panel = {data: text}, status = {text: text};
                    function clearList() { shown = null; }
                    function hide() { grades = false; }
                    var results = {empty: clearList}, gradeBox = {setAttribute: hide, attr: hide};
                    function showResults(items) { shown = items[0]; hide(); }
                    function clearTimeout() {}
                    function setTimeout(fn) { wait = fn; }
                    function ask() {
                        return {abort: function() {}, done: function(fn) { reply = fn; return this; },
                                then: function(fn) { reply = fn; return this; }, fail: function() {}, catch: function() {}};
                    }
                    var $ = {trim: text, getJSON: ask}, fetch = ask;
                """ + scripts._function(source, 'runSearch') + '\n' + field + """
                    search.value = 'go'; type(); wait(); reply({monsters: [1]});
                    grades = true;
                    search.value = 'gob'; type();
                    var seen = [[shown, grades]];
                    wait();
                    var late = reply;
                    search.value = 'piwi'; type(); late({monsters: [2]});
                    seen.push([shown, grades]);
                    wait(); reply({monsters: [3]});
                    seen.push([shown, grades]);
                    grades = true;
                    search.value = ''; type();
                    seen.push([shown, grades]);
                    console.log(JSON.stringify(seen));"""))

    def test_two_clicks_open_one_comparison_popup_for_the_last_item(self):
        source = scripts._read('static', 'chardata', 'compare_sets_popup.js')
        self.assertEqual([['boots'], 'block', 'none'], self._node("""
            var posts = [], shown = [], window = {pageYOffset: 0, innerWidth: 800, innerHeight: 600};
            var nodes = {popUpDiv: {style: {display: 'none'}, getBoundingClientRect: function() {
                return {width: 300, left: 0}; }}, blanket: {style: {display: 'none'}}};
            var document = {body: {parentNode: {clientWidth: 800}}, getElementById: function(id) { return nodes[id]; }};
            function gettext(s) { return s; }
            function $() { return {click: function(fn) { closeButton = fn; }, empty: function() {},
                                   scrollTop: function() { return 0; }}; }
            $.ajaxSetup = $.each = function() {};
            $.post = function(url, data, ok) { posts.push(ok); };
        """ + source + """
            resolveAndAppend = function(container, template, data) { shown.push(data.name); };
            getItemStats(1); getItemStats(2); getItemStats(2);
            posts[2]({or_name: 'boots'}); posts[1]({or_name: 'boots'}); posts[0]({or_name: 'hat'});
            var display = nodes.popUpDiv.style.display;
            getItemStats(3); closeButton(); posts[3]({or_name: 'ring'});
            console.log(JSON.stringify([shown, display, nodes.popUpDiv.style.display]));"""))

    def test_enter_retries_a_failed_monster_search_in_both_pickers(self):
        for source in (scripts._read('static', 'chardata', 'compare_target.js'),
                       scripts._read('templates', 'chardata', 'spells.html')):
            with self.subTest(picker=source[:40]):
                self.assertEqual(2, self._node(scripts._function(source, 'runSearch') + """
                    var lastQuery = '', searchController, searchRequest, searchTimer, searchStatus = {}, count = 0;
                    var search = {value: 'gobball', val: function() { return this.value; }};
                    function text(s) { return s; }
                    var panel = {data: text}, status = {text: text};
                    function ask() {
                        count++;
                        return {abort: function() {}, done: function() { return this; }, then: function() { return this; },
                                fail: function(fn) { reject = fn; }, catch: function(fn) { reject = fn; }};
                    }
                    var $ = {trim: text, getJSON: ask}, fetch = ask, reject;
                    runSearch(); reject({}, 'error'); runSearch(); runSearch();
                    console.log(JSON.stringify(count));"""))

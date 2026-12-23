# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A swap or lock list that does not arrive says so and has a button that asks for it again."""
import json

from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as page_scripts

NOT_LOADED = 'The item list could not be loaded. Try again in a moment.'


class SwapListAskedAgainTests(SimpleTestCase):

    _node = page_scripts.FailedChangeTests._node

    def asked(self, item_names, answer):
        source = page_scripts._read('static', 'chardata', 'solution_popup.js')
        return self._node("""
            var posts = [], shown = [], retry, pageFocusPending = true, apiBase = '', popupInventoryOnly = false,
                popupSourceFilter = '', gettext = function(text) { return text; };
            function getStatFiltersPayload() { return []; }
            function popupDracoruneVariantsOn() { return false; }
            function popupSetBonusesOn() { return false; }
            function popupDracoruneLockPicker() { return false; }
            var $ = function(made) {
                var box = {empty: function() { return box; }, append: function() { return box; },
                           text: function(t) { shown.push(t); return box; },
                           click: function(run) { retry = run; return box; }};
                return box;
            };
            $.post = function(url, data) {
                posts.push([url, data.page, data.search_term]);
                return {fail: function(f) { f(%s); }};
            };
            %s
            %s
            populateSwitchDiv('hat', 3, %s, 7, 'cap');
            var first = [shown.slice(), pageFocusPending, posts.length];
            retry();
            console.log(JSON.stringify([first, posts]));""" % (
                json.dumps(answer), page_scripts._function(source, 'sayListNotLoaded'), page_scripts._function(source, 'populateSwitchDiv'),
                json.dumps(item_names)))

    def test_both_lists_ask_again_for_the_same_page(self):
        for names, url in (({'hat': 'Gobball Headgear'}, '/itemexchange/7/'), (None, '/itemadd/7/')):
            with self.subTest(url=url):
                (shown, focus, count), posts = self.asked(names, {})
                self.assertIn(NOT_LOADED, shown)
                self.assertIn('Try again', shown)
                self.assertEqual((False, 1), (focus, count))
                self.assertEqual([[url, 3, 'cap']] * 2, posts)

    def test_the_reason_of_the_site_is_shown_when_it_gives_one(self):
        (shown, _focus, _count), _posts = self.asked(None, {'responseJSON': {'message': 'Log in again.'}})
        self.assertIn('Log in again.', shown)
        self.assertNotIn(NOT_LOADED, shown)

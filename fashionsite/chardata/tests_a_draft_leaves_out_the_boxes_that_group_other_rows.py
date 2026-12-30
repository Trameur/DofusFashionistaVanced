# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A box that only sums up its member rows is no part of the draft, so a restore cannot empty the members through it."""
from django.test import SimpleTestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class GroupBoxTests(SimpleTestCase):

    def test_the_draft_skips_the_group_box_and_keeps_its_members(self):
        skipped = _function(_read('static', 'chardata', 'setup.js'), 'skipped')
        self.assertEqual([True, False], run_script(self, """
            $ = function(el) {
                return {closest: function(selectors) {
                    return selectors.split(', ').filter(function(selector) { return selector === el.inside; });
                }};
            };
            %s
            return [skipped({id: 'weight_perres', type: 'number', inside: '.wm-aggregate'}),
                    skipped({id: 'weight_airresper', type: 'number', inside: '.wm-member'})];
        """ % skipped))

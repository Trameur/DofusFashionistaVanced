# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A form whose characteristic points go over its level says by how many and is not sent; the values typed stay."""
from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts
from chardata.base_stats_view import MAX_TOTAL_VALUE, POINTS_PER_LEVEL
from chardata.tests_the_build_details_page_edits_the_base_characteristics import KEYS, drive

ONE_EACH = [0, None, 0, 0, 0, 0]
SPAN = """
ids['base-stats-error-msg'] = El({attrs: {'data-over': 'over {points}'},
                                  scrollIntoView: function() { seen.push('scroll'); }});
var seen = [];
function state() {
    fire(level, 'change');
    return [ids['base-stats-error-msg'].text, window.setupBaseOverspent()];
}
"""


def section(edit, level, strength, distribute=False):
    values = {'choose_stats': distribute}
    for key in KEYS:
        values.update({'scrolled_' + key: 0, 'points_' + key: 0, 'point_cap_' + key: ''})
    values['points_str'] = strength
    caps = {key: ONE_EACH for key in KEYS}
    return {'edit': edit, 'level': level, 'char_class': 'Iop', 'summary': '',
            'data': {'values': values, 'caps': {'Iop': caps}, 'default_caps': caps, 'push': False,
                     'scroll_caps': [[1, 100]], 'hundred': 100, 'total': MAX_TOTAL_VALUE,
                     'per_level': POINTS_PER_LEVEL}}


class OverspentPointsTests(SimpleTestCase):
    def test_a_lower_level_blocks_the_details_page_until_the_points_fit(self):
        self.assertEqual(
            [['', False], ['over 95', True], 95, True, ['', False], ['', False]],
            drive(self, section(True, 20, 95), SPAN + """
                var fits = state();
                setLevel(1);
                var over = state(), kept = shown().points_str, open = root.open;
                type('points_str', 0);
                var emptied = state();
                type('points_str', 95);
                setLevel(20);
                return [fits, over, kept, open, emptied, state()];"""))

    def test_points_the_site_distributes_never_block(self):
        self.assertEqual(['', False], drive(self, section(True, 1, 95, distribute=True), SPAN + 'return state();'))

    def test_a_build_stored_over_its_level_is_blocked_only_once_its_points_or_level_change(self):
        self.assertEqual(
            [['over 95', False], ['over 90', True], ['over 95', False], ['over 96', True]],
            drive(self, section(True, 1, 95), SPAN + """
                var before = state();
                setLevel(2);
                var raised = state();
                setLevel(1);
                var back = state();
                type('points_str', 96);
                return [before, raised, back, state()];"""))

    def test_a_saved_level_becomes_the_one_later_edits_are_compared_with(self):
        self.assertEqual([True, False], drive(self, section(True, 1, 95), SPAN + """
            setLevel(2);
            var before = window.setupBaseOverspent();
            window.setupBaseSending();
            window.setupBaseRestore({values: SETUP.data.values, summary: ''}, true);
            return [before, window.setupBaseOverspent()];"""))

    def test_the_creation_form_is_blocked_when_the_player_places_too_many_points(self):
        self.assertEqual([['', False], ['over 95', True]], drive(self, section(False, 1, 95), SPAN + """
            var given = state();
            creationBox.checked = false;
            fire(creationBox, 'change');
            type('points_str', 95);
            return [given, state()];"""))

    def test_points_that_fit_when_placed_before_the_scrolls_never_block(self):
        values = section(False, 31, 100)
        caps = {key: [0, 100, None, 0, 0, 0] for key in KEYS}
        values['data'].update(push=True, caps={'Iop': caps}, default_caps=caps)
        self.assertEqual(['', False], drive(self, values, SPAN + """
            creationBox.checked = false;
            fire(creationBox, 'change');
            type('scrolled_str', 100);
            type('points_str', 100);
            return state();"""))

    def test_the_send_and_save_buttons_stop_on_it(self):
        source = scripts._read('templates', 'chardata', 'projdetails.html')
        stopped = scripts.FailedChangeTests._node(self, """
            var over = true, typed = [];
            function areAspectsValid() { return true; }
            function warnOnceWithoutElement() { return false; }
            function setupBaseOverspent() { return over; }
            var detailTracker = null, ourProjectName = '', window = {};
            function $() { return {serialize: function() { return 'form'; }}; }
        """ + scripts._function(source, 'checkAndSubmit') + scripts._function(source, 'saveButtonClicked') + """
            var held = [checkAndSubmit(), saveButtonClicked()];
            over = false;
            console.log(JSON.stringify([held, [checkAndSubmit(), saveButtonClicked()]]));""")
        self.assertEqual([[False, None], [True, 'form']], stopped)

from django.test import TestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read
from chardata.tests_a_setup_form_with_more_points_than_the_level_gives_is_not_sent import SPAN, section
from chardata.tests_the_build_details_page_edits_the_base_characteristics import drive


class SavedPointsTests(TestCase):
    def test_merged_points_allow_an_unrelated_edit_but_not_an_extra_point(self):
        self.assertEqual([['over 95', False], ['over 96', True]], drive(
            self, section(True, 20, 0), SPAN + """
            type('points_int', 95);
            window.setupBaseSending();
            var merged = Object.assign({}, SETUP.data.values, {points_int: 95, points_str: 95});
            window.setupBaseRestore({values: merged, summary: ''}, true,
                                    {char_class: 'Iop', char_level: 20});
            var saved = state();
            type('points_int', 96);
            return [saved, state()];"""))

    def test_a_pending_edit_is_still_checked_against_the_returned_class_level_and_points(self):
        page = _read('templates', 'chardata', 'projdetails.html')
        self.assertEqual([True, True, True, False], drive(
            self, section(True, 20, 95), SPAN + _function(page, 'showSavedOptions') + """
            var setupBaseRestore = window.setupBaseRestore;
            var detailTracker = {restore: function(apply) { apply(['class', 'level']); return []; }};
            function showDetails() {}
            window.setupBaseSending();
            type('points_int', 2);
            var merged = Object.assign({}, SETUP.data.values, {points_int: 1});
            showSavedOptions({base: {values: merged, summary: ''}, char_class: 'Cra', char_level: 19}, true);
            var pending = window.setupBaseOverspent();
            type('points_int', 1);
            var both = window.setupBaseOverspent();
            setLevel(19);
            var otherClass = window.setupBaseOverspent();
            klass.value = 'Cra';
            return [pending, both, otherClass, window.setupBaseOverspent()];"""))

    def test_half_points_use_the_decimal_mark_of_the_page(self):
        setup = section(True, 2, 0)
        setup['data']['caps']['Iop']['vit'] = [None, 0, 0, 0, 0, 0]
        self.assertEqual([['-0,5', 'over 0,5'], ['-0.5', 'over 0.5']], drive(
            self, setup, SPAN + """
            type('points_vit', 11);
            return ['fr', 'en'].map(function(lang) {
                document.documentElement = {lang: lang};
                var warning = state()[0];
                return [ids.points.text, warning];
            });"""))

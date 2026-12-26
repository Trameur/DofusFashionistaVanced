from django.test import TestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class CreationScrollTests(TestCase):

    def test_only_a_scrolling_change_replaces_manual_values_and_points_stay_put(self):
        source = _read('static', 'chardata', 'setup.js')
        handlers = _function(source, 'creationScroll') + '\n' + _function(source, 'followCreation')
        result = run_script(self, handlers + """
var data = {hundred: 100}, root = {hidden: false}, scrollsTyped = true, kind = 'fully';
var values = baseStatsScrolled({points_str: 17}, 'fully', 101, data.hundred);
values.scrolled_vit = 80;
function cap() { return 101; }
function read() { return values; }
function write(next) { values = next; }
function distributed() { return false; }
function refresh() {}
var $ = function() { return {find: function() { return {val: function() { return kind; }}; }}; };
function change(name) {
    followCreation({target: {name: name}});
    return BASE_STATS.map(function(stat) { return values['scrolled_' + stat]; });
}
var level = change('level'), choice = change('choose_stats');
kind = 'clean';
var clean = change('scrolling');
values.scrolled_vit = 65;
scrollsTyped = true;
kind = 'hundred';
return [level, choice, clean, change('scrolling'), values.points_str];
""")
        typed = [80, 101, 101, 101, 101, 101]
        self.assertEqual([typed, typed, [0] * 6, [100] * 6, 17], result)

from unittest import skipIf

from django.template.loader import render_to_string
from django.test import TestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read


REDRAW = """
var styles = [], classes = [];
function $() {
    return {empty() {}, append() { return this; },
        css(key, value) { if (key === 'color') styles.push(value); },
        addClass(name) { classes.push(name); }};
}
$.each = (rows, visit) => rows.forEach((row, i) => visit(i, row));
function shownRoll(slot, itemId, stat) { return stat.roll; }
eval(process.argv[1]);
rebuildStatsDisplay('hat', 9, [
    {value: 20, roll: 22, name: 'Vitality'},
    {value: 15, roll: 11, name: 'Strength'},
    {value: 0, roll: 3, name: 'Wisdom', isAdded: true},
    {value: -4, roll: -2, name: 'Luck'}
]);
console.log(JSON.stringify([styles, classes]));
"""

INFO = 'var(--fm-info, #4a9fd5)'
WARN = 'var(--fm-warn, #C47A00)'


class ChangedRollColoursTests(TestCase):

    def test_the_first_card_offers_theme_colours_and_keeps_the_older_design_fallbacks(self):
        card = render_to_string('chardata/solution_item.html', {'item': {
            'id': 9, 'slot': 'hat', 'localized_name': 'Glass Hat',
            'stats_lines': [{'formatting': '#b', 'text': '22 Vitality'},
                            {'formatting': '#o', 'text': '11 Strength'}],
        }})
        self.assertRegex(card, r'style="color:' + r'var\(--fm-info, #4a9fd5\);">\s*<span>22 Vitality</span>')
        self.assertRegex(card, r'style="color:' + r'var\(--fm-warn, #C47A00\);">\s*<span>11 Strength</span>')

    @skipIf(NODE is None, 'node is not installed')
    def test_redrawn_rolls_have_the_same_colours_and_maluses_keep_their_class(self):
        page = _read('templates', 'chardata', 'solution.html')
        self.assertEqual([[INFO, WARN, INFO], ['solution-negative-stat-text']],
                         run_node(REDRAW, _function(page, 'rebuildStatsDisplay'), None))

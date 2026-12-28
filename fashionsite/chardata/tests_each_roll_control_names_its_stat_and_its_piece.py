from unittest import skipIf

from django.template import Context, Template
from django.template.loader import render_to_string
from django.test import TestCase
from django.utils.translation import override

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read
from chardata.tests_an_exo_typed_on_a_malus_line_moves_the_total_at_once import HARNESS


ROWS = """
var exoStatIds = {};
var statFilterOptions = [];
function shownRoll(slot, itemId, stat) { return stat.value; }
function malusLimits() { return null; }
return ['ring1', 'ring2'].map(function(slot) {
    var box = $('#stat-lines-' + slot);
    box.attr('data-roll-piece', options[slot]);
    showEditMode(slot, 17, [{stat_id: 1, name: 'Vitality', value: 8},
                            {stat_id: 2, name: 'Strength', value: 6}]);
    return box.children.slice(0, 2).map(function(row) {
        return [row.children.length, row.children[0].attr('aria-label'),
                row.children[1].text(), row.children[3].attr('aria-label')];
    });
});
"""


@skipIf(NODE is None, 'node is not installed')
class NamedRollControlsTests(TestCase):

    def test_two_matching_rings_have_named_spinbuttons_and_resets_for_each_stat(self):
        page = _read('templates', 'chardata', 'solution.html')
        names = {}
        with override('en'):
            for slot, side in (('ring1', 'Left ring'), ('ring2', 'Right ring')):
                names[slot] = 'Glass Ring (%s)' % side
                card = render_to_string('chardata/solution_item.html', {
                    'item': {'slot': slot, 'id': 17, 'localized_name': 'Glass Ring'},
                })
                self.assertIn('data-roll-piece="%s"' % names[slot], card)
            source = Template('{% load i18n %}' + _function(page, 'showEditMode')).render(Context())
        self.assertEqual([
            [[4, 'Vitality - Glass Ring (Left ring)', 'Vitality', 'Reset Vitality - Glass Ring (Left ring)'],
             [4, 'Strength - Glass Ring (Left ring)', 'Strength', 'Reset Strength - Glass Ring (Left ring)']],
            [[4, 'Vitality - Glass Ring (Right ring)', 'Vitality', 'Reset Vitality - Glass Ring (Right ring)'],
             [4, 'Strength - Glass Ring (Right ring)', 'Strength', 'Reset Strength - Glass Ring (Right ring)']],
        ], run_node(HARNESS, source + ROWS, {'options': names}))

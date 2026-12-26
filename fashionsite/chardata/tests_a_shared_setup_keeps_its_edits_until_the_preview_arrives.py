import re

from django.test import TestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read
from chardata.tests_the_setup_script_fills_the_form_from_a_preset_and_the_share_link import run


class SharedSetupTests(TestCase):

    def test_submit_keeps_pending_fields_and_later_edits_win_one_field_at_a_time(self):
        source = _read('static', 'chardata', 'setup.js')
        actions = re.search(r'var actions = setupPanelActions\(gate, \{.*?\n    \}\);', source, re.S).group(0)
        result = run(self, _function(source, 'currentEdits') + """
var state = setupShareParse('#setup=1&game=dofus3&class=Iop&level=200&boxes=str&min_ap=8&weight_ap=4&min_mp=', page);
var pendingEdits = setupSharedEdits(state.touched);
var hasBaseline = false, baseline = {ap: {weight: '2', min: '7'}};
function readFields() { return {ap: {weight: '2', min: '9'}}; }
var gate = setupEditGate({}), fields = [];
var $form = {find: function() { return {remove: function() { fields = []; }}; }};
var $ = function() {
    return {attr: function(pair) {
        return {appendTo: function() { fields.push([pair.name, pair.value]); }};
    }};
};
$.each = function(items, fn) { items.forEach(function(value, i) { fn(i, value); }); };
""" + actions + """
function submit() {
    actions.submit({isDefaultPrevented: function() { return false; }});
    return fields;
}
var early = submit();
hasBaseline = true;
return [early, submit()];
""")
        self.assertEqual([[['weight_ap', '4'], ['min_ap', '8'], ['min_mp', '']],
                          [['weight_ap', '4'], ['min_ap', '9'], ['min_mp', '']]], result)

    def test_inherited_names_cannot_interrupt_the_restore_of_an_ordinary_minimum(self):
        result = run(self, """
var parsed = setupShareParse('#setup=1&game=dofus3&weight_constructor=1&min___proto__=2&min_ap=8', page);
var edits = setupSharedEdits(parsed.touched);
return [Object.getPrototypeOf(edits) === null, edits.constructor.now.weight,
        edits.__proto__.now.min, setupRestoredValues(edits.ap)];
""")
        self.assertEqual([True, 1, 2, {'min': 8}], result)

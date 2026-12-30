# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A restored draft that unticks one of four elements leaves the three others ticked."""
import json

from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts

PAGE = r"""
var ids = ['check_str', 'check_int', 'check_cha', 'check_agi', 'check_omni'];
var boxes = {};
ids.forEach(function(id) { boxes[id] = {id: id, type: 'checkbox', checked: START.indexOf(id) >= 0, handlers: []}; });
var aspectLayout = [[], [], [], []];
function pick(list) {
    return {
        length: list.length,
        add: function(selector) { return pick(list.concat($(selector).list)); },
        list: list,
        change: function(run) { list.forEach(function(box) { box.handlers.push(run); }); return this; },
        prop: function(name, value) {
            if (value === undefined) { return list.length ? list[0].checked : undefined; }
            list.forEach(function(box) { box.checked = value; });
            return this;
        },
        each: function(run) { list.forEach(function(box, i) { run.call(box, i, box); }); return this; },
        filter: function() { return pick(list.filter(function(box) { return box.checked; })); },
        not: function() { return pick(list.filter(function(box) { return !box.checked; })); }
    };
}
function $(target) {
    if (typeof target !== 'string') { return pick(target ? [target] : []); }
    var box = boxes[target.replace('#', '')];
    return pick(box ? [box] : []);
}
$.each = function(list, run) { list.forEach(function(entry, i) { run(i, entry); }); };
function fire(box) { box.handlers.forEach(function(run) { run.call(box); }); }
function click(id) { boxes[id].checked = !boxes[id].checked; fire(boxes[id]); }
function ticked() { return ids.filter(function(id) { return boxes[id].checked; }); }
"""


class RestoredElementsTests(SimpleTestCase):

    _node = scripts.FailedChangeTests._node

    def ticked_after(self, start, body):
        checkboxes = scripts._function(scripts._read('templates', 'chardata', 'projdetails.html'), 'setupCheckboxes')
        setup = scripts._read('static', 'chardata', 'setup.js')
        setter = scripts._function(setup, 'setupDraftSet') + scripts._function(setup, 'setupDraftFill')
        return self._node('var START = %r;' % start + PAGE + checkboxes + setter + """
            function restore(changes) {
                var map = {};
                ids.forEach(function(id) { map[id] = {type: 'checkbox', els: [boxes[id]]}; });
                setupDraftFill(Object.keys(changes).sort().map(function(id) { return [id, '', changes[id]]; }), map, fire);
            }
            setupCheckboxes();
        """ + body + 'console.log(JSON.stringify(ticked()));')

    ALL = ['check_str', 'check_int', 'check_cha', 'check_agi', 'check_omni']

    def test_the_elements_the_draft_did_not_change_stay_ticked(self):
        elements = self.ALL[:-1]
        for cleared in [[element] for element in elements] + [['check_str', 'check_agi'], elements]:
            with self.subTest(cleared=cleared):
                changes = json.dumps(dict.fromkeys([*cleared, 'check_omni'], '0'))
                self.assertEqual([element for element in elements if element not in cleared],
                                 self.ticked_after(self.ALL, 'restore(%s);' % changes))

    def test_a_draft_with_every_element_ticks_them_all(self):
        self.assertEqual(self.ALL, self.ticked_after(['check_str'], """
            restore({check_int: '1', check_cha: '1', check_agi: '1', check_omni: '1'});
        """))

    def test_a_click_on_the_box_of_every_element_still_ticks_and_clears_them(self):
        self.assertEqual([], self.ticked_after(self.ALL, "click('check_omni');"))
        self.assertEqual(self.ALL, self.ticked_after(['check_str'], "click('check_omni');"))

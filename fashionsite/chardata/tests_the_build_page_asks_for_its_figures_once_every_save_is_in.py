# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""After an edit the build page asks for its figures once every save is in, drops the answer to an older edit, and a copy waits for them."""

import re
from unittest import skipIf

from django.template.loader import get_template
from django.test import SimpleTestCase

from chardata.node_for_tests import NODE, run_node

HARNESS = """
var savingOverrides = {}, overridesToSend = {}, edits = 0, apiBase = '/x', asked = [], taken = [], copied = 0;
var itemIds = {hat: 1, ring1: 2};
var window = {}, $ = {ajax: function () {
    var request = {done: [], fail: []}, chain = {
        done: function (run) { request.done.push(run); return chain; },
        fail: function (run) { request.fail.push(run); return chain; }};
    asked.push(request);
    return chain;
}};
function answer(index, sheet, worn) {
    if (!sheet) asked[index].fail.forEach(function (run) { run(); });
    else asked[index].done.forEach(function (run) { run({name: sheet, item_ids: worn || {hat: 1, ring1: 2}}); });
}
function askFigures() {}
function copyBuildText() { copyWaits = false; copied += 1; }
eval(process.argv[1]);
takeSheet = function (sheet) { taken.push(sheet.name); };
eval(JSON.parse(process.argv[2]).steps);
console.log(JSON.stringify({asked: asked.length, taken: taken, copied: copied, waits: sheetAsked}));
"""


@skipIf(NODE is None, 'node is not installed')
class ThePageAsksForItsFiguresTests(SimpleTestCase):

    def seen(self, steps):
        source = get_template('chardata/solution.html').template.source
        block = re.search(r'var sheetAsked = .*?(?=\n\s*function takeCard)', source, re.S).group(0)
        return run_node(HARNESS, block, {'steps': steps})

    def test_the_figures_are_taken(self):
        self.assertEqual({'asked': 1, 'taken': ['a'], 'copied': 0, 'waits': False},
                         self.seen("askSheet(); answer(0, 'a');"))

    def test_a_save_still_on_its_way_asks_nothing(self):
        self.assertEqual(0, self.seen("savingOverrides['1:2'] = true; askSheet();")['asked'])

    def test_an_edit_that_was_not_saved_stays_shown_and_frees_the_copy(self):
        self.assertEqual({'asked': 0, 'taken': [], 'copied': 1, 'waits': False},
                         self.seen("overridesToSend['1:2'] = []; copyWaits = true; askSheet();"))

    def test_the_answer_to_an_older_edit_is_dropped(self):
        self.assertEqual({'asked': 2, 'taken': ['b'], 'copied': 1, 'waits': False}, self.seen(
            "askSheet(); edits++; copyWaits = true; askSheet(); answer(0, 'a'); answer(1, 'b');"))

    def test_the_figures_of_another_set_are_left_to_a_reload(self):
        for worn in ('{hat: 9, ring1: 2}', '{hat: 1}', '{hat: 1, ring1: 2, belt: 3}'):
            with self.subTest(worn=worn):
                self.assertEqual({'asked': 1, 'taken': [], 'copied': 0, 'waits': False},
                                 self.seen("askSheet(); answer(0, 'a', %s);" % worn))

    def test_a_refused_question_frees_the_copy(self):
        self.assertEqual({'asked': 1, 'taken': [], 'copied': 1, 'waits': False},
                         self.seen("askSheet(); copyWaits = true; answer(0, null);"))

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""After an edit the build score and the best turn are faded, then replaced by those of the page answered to the last edit."""

import re
from unittest import skipIf

from django.template.loader import get_template
from django.test import SimpleTestCase

from chardata.node_for_tests import NODE, run_node

HARNESS = """
var savingOverrides = {}, overridesToSend = {}, edits = 0, cardLines = {}, apiBase = '/x', itemIds = {hat: 1};
var asked = [], faded = false, shown = 'old', filled = 0;
var window = {fillHistoryScores: function () { filled += 1; }};
var location = {pathname: '/solution/1/'};
var SCORE = '.fm-sol-num-big';
function fetch(url) {
    var steps = [], chain = {then: function (run) { steps.push(run); return chain; }, catch: function () { return chain; }};
    asked.push(function (text) {
        steps.reduce(function (value, run) { return run(value); }, {text: function () { return text; }});
    });
    return chain;
}
function DOMParser() {}
DOMParser.prototype.parseFromString = function (text) {
    var parts = text.split(' ');
    return {score: parts[0], querySelector: function () {
        return parts[1] ? {dataset: {worn: parts[1]}} : null;
    }};
};
var document = {querySelector: function () { return {dataset: {worn: 'set1'}}; }};
function wrap(value) {
    var box = {length: 1, value: value};
    ['remove', 'append', 'each', 'first', 'children', 'eq', 'prependTo', 'insertBefore', 'appendTo', 'attr'].forEach(
        function (name) { box[name] = function () { return box; }; });
    box.css = function (name, opacity) { faded = !!opacity; return box; };
    box.find = function (selector) { return wrap(selector === SCORE ? value.score : null); };
    box.replaceWith = function (now) { if (value === SCORE) shown = now.value; };
    return box;
}
var $ = wrap;
$.ajax = function () { var chain = {done: function () { return chain; }, fail: function () { return chain; }}; return chain; };
eval(process.argv[1]);
function edit() { edits++; fadeFigures(true); }
eval(JSON.parse(process.argv[2]).steps);
console.log(JSON.stringify({asked: asked.length, shown: shown, faded: faded, filled: filled}));
"""


@skipIf(NODE is None, 'node is not installed')
class TheScoreAndTheBestTurnFollowTests(SimpleTestCase):

    def setUp(self):
        self.source = get_template('chardata/solution.html').template.source

    def seen(self, steps):
        block = re.search(r'function fadeFigures\(.*?(?=\n\s*function takeCard)', self.source, re.S).group(0)
        return run_node(HARNESS, block, {'steps': steps})

    def test_every_edit_fades_them(self):
        body = re.search(r'function saveOverride\(.*?\$\.ajax', self.source, re.S).group(0)
        self.assertIn('fadeFigures(true);', body)

    def test_they_become_those_of_the_page(self):
        self.assertEqual({'asked': 1, 'shown': 'new', 'faded': False, 'filled': 1},
                         self.seen("edit(); askSheet(); asked[0]('new set1');"))

    def test_the_last_edit_wins_whatever_the_order_of_the_answers(self):
        for order in ("asked[0]('first set1'); asked[1]('last set1');", "asked[1]('last set1'); asked[0]('first set1');"):
            with self.subTest(order=order):
                self.assertEqual({'asked': 2, 'shown': 'last', 'faded': False, 'filled': 1},
                                 self.seen('edit(); askSheet(); edit(); askSheet(); ' + order))

    def test_nothing_is_asked_while_a_save_is_on_its_way(self):
        self.assertEqual({'asked': 0, 'shown': 'old', 'faded': True, 'filled': 0},
                         self.seen("edit(); savingOverrides['1:2'] = true; askSheet();"))

    def test_a_refused_edit_asks_for_those_of_the_saved_build(self):
        self.assertEqual({'asked': 1, 'shown': 'saved', 'faded': False, 'filled': 1},
                         self.seen("edit(); overridesToSend['1:2'] = []; askSheet(); asked[0]('saved set1');"))

    def test_a_page_without_them_leaves_the_old_ones_faded(self):
        self.assertEqual({'asked': 1, 'shown': 'old', 'faded': True, 'filled': 0},
                         self.seen("edit(); askSheet(); asked[0]('error');"))

    def test_those_of_another_set_are_not_taken(self):
        self.assertEqual({'asked': 1, 'shown': 'old', 'faded': True, 'filled': 0},
                         self.seen("edit(); askSheet(); asked[0]('new set2');"))

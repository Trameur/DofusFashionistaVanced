# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A piece added to the inventory from the build page carries every roll typed on it, 0 and negative ones too."""

import re
from unittest import skipIf

from django.test import SimpleTestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_an_exo_typed_on_a_malus_line_moves_the_total_at_once import PAGE

HARNESS = """
var given = JSON.parse(process.argv[2]), sent = null, click = null, disabled = false, ended = null;
function El() {}
['append', 'attr', 'val', 'text', 'hide', 'show', 'stop', 'delay', 'fadeOut'].forEach(function (name) {
    El.prototype[name] = function () { return name === 'val' && !arguments.length ? '3' : this; };
});
El.prototype.click = function (run) { click = run; };
El.prototype.prop = function (name, value) { disabled = value; };
function $() { return new El(); }
$.each = function (found, run) { found.forEach(function (x, i) { run(i, x); }); };
$.get = function () {};
$.post = function (url, posted) { sent = posted; return {fail: function () { return {always: function (run) { ended = run; }}; }}; };
new Function('$', 'itemStats', 'statOverrides', 'statIdToKey', 'itemId', 'apiBase', 'statLines', 'sayNotSaved', process.argv[1])(
    $, given.stats, given.overrides, {'1': 'range', '2': 'vit', '3': 'dodge'}, 7, '', new El(), null);
click();
var waiting = disabled;
ended();
console.log(JSON.stringify([JSON.parse(sent.stats), waiting, disabled]));
"""


@skipIf(NODE is None, 'node is not installed')
class ATypedRollReachesTheInventoryTests(SimpleTestCase):

    def sent(self, overrides):
        source = re.sub(r'{%.*?%}', '', PAGE.read_text(encoding='utf-8'))
        block = source[source.index('var invRow = '):source.index('invRow.append(invSelect)')]
        return run_node(HARNESS, block, {'overrides': {'7': overrides}, 'stats': [
            {'stat_id': 1, 'value': -1}, {'stat_id': 2, 'value': 300}, {'stat_id': 3, 'value': -10}]})

    def test_the_button_waits_for_the_answer(self):
        self.assertEqual([True, False], self.sent({})[1:])

    def test_a_zero_and_a_negative_roll_are_sent(self):
        self.assertEqual({'range': 0, 'vit': 300, 'dodge': -7}, self.sent({'1': 0, '3': -7})[0])

    def test_a_malus_nobody_typed_is_left_to_the_piece(self):
        self.assertEqual({'vit': 300}, self.sent({})[0])

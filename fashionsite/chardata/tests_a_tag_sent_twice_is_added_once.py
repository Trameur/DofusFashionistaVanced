# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A tag still being saved is not sent again, and can be sent again once refused."""

from django.test import SimpleTestCase

from chardata.node_for_tests import run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read

HARNESS = """
var apiBase = '', sent = [];
function alert() {}
function $() { return {val: function () { return ''; }}; }
$.ajax = function (request) { sent.push(request); };
eval(process.argv[1]);
addBuildTag('PvM', 'PvM'); addBuildTag('pvm', 'pvm'); addBuildTag('Solo', 'Solo');
var counts = [sent.length];
sent[0].error({}); addBuildTag('PvM', 'PvM'); counts.push(sent.length);
sent[2].success({}); addBuildTag('PvM', 'PvM'); counts.push(sent.length);
console.log(JSON.stringify(counts));
"""


class TagSentTwiceTests(SimpleTestCase):

    def test_the_second_press_waits_for_the_first_answer(self):
        self.assertEqual([2, 3, 4], run_node(HARNESS, _function(_read('templates', 'chardata', 'solution.html'), 'addBuildTag'), None))

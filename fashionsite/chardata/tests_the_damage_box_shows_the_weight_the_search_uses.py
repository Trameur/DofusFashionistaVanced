# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Damage box shows the stored weight until an elemental damage weight changes, then their sum."""

import io
import os
import re

from django.test import SimpleTestCase, TestCase

from chardata.models import Char
from chardata.node_for_tests import run_node
from chardata.presets import default_build_weights
from chardata.weights_minimums import block_context

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'chardata', 'weights_minimums.js')
HARNESS = r"""
var asked = JSON.parse(process.argv[2]), base = asked.base, boxes = asked.boxes;
function boxOf(key) {
    return {length: key in boxes ? 1 : 0, val: function(value) {
        if (value === undefined) { return boxes[key]; }
        boxes[key] = value;
    }};
}
function $(what) {
    if (what === '.wm-aggregate') { return {each: function() {}}; }
    if (what === '.wm-row[data-sum]') { return {each: function(done) { done.call('row'); }}; }
    return {attr: function(name) { return name === 'data-sum' ? 'earthdam firedam neutdam' : 'dam'; }};
}
$.each = function(list, done) { list.forEach(function(one, i) { done(i, one); }); };
eval(process.argv[1]);
refreshAggregates();
console.log(JSON.stringify(boxes.dam));
"""


def shown(base, **boxes):
    source = io.open(SCRIPT, encoding='utf-8').read()
    function = re.search(r'\n    function refreshAggregates\(.*?\n    \}\n', source, re.S).group(0)
    return run_node(HARNESS, function, {'base': base, 'boxes': dict({'dam': ''}, **boxes)})


class TheDamageBoxTests(SimpleTestCase):
    BASE = {'dam': 90, 'earthdam': 40, 'firedam': 10, 'neutdam': 7}

    def test_untouched_elements_show_the_stored_weight(self):
        self.assertEqual(90, shown(self.BASE, earthdam='40', firedam='10', neutdam='7'))

    def test_an_element_the_page_does_not_offer_is_untouched(self):
        self.assertEqual(90, shown(self.BASE, earthdam='40', firedam='10'))

    def test_an_edited_element_shows_the_sum(self):
        self.assertEqual(67, shown(self.BASE, earthdam='50', firedam='10', neutdam='7'))

    def test_a_weight_that_was_never_stored_shows_the_sum(self):
        self.assertEqual(50, shown({'earthdam': 40, 'firedam': 10}, earthdam='40', firedam='10'))


class TheResetTests(TestCase):

    def test_the_default_values_carry_the_damage_weight(self):
        char = Char.objects.create(
            name='p', char_name='c', char_class='Iop', char_build='str', level=200, minimum_stats=b'',
            minimum_crits=b'', stats_weight=b'', options=b'', inclusions=b'', exclusions=b'',
            game_version='dofus3', link_shared=False)
        self.assertAlmostEqual(default_build_weights(char)['dam'],
                               block_context(char)['wm_defaults']['dam'], delta=0.51)

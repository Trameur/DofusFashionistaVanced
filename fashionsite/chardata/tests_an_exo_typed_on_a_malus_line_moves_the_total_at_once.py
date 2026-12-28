# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An exo typed on a malus line of the result page moves the total at once, within the limits of its field."""

import re
from pathlib import Path
from unittest import skipIf

from django.test import SimpleTestCase

from chardata.node_for_tests import NODE, run_node

PAGE = Path(__file__).parent / 'templates' / 'chardata' / 'solution.html'
HAT, CLOAK, AMULET = 1, 2, 3
RANGE = 19

HARNESS = """
var options = JSON.parse(process.argv[2]);
var boxes = {};
function El() { this.attrs = {}; this.handlers = {}; this.children = []; this.value = ''; this.length = 1; }
El.prototype = {
    attr: function (k, v) { if (v === undefined) return this.attrs[k]; this.attrs[k] = v; return this; },
    val: function (v) { if (v === undefined) return String(this.value); this.value = v; return this; },
    text: function (v) { if (v === undefined) return this.words; this.words = v; return this; },
    append: function (x) { this.children.push(x); if (x instanceof El) x.parent = this; else this.words = x; return this; },
    empty: function () { this.children = []; return this; },
    on: function (name, run) { this.handlers[name] = run; return this; },
    click: function (run) { this.handlers.click = run; return this; },
    closest: function () { return this.parent; },
    find: function (what) { return what === 'input' ? this.input() : new El(); },
    input: function () { return this.children.filter(function (x) { return x.handlers && x.handlers.change; })[0]; },
    siblings: function () { return new El(); }
};
['css', 'addClass', 'removeAttr', 'hide', 'show', 'stop', 'delay', 'fadeOut', 'prop'].forEach(function (name) {
    El.prototype[name] = function () { return this; };
});
function $(what) {
    if (what instanceof El) return what;
    if (what[0] === '#') return boxes[what] = boxes[what] || new El();
    return new El();
}
$.each = function (found, run) {
    if (Array.isArray(found)) found.every(function (x, i) { return run(i, x) !== false; });
    else Object.keys(found).every(function (k) { return run(k, found[k]) !== false; });
};
$.get = $.post = function () {};
var saved = [];
var run = new Function('options', 'baseOptions', 'PIECE_EXOS', 'EXO_PER_ITEM', 'EXO_POINTS', 'itemIds',
    'statOverrides', 'statFilterOptions', 'STAT_CAPS', 'stats_gear', 'stats_total', '$', 'El', 'boxes', 'saved', 'steps', 'pieces', 'forged',
    process.argv[1]);
console.log(JSON.stringify(run(options.options, options.options, options.piece_exos, options.per_item,
    options.exo_points, options.item_ids, options.overrides,
    [{id: 19, key: 'range'}, {id: 20, key: 'ap'}, {id: 21, key: 'mp'}],
    options.caps, {range: options.total}, {range: options.total}, $, El, boxes, saved, options.steps, options.pieces, options.forged)));
"""

DRIVER = """
    var MAX_STAT_VALUE = 99999, apiBase = '';
    function rollRefused() { return false; }
    function saveOverride(posted) { saved.push(posted.value); }
    function update_stats() {}
    function applyBuffsToStats(stats) { return stats; }
    var currentTotals, equipOnly = false;
    %(shown)s
    function total() {
        %(sheet)s
        return new_stats.range;
    }
    %(cards)s
    function stat(slot) { return {stat_id: 19, value: pieces[slot], name: 'Range', name_one: 'Range'}; }
    forged.forEach(function (id) {
        trueExoOverrides[id] = {'19': true};
        exoBaselineByItem[id] = exoCountsOf(String(id));
    });
    var seen = [total()];
    steps.forEach(function (step) {
        var slot = step[0], itemId = itemIds[slot], box = $('#stat-lines-' + slot);
        showEditMode(slot, itemId, [stat(slot)]);
        var row = box.children[0], input = row.input(), before = input.val();
        if (step[1] === null) row.children[row.children.length - 1].handlers.click.call(row.children[row.children.length - 1]);
        else { input.val(step[1]); input.handlers.change.call(input); }
        rebuildStatsDisplay(slot, itemId, [stat(slot)]);
        seen.push({before: before, min: input.attrs.min, max: input.attrs.max, field: input.val(),
                   card: box.children[0].words, total: total()});
    });
    return {seen: seen, saved: saved};
"""


def script():
    source = re.sub(r'{%.*?%}', '', PAGE.read_text(encoding='utf-8'))
    sheet = source[source.index('var exoOverride = countOverrideExo();'):source.index('$.each(new_stats,')]
    cards = source[source.index('var exoStatIds = {};'):source.index('var invRow = ')] + '}'
    shown = source[source.index('function shownStats('):source.index('function update_stats()')]
    return DRIVER % {'sheet': sheet, 'cards': cards, 'shown': shown}


def exos(points=0, holder=None, placed=False, typed=None):
    return {'points': {'ap': 0, 'mp': 0, 'range': points}, 'holders': {'range': holder} if holder else {},
            'placed': ['range'] if placed else [], 'on_pieces': placed, 'typed': typed or {}}


@skipIf(NODE is None, 'node is not installed')
class ATypedExoOnAMalusMovesTheTotalAtOnceTests(SimpleTestCase):

    def typed(self, steps, total, piece_exos, overrides=None, pieces=None, **more):
        return run_node(HARNESS, script(), dict({
            'options': {}, 'caps': {}, 'piece_exos': piece_exos, 'per_item': False, 'exo_points': None,
            'item_ids': {'hat': HAT, 'cloak': CLOAK, 'amulet': AMULET}, 'overrides': overrides or {},
            'pieces': pieces or {'hat': -3, 'cloak': -1}, 'total': total, 'steps': steps, 'forged': []}, **more))

    def test_the_total_follows_both_ways(self):
        found = self.typed([['hat', '-2'], ['hat', '-3'], ['hat', '-2'], ['hat', None]], 1, exos())
        self.assertEqual([1, 2, 1, 2, 1], [found['seen'][0]] + [step['total'] for step in found['seen'][1:]])
        self.assertEqual(['-2 Range', '-3 Range', '-2 Range', '-3 Range'],
                         [step['card'] for step in found['seen'][1:]])

    def test_a_point_saved_before_the_page_opened_leaves_the_total_at_once(self):
        found = self.typed([['cloak', '-1']], 2, exos(1, 'cloak', typed={str(CLOAK): ['range']}),
                           {str(CLOAK): {str(RANGE): 0}})
        self.assertEqual([2, 1], [found['seen'][0], found['seen'][1]['total']])

    def test_the_field_stops_one_point_above_its_own_value(self):
        first, second = self.typed([['hat', '5'], ['cloak', '-1']], 1, exos())['seen'][1:]
        self.assertEqual((-2, '-2'), (first['max'], first['field']))
        self.assertEqual(-1, second['max'])

    def test_a_lower_roll_is_saved_and_stays_valid_in_its_field(self):
        for per_item, held in ((False, exos()), (False, None), (True, None)):
            with self.subTest(per_item=per_item, held=held is not None):
                found = self.typed([['hat', '-9']], 1, held, per_item=per_item,
                                   exo_points={'ap': 0, 'mp': 0, 'range': 0} if per_item else None)
                step = found['seen'][1]
                self.assertNotIn('min', step)
                self.assertEqual(('-9', -5, [-9]), (step['field'], step['total'], [int(value) for value in found['saved']]))

    def test_a_placed_exo_on_a_lower_roll_opens_valid(self):
        step = self.typed([['hat', '-3']], 1, exos(1, 'hat', placed=True), {str(HAT): {str(RANGE): -5}})['seen'][1]
        self.assertEqual(('-4', -4, -4), (step['before'], step['min'], step['max']))

    def test_the_point_an_option_gives_leaves_every_malus_as_it_is(self):
        held = dict(exos(1), on_pieces=False)
        for overrides in ({}, {str(CLOAK): {str(RANGE): 0}}):
            with self.subTest(overrides=overrides):
                found = self.typed([['cloak', '0']], 2, held, overrides, options={'range_exo': True})
                step = found['seen'][1]
                self.assertEqual(('-1', -1, '-1', '-1 Range', 2), (
                    step['before'], step['max'], step['field'], step['card'], step['total']))
                self.assertEqual([''], found['saved'])

    def test_the_cap_holds_the_whole_sum_and_not_the_capped_total(self):
        for over in (0, 1):
            with self.subTest(over=over):
                found = self.typed([['cloak', '0'], ['cloak', '-1'], ['cloak', '-4'], ['cloak', '-1']], 6 + over,
                                   exos(), caps={'range': {'cap': 6, 'over': over}})
                self.assertEqual([6, 6, 6, 3 + over, 6], [found['seen'][0]] + [step['total'] for step in found['seen'][1:]])

    def test_a_second_piece_keeps_its_malus(self):
        for held in (exos(1, 'hat', placed=True),
                     exos(1, 'amulet', typed={str(AMULET): ['range']})):
            with self.subTest(placed=held['placed']):
                found = self.typed([['cloak', '0']], 1, held)
                self.assertEqual(('-1', '-1 Range', 1, ['']), (
                    found['seen'][1]['field'], found['seen'][1]['card'], found['seen'][1]['total'], found['saved']))

    def test_a_placed_exo_stays_in_the_field_and_on_the_card(self):
        for overrides in ({}, {str(HAT): {str(RANGE): -2}}):
            with self.subTest(overrides=overrides):
                found = self.typed([['hat', '-3']], 1, exos(1, 'hat', placed=True), overrides)
                step = found['seen'][1]
                self.assertEqual(('-2', -2, -2, '-2', '-2 Range', 1, []), (
                    step['before'], step['min'], step['max'], step['field'], step['card'], step['total'],
                    found['saved']))

    def test_an_exo_on_a_malus_counts_where_every_piece_holds_its_own(self):
        typed, removed = self.typed([['cloak', '0'], ['cloak', None]], 1, None, per_item=True,
                                    exo_points={'ap': 0, 'mp': 0, 'range': 0})['seen'][1:]
        self.assertNotIn('min', typed)
        self.assertEqual((0, '0', '0 Range', 2),
                         (typed['max'], typed['field'], typed['card'], typed['total']))
        self.assertEqual(('-1 Range', 1), (removed['card'], removed['total']))

    def test_a_point_saved_on_a_malus_leaves_with_its_line_where_every_piece_holds_its_own(self):
        found = self.typed([['cloak', None]], 2, None, {str(CLOAK): {str(RANGE): 0}}, per_item=True,
                           exo_points={'ap': 0, 'mp': 0, 'range': 1}, forged=[CLOAK])
        self.assertEqual([2, 1], [found['seen'][0], found['seen'][1]['total']])

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""On the build page, the Exo badge and the breakdown of the total follow a typed exo or roll at once, both ways."""

import re
from unittest import skipIf

from django.test import SimpleTestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_an_exo_typed_on_a_malus_line_moves_the_total_at_once import PAGE, exos

HAT, CLOAK = 1, 2
RANGE = '19'

HARNESS = """
var given = JSON.parse(process.argv[2]);
var marks = {};
function $(name) { return {html: function (value) { marks[name.replace('#exo-mark-', '')] = !!value; }}; }
$.each = function (found, run) {
    if (Array.isArray(found)) found.every(function (x, i) { return run(i, x) !== false; });
    else Object.keys(found).every(function (k) { return run(k, found[k]) !== false; });
};
console.log(JSON.stringify(new Function('given', 'marks', '$', process.argv[1])(given, marks, $)));
"""

DRIVER = """
    var options = given.options, PIECE_EXOS = given.piece_exos, EXO_PER_ITEM = given.per_item;
    var EXO_POINTS = given.exo_points, itemIds = {hat: 1, cloak: 2}, statOverrides = given.overrides;
    var transItemNames = {hat: 'Hat', cloak: 'Cloak'}, stats_total = {range: given.total}, exoAdjusts = {};
    var statFilterOptions = [{id: 19, key: 'range'}, {id: 20, key: 'ap'}, {id: 21, key: 'mp'}];
    var STAT_CAPS = given.caps, STAT_SOURCES = {range: given.sources};
    var EXO_LABEL = '{item}, exo', EXO_OPTION_LABEL = 'Exotic bonus', CAP_LABEL = 'Above the caps', EXO_MARK = 'Exo';
    var rollLimits = {};
    %s
    Object.keys(itemIds).forEach(function (slot) {
        var own = given.own[slot];
        rollLimits[itemIds[slot]] = {stats: own === null ? [] : [{stat_id: 19, value: own}]};
    });
    readPieceLines();
    function mark() {
        trueExoOverrides = {};
        Object.keys(statOverrides).forEach(function (id) {
            var own = given.own[id === '1' ? 'hat' : 'cloak'], value = (statOverrides[id] || {})['19'];
            if (value !== undefined && value > (own || 0)) trueExoOverrides[id] = {'19': true};
        });
    }
    mark();
    if (EXO_PER_ITEM) Object.keys(itemIds).forEach(function (slot) {
        exoBaselineByItem[itemIds[slot]] = exoCountsOf(String(itemIds[slot]));
    });
    return given.steps.map(function (step) {
        statOverrides = step;
        mark();
        exoAdjusts = {range: given.adjust || 0};
        updateExoMarks();
        return {marks: JSON.parse(JSON.stringify(marks)), rows: currentSources('range').map(function (row) {
            return [row.label, row.value];
        })};
    });
"""


def script():
    source = re.sub(r'{%.*?%}', '', PAGE.read_text(encoding='utf-8'))
    return DRIVER % source[source.index('var loadedOverrides = '):source.index('function showEditMode(')]


@skipIf(NODE is None, 'node is not installed')
class ATypedExoShowsAtOnceTests(SimpleTestCase):

    def seen(self, steps, own, sources, **more):
        return run_node(HARNESS, script(), dict({
            'options': {}, 'piece_exos': exos(), 'per_item': False, 'exo_points': None, 'overrides': {},
            'caps': {}, 'total': 0, 'own': own, 'steps': steps,
            'sources': [{'label': label, 'value': value, 'kind': kind} for label, value, kind in sources]}, **more))

    def test_an_exo_on_a_piece_without_the_line_comes_and_goes(self):
        added, removed = self.seen([{HAT: {RANGE: 1}}, {}], {'hat': None, 'cloak': 2}, [('Cloak', 2, 'item')])
        self.assertEqual({'marks': {'hat': True, 'cloak': False}, 'rows': [['Cloak', 2], ['Hat, exo', 1]]}, added)
        self.assertEqual({'marks': {'hat': False, 'cloak': False}, 'rows': [['Cloak', 2]]}, removed)

    def test_an_exo_on_a_malus_line_leaves_the_malus_and_adds_its_own_row(self):
        added, removed = self.seen([{HAT: {RANGE: -2}}, {HAT: {RANGE: -3}}], {'hat': -3, 'cloak': None},
                                   [('Hat', -3, 'item')])
        self.assertEqual({'marks': {'hat': True, 'cloak': False}, 'rows': [['Hat, exo', 1], ['Hat', -3]]}, added)
        self.assertEqual({'marks': {'hat': False, 'cloak': False}, 'rows': [['Hat', -3]]}, removed)

    def test_a_lower_roll_moves_the_row_of_its_piece_without_a_badge(self):
        lower, = self.seen([{HAT: {RANGE: -9}}], {'hat': -3, 'cloak': None}, [('Hat', -3, 'item')])
        self.assertEqual({'marks': {'hat': False, 'cloak': False}, 'rows': [['Hat', -9]]}, lower)

    def test_an_exo_saved_before_the_page_opened_leaves_at_once(self):
        removed, = self.seen([{}], {'hat': None, 'cloak': None}, [('Hat, exo', 1, 'exo')],
                             overrides={HAT: {RANGE: 1}},
                             piece_exos=exos(1, 'hat', typed={str(HAT): ['range']}))
        self.assertEqual({'marks': {'hat': False, 'cloak': False}, 'rows': []}, removed)

    def test_an_exo_placed_by_the_search_keeps_its_row_and_its_own_badge(self):
        placed, = self.seen([{HAT: {RANGE: 1}}], {'hat': None, 'cloak': None}, [('Hat, exo', 1, 'exo')],
                            piece_exos=exos(1, 'hat', placed=True))
        self.assertEqual({'marks': {'hat': False, 'cloak': False}, 'rows': [['Hat, exo', 1]]}, placed)

    def test_every_piece_holds_its_exo_where_each_piece_may_have_one(self):
        both, none = self.seen([{HAT: {RANGE: 1}, CLOAK: {RANGE: 1}}, {}], {'hat': None, 'cloak': None}, [],
                               piece_exos=None, per_item=True, exo_points={'ap': 0, 'mp': 0, 'range': 0})
        self.assertEqual({'marks': {'hat': True, 'cloak': True}, 'rows': [['Cloak, exo', 1], ['Hat, exo', 1]]}, both)
        self.assertEqual({'marks': {'hat': False, 'cloak': False}, 'rows': []}, none)

    def test_the_rows_stay_equal_to_the_total_at_the_cap(self):
        sources = [('Cloak', 6, 'item')]
        over, = self.seen([{HAT: {RANGE: 1}}], {'hat': None, 'cloak': 6}, sources, total=6, adjust=1,
                          caps={'range': {'cap': 6, 'over': 0}})
        self.assertEqual([['Cloak', 6], ['Hat, exo', 1], ['Above the caps', -1]], over['rows'])
        back, = self.seen([{}], {'hat': None, 'cloak': 6},
                          sources + [('Hat, exo', 1, 'exo'), ('Above the caps', -1, 'cap')], total=7, adjust=-1,
                          overrides={HAT: {RANGE: 1}}, piece_exos=exos(1, 'hat', typed={str(HAT): ['range']}),
                          caps={'range': {'cap': 6, 'over': 1}})
        self.assertEqual([['Cloak', 6]], back['rows'])

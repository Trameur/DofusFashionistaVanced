import re
from unittest import skipIf

from django.test import TestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read


CLOSE_WHILE_SAVING = """
var itemIds = {ring1: 17, hat: 29};
var edits = 0, cardLines = {}, savingOverrides = {}, overridesToSend = {};
function fadeFigures() {}
var apiBase = '', requests = [];
var cards = {'#stat-lines-ring1': box('editor'), '#stat-lines-hat': box('editor')};
function box(text) {
    return {text() { return text; }, html(value) { text = value; return this; }};
}
function $(selector) {
    if (selector === '<div>') return box('');
    if (selector.startsWith('#stat-override-btn-sol-')) return {data() { return false; }};
    return cards[selector] || {length: 0};
}
$.post = function(url, posted) {
    requests.push(posted);
    var chain = {done() { return chain; }, fail() { return chain; }};
    return chain;
};
function pieceStats() { return []; }
function rebuildStatsDisplay(slot) {
    cards['#stat-lines-' + slot].html(slot === 'ring1' ? '1 AP' : '11 Vitality');
}
eval(process.argv[1]);
if (typeof rememberCardLines === 'function') {
    rememberCardLines('ring1', 17, '2 AP');
    rememberCardLines('hat', 29, '10 Vitality');
} else {
    cardLines = {ring1: '2 AP', hat: '10 Vitality'};
}
saveOverride({item_id: 29, stat_id: 2, value: 11});
drawPiece('ring1');
drawPiece('hat');
console.log(JSON.stringify([requests.length, cards['#stat-lines-ring1'].text(),
    cards['#stat-lines-hat'].text()]));
"""


@skipIf(NODE is None, 'node is not installed')
class ShinyCardKeepsItsWornRollTests(TestCase):

    def test_done_keeps_the_shiny_roll_while_a_different_piece_is_waiting_for_its_save(self):
        page = _read('templates', 'chardata', 'solution.html')
        names = ['saveOverride', 'words', 'drawPiece']
        if re.search(r'function rememberCardLines\(', page):
            names.append('rememberCardLines')
        source = '\n'.join(_function(page, name) for name in names)
        self.assertEqual([1, '2 AP', '11 Vitality'], run_node(CLOSE_WHILE_SAVING, source, None))

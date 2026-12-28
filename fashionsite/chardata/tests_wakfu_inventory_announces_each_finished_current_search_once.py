from unittest import skipIf

from django.test import TestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read


HARNESS = """
var searches = [], requests = [], writes = [], keys = {};
var scheduled, input = {addEventListener: function (type, fn) { this[type] = fn; },
    focus: function () {}};
var box = {dataset: {search: '/items/', none: 'No item found.', resultsLabel: 'Results', level: 'Level'},
    querySelector: function () { return {value: 'token'}; },
    addEventListener: function (type, fn) { keys[type] = fn; }};
var results = {style: {}, appendChild: function () {}};
var status = {set textContent(text) { if (text) writes.push(text); }};
var document = {getElementById: function (id) {
    return {'wakfu-inv': box, 'wakfu-inv-search': input, 'wakfu-inv-results': results,
        'wakfu-inv-status': status, 'wakfu-inv-search-status': status, 'wakfu-inv-save-status': {}}[id];
    }, createElement: function () { return {append: function () {}, addEventListener: function () {}}; },
    addEventListener: function () {}};
function fetch(url) {
    searches.push(url);
    return new Promise(function (resolve) { requests.push(resolve); });
}
function setTimer(run) { scheduled = run; }
function clearTimer() { scheduled = null; }
new Function('document', 'fetch', 'setTimeout', 'clearTimeout', process.argv[1])(
    document, fetch, setTimer, clearTimer);
function type(text) { input.value = text; input.input(); }
function answer(index, items) {
    requests[index]({json: function () { return Promise.resolve({items: items}); }});
    return new Promise(setImmediate);
}
async function inspect() {
    var item = {id: 20, name: 'Glass Hat', rarity_name: 'Shiny', level: 8, image_url: '/hat.png'};
    var counts = [];
    type('gl');
    type('gla');
    counts.push(writes.length);
    scheduled();
    type('glass');
    scheduled();
    await answer(0, []);
    counts.push(writes.length);
    await answer(1, [item, item]);
    counts.push(writes.length);
    type('glass hat');
    scheduled();
    await answer(2, [item, item]);
    type('stone');
    scheduled();
    await answer(3, []);
    type('cloth');
    scheduled();
    keys.keydown({key: 'Escape'});
    await answer(4, [item]);
    console.log(JSON.stringify([counts, searches, writes]));
}
inspect().catch(function (error) { console.error(error); process.exitCode = 1; });
"""


@skipIf(NODE is None, 'node is not installed')
class WakfuInventoryAnnouncesFinishedSearchesTests(TestCase):

    def test_only_the_current_finished_search_announces_a_count_or_empty_result(self):
        source = _read('static', 'chardata', 'wakfu-inventory.js')
        counts, searches, messages = run_node(HARNESS, source, None)
        self.assertEqual([0, 0, 1], counts)
        self.assertEqual(['/items/?q=' + text for text in
                          ('gla', 'glass', 'glass%20hat', 'stone', 'cloth')], searches)
        self.assertEqual(['Results (2)', 'Results (2)', 'No item found.'], messages)

import os
from unittest import skipIf

from django.test import TestCase

from chardata.node_for_tests import NODE, run_node

WORKSHOP = os.path.join(os.path.dirname(__file__), 'static', 'chardata', 'workshop.js')
HARNESS = """
var attrs = {'data-workshop-id': '41'};
var listeners = {};
var input = {value: '8', defaultValue: '8',
    addEventListener: function (name, fn) { listeners[name] = fn; },
    getAttribute: function (name) { return attrs[name]; },
    hasAttribute: function (name) { return name in attrs; },
    setAttribute: function (name, value) { attrs[name] = value; },
    removeAttribute: function (name) { delete attrs[name]; }};
var card = {dataset: {itemId: '4'}, addEventListener: function () {},
    querySelector: function (selector) {
        if (selector === '.ws-qty-input') return input;
        return null;
    }};
var document = {readyState: 'loading', addEventListener: function () {},
    querySelectorAll: function () { return [card]; },
    querySelector: function () { return null; },
    getElementById: function (id) {
        if (id === 'ws-undo-status') return {};
        if (id === 'ws-unsaved') return {contains: function () { return false; }};
        return null;
    }};
var window = {WORKSHOP_CONFIG: {setQtyUrlBase: '/quantity/'}}, sent = [];
function fetch(url, request) {
    var quantity = Number(request.body.get('quantity'));
    sent.push([url, quantity]);
    return Promise.resolve({ok: true, status: 200, json: function () {
        return Promise.resolve({success: true, quantity: quantity});
    }});
}
var source = require('fs').readFileSync(process.argv[1], 'utf8').replace(/\\r/g, '').replace('window.FashionWorkshop = pure;\\n})();',
    'window.test = {build: buildCards, flush: flushSave, quantity: function () { return multipliers[4]; }};\\n})();');
new Function('window', 'document', 'fetch', 'setTimeout', 'clearTimeout', source)(
    window, document, fetch, function () {}, function () {});
function type(value, change) {
    input.value = value;
    listeners.input();
    if (change) listeners.change();
    return [input.value, window.test.quantity()];
}
async function inspect() {
    window.test.build();
    var seen = [];
    for (var value of ['2,5', '2.5', '3items']) {
        seen.push(type(value, true));
        window.test.flush();
    }
    for (value of ['12', '']) {
        seen.push(type(value, true));
        window.test.flush();
        await new Promise(setImmediate);
    }
    console.log(JSON.stringify([seen, sent]));
}
inspect().catch(function (error) { console.error(error); process.exitCode = 1; });
"""


@skipIf(NODE is None, 'node is not installed')
class APartialQuantityIsNotSavedTests(TestCase):

    def test_a_quantity_that_is_not_a_whole_number_gives_way_to_the_saved_one(self):
        seen, sent = run_node(HARNESS, WORKSHOP, None)
        self.assertEqual([['8', 8], ['8', 8], ['8', 8], ['12', 12], ['1', 1]], seen)
        self.assertEqual([['/quantity/41/', 12], ['/quantity/41/', 1]], sent)

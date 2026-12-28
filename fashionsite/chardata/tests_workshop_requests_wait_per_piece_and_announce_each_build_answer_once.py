import re
from unittest import skipIf

from django.template import Context, Template
from django.test import TestCase
from django.utils.translation import override

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read


PIECE = """
var requests = [], workshopAdding = {}, apiBase = '';
function $() {
    return {
        disabled: false,
        prop(key, value) { this[key] = value; return this; },
        text() {}, stop() { return this; }, show() { return this; },
        delay() { return this; }, fadeOut() {},
        click(handler) { this.press = handler; }
    };
}
$.post = function(url, data, ok) {
    var request = {url, data, ok, finish() {}, answer(body) { this.ok(body); this.finish(); },
        reject() { this.error({responseJSON: {message: 'Unavailable'}}); this.finish(); }};
    requests.push(request);
    var chain = {fail(handler) { request.error = handler; return chain; },
        always(handler) { request.finish = handler; return chain; }};
    return chain;
};
function card(slot, itemId) {
    var button;
    var statLines = {find() { return button; }};
    function open() {
        button = new Function('$', 'apiBase', 'slot', 'itemId', 'workshopAdding', 'statLines',
            process.argv[1] + '\\nreturn wsBtn;')($, apiBase, slot, itemId, workshopAdding, statLines);
        return button;
    }
    return open;
}
var reopenHat = card('hat', 17), hat = reopenHat(), cloak = card('cloak', 29)();
hat.press();
hat.press();
var states = [[hat.disabled, cloak.disabled]];
hat = reopenHat();
hat.press();
states.push([hat.disabled, cloak.disabled]);
cloak.press();
var waiting = requests.length;
requests[0].answer({success: true});
states.push([hat.disabled, cloak.disabled]);
hat.press();
requests[1].reject();
states.push([hat.disabled, cloak.disabled]);
requests[2].answer({success: false, error: 'Unavailable'});
states.push([hat.disabled, cloak.disabled]);
console.log(JSON.stringify([waiting, states, requests.map(r => [r.url, r.data.item_id, r.data.quantity])]));
"""

BUILD = """
var requests = [], announcements = [], disabled = false, apiBase = '';
function $(selector) {
    if (selector === '#workshop_feedback') return {text(value) { if (value) announcements.push(value); }};
    if (selector === '#workshop_add_mode') return {val() { return 'increment'; }};
    return {prop(key, value) { disabled = value; }};
}
$.ajax = request => requests.push(request);
eval(process.argv[1]);
function answer(callback, body) {
    var before = announcements.length;
    addSolutionToWorkshop();
    if (announcements.length !== before) throw new Error('Announced before the answer');
    if (!disabled) throw new Error('Pending button was enabled');
    var request = requests[requests.length - 1];
    request[callback](body);
    request.complete();
    if (announcements.length !== before + 1) throw new Error('Expected one message for the answer');
    if (disabled) throw new Error('Finished button was disabled');
}
answer('success', {success: true, added: 2});
answer('success', {success: true, added: 2});
answer('success', {success: true, added: 1, limited: true, message: 'List is full.'});
answer('error', {responseJSON: {error: 'Unavailable'}});
answer('success', {success: false});
console.log(JSON.stringify(announcements));
"""


@skipIf(NODE is None, 'node is not installed')
class WorkshopRequestsTests(TestCase):

    def setUp(self):
        self.page = _read('templates', 'chardata', 'solution.html')

    def test_only_the_pending_piece_waits_and_a_later_press_adds_one_more(self):
        block = self.page[self.page.index('var wsBtn ='):self.page.index('wsRow.append(wsBtn)')]
        with override('en'):
            source = Template('{% load i18n %}' + block).render(Context())
        count, states, requests = run_node(PIECE, source, None)
        self.assertEqual(2, count)
        self.assertEqual([[True, False], [True, False], [False, True],
                          [True, False], [False, False]], states)
        self.assertEqual([['/workshop/add/', 17, 1], ['/workshop/add/', 29, 1],
                          ['/workshop/add/', 17, 1]], requests)

    def test_a_single_status_receives_one_message_per_build_answer(self):
        status = re.findall(r'<span\b[^>]*\bid="workshop_feedback"[^>]*>', self.page)
        self.assertEqual(1, len(status))
        self.assertIn('role="status"', status[0])
        with override('en'):
            source = Template('{% load i18n %}' + _function(self.page, 'addSolutionToWorkshop')).render(
                Context({'char_id': 3, 'csrf_token': 'token'}))
        self.assertEqual(['Added (2).', 'Added (2).', 'Added (1). List is full.',
                          'Unavailable', 'Could not add to workshop'], run_node(BUILD, source, None))

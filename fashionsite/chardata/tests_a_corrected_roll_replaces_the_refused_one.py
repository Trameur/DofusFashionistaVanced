# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A roll the site refused leaves the "not saved" notice once the corrected one is saved."""
import re

from django.template.loader import get_template
from django.test import SimpleTestCase

from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script

INVENTORY = """
var unsaved = [], addUrl = '/add/', mustReload = false, reading = null, reloads = 0, shown = [];
document.querySelectorAll = function() { return []; };
var window = {location: {reload: function() { reloads++; }}};
var setTimeout = function(work) { work(); };
function showUnsaved() { shown.push(unsaved.map(function(change) { return change.reason; })); }
function send(change) { return Promise.resolve(JSON.parse(change.data.stats).vit > 9 ? 'refused' : null); }
function resend(change) { return send(change).then(function(reason) { settle(change, reason); return !reason; }); }
function add(item, vit) {
    return save({name: item, url: addUrl, data: {item_id: item, stats: JSON.stringify({vit: vit})}});
}
"""
SMITHMAGIC = """
var invUnsaved = [], config = {inventoryAddUrl: '/add/', inventoryUpdateUrl: '/update/'}, shown = [];
var document = {activeElement: null, body: {}};
function showInvUnsaved() { shown.push(invUnsaved.map(function(change) { return change.message; })); }
function invCsrf() { return ''; }
var invToken = '';
function invAnswer(url, options) {
    return Promise.resolve(JSON.parse(options.body.get('stats')).vit > 9
        ? {reason: 'refused', message: 'nine at most'} : {data: {ok: true}});
}
function resendInv(change) { return sendInv(change); }
function add(item, vit) {
    return saveInv({name: item, url: '/add/', done: function() {},
                    data: {item_id: item, stats: JSON.stringify({vit: vit})}}, []);
}
"""


def _functions(template, *names):
    source = get_template(template).template.source.replace('\r\n', '\n')
    return '\n'.join(re.search(r'\n        function %s\(.*?\n        }\n' % name, source, re.S).group(0)
                     for name in names)


class ACorrectedRollReplacesTheRefusedOneTests(SimpleTestCase):

    def test_the_inventory_reloads_with_the_new_card(self):
        self.assertEqual([[['refused'], []], 1], run_script(
            self, INVENTORY + _functions('chardata/inventory.html', 'settle', 'reloadOnceSaved', 'save') + """
            await add('7', 99);
            await add('7', 5);
            return [shown, reloads];"""))

    def test_the_inventory_keeps_the_refusal_of_another_item(self):
        self.assertEqual([['refused'], ['refused']], run_script(
            self, INVENTORY + _functions('chardata/inventory.html', 'settle', 'reloadOnceSaved', 'save') + """
            await add('7', 99);
            await add('8', 5);
            return shown;"""))

    def test_the_smithmagic_page_says_the_limit_then_clears_it(self):
        self.assertEqual([['nine at most'], []], run_script(
            self, SMITHMAGIC + _functions('chardata/forgemagie.html', 'settleInv', 'sendInv', 'saveInv') + """
            await add(7, 99);
            await add(7, 5);
            return shown;"""))

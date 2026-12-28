from pathlib import Path

from django.test import SimpleTestCase

from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class ShoppingListTests(SimpleTestCase):
    def test_the_last_craft_leaves_only_the_other_cards_in_the_list_and_exports(self):
        source = (Path(__file__).parent / 'static/chardata/workshop.js').read_text(encoding='utf-8')
        program = source[source.index('function clampOwned'):source.index('var pure =')]
        program += source[source.index('var quantityFormatter'):source.index('function jsonData')]
        program += source[source.index('function buildResourceIndex'):source.index('function cardRowsWithState')]
        program += source[source.index('var STATE_ICON'):source.index('function refreshCardFooter')]
        program += source[source.index('function shoppingListSnapshot'):source.index('function copyTextToClipboardFallback')]
        program += source[source.index('function mergeStockResult'):source.index('function keepRemoved')]
        program += source[source.index('function wireCraftButtons'):source.index('function wireResetStock')]
        result = run_script(self, program + """
var resourceIndex = {}, removedIds = {}, multipliers = {10: 1, 20: 2};
var cardRows = {10: [{ankama_id: 1, subtype: 'r', quantity: 5}, {ankama_id: 2, subtype: 'r', quantity: 1}],
                20: [{ankama_id: 2, subtype: 'r', quantity: 3}]};
var stock = {'1:r': 5, '2:r': 7}, resourceTotalsByKey = {'1:r': {name: 'Ash'}, '2:r': {name: 'Oak'}};
var rows = Object.keys(stock).map(key => ({getAttribute: () => key, setAttribute: () => {}}));
document.getElementById = () => ({querySelectorAll: () => rows});
var i18n = {usedByLabel: '{count}'}, count = {};
function read() {
    var list = shoppingListSnapshot();
    updateRow({el: rows[1], context: 'list', getNeed: () => liveTotalNeed('2:r'), input: {},
               nameEl: {classList: {toggle() {}}}, needIcon: {}, needText: {},
               extra: {querySelector: () => count}, usedBy: 2});
    return [liveTotalNeed('1:r'), liveTotalNeed('2:r'), count.textContent, buildMissingListText(list),
            buildMissingListCsv(list).includes('Ash'), buildMissingListCsv(list).includes('Oak')];
}
var click, undo, waiting, pendingQty = {}, pendingKeys = {}, cardsById = {}, savedStock = {};
var cfg = {craftUrlBase: 'craft/', uncraftUrlBase: 'undo/'};
document.querySelectorAll = () => [{
    getAttribute: name => name === 'data-item-id' ? '10' : '90',
    addEventListener: (event, fn) => { click = fn; }
}];
function afterSaves(send) { waiting = send(); }
function announceUndo(text, fn) { undo = fn; }
function postForm(url) {
    return Promise.resolve(url === 'craft/90/'
        ? {success: true, removed: true, stock: {'1:r': 0, '2:r': 6}}
        : {success: true, quantity: 1, stock: {'1:r': 5, '2:r': 7}});
}
function refreshKey() {}
function applySort() {}
function announce() {}
buildResourceIndex();
wireCraftButtons();
var before = read();
click();
await waiting;
var after = read();
stock['2:r'] = 1;
var short = read();
undo();
await waiting;
return [before, after, short, read()];
""")
        full = [5, 7, '2', '', True, True]
        self.assertEqual([full, [0, 6, '1', '', False, True],
                          [0, 6, '1', 'Oak: 5', False, True], full], result)

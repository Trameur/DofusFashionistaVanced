from pathlib import Path

from django.test import TestCase

from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class WorkshopEditTests(TestCase):

    def exercise(self, body):
        script = Path(__file__).parent / 'static/chardata/workshop.js'
        source = script.read_text(encoding='utf-8')
        end = source.rindex('window.FashionWorkshop = pure;')
        return run_script(self, """
document.readyState = 'loading';
document.addEventListener = () => {};
document.querySelector = () => null;
document.getElementById = id => id === 'ws-undo-status' ? {} : null;
function element() {
    return {
        disabled: false, children: [],
        addEventListener(event, fn) { this[event] = fn; },
        appendChild(child) { this.children.push(child); }
    };
}
document.createElement = element;
""" + source[:end] + 'window.exercise = async function() {\n' + body + '\n};\n'
                          + source[end:] + '\nreturn window.exercise();')

    def test_only_complete_groups_of_three_digits_are_joined_before_saving(self):
        result = self.exercise(r"""
var values = ['1 250', '1\u00a0250', '1\u202f250', '2 345 678', '10 000 000', '12 34', '12,5'];
return values.map(function(value) {
    setStockValue('4:r', value);
    clearTimeout(saveTimer);
    return stockUpdatesFor(['4:r'])[0].owned;
});
""")
        self.assertEqual([1250, 1250, 1250, 2345678, 9999999, 12, 12], result)

    def test_a_filtered_card_stays_visible_until_focus_leaves_it(self):
        result = self.exercise("""
var input = {}, sibling = {}, card = element();
card.dataset = {itemId: '5'};
card.querySelector = () => null;
card.contains = node => node === input || node === sibling;
document.querySelectorAll = () => [card];
cardRows[5] = [{ankama_id: 4, subtype: 'r', quantity: 25}];
currentFilter = 'notstarted';
buildCards();
document.activeElement = input;
setStockValue('4:r', '2');
var hidden = [card.hidden];
setStockValue('4:r', '25');
clearTimeout(saveTimer);
hidden.push(card.hidden);
for (var next of [sibling, null]) {
    document.activeElement = next;
    if (card.focusout) card.focusout({relatedTarget: next});
    await new Promise(resolve => setTimeout(resolve, 0));
    hidden.push(card.hidden);
}
return [hidden, stockUpdatesFor(['4:r'])[0].owned];
""")
        self.assertEqual([[False, False, False, True], 25], result)

    def test_a_card_left_by_pressing_its_own_button_waits_for_the_release(self):
        result = self.exercise("""
var input = {}, card = element(), pointer = {};
document.addEventListener = (name, work) => { pointer[name] = work; };
card.dataset = {itemId: '5'};
card.querySelector = () => null;
card.contains = node => node === input;
document.querySelectorAll = () => [card];
cardRows[5] = [{ankama_id: 4, subtype: 'r', quantity: 25}];
currentFilter = 'notstarted';
buildCards();
trackPointer();
var hidden = [];
for (var end of ['pointerup', 'pointercancel']) {
    document.activeElement = input;
    setStockValue('4:r', '2');
    clearTimeout(saveTimer);
    pointer.pointerdown();
    document.activeElement = null;
    card.focusout({relatedTarget: null});
    await new Promise(resolve => setTimeout(resolve, 0));
    hidden.push(card.hidden);
    pointer[end]();
    hidden.push(card.hidden);
    await new Promise(resolve => setTimeout(resolve, 0));
    hidden.push(card.hidden);
}
return hidden;
""")
        self.assertEqual([False, False, True] * 2, result)

    def test_crafting_locks_the_quantity_until_success_failure_or_a_dropped_save(self):
        result = self.exercise("""
var button = element(), input = {value: '3', disabled: false}, finish;
button.getAttribute = key => key === 'data-item-id' ? '5' : '41';
document.querySelectorAll = () => [button];
cardsById[5] = {querySelector: () => input};
postForm = () => new Promise(resolve => { finish = resolve; });
announceUndo = () => {};
wireCraftButtons();
var states = [];
function record() { states.push([input.disabled, button.disabled, input.value]); }
button.click();
record();
if (!input.disabled) input.value = '5';
finish({success: true, quantity: 2});
await flush();
record();
button.click();
record();
finish({success: false});
await flush();
record();
afterSaves = (send, dropped) => dropped();
button.click();
record();
return states;
""")
        self.assertEqual([[True, True, '3'], [False, False, '2'], [True, True, '2'],
                          [False, False, '2'], [False, False, '2']], result)

    def test_one_addition_waits_for_saves_and_refreshes_after_the_last_edit(self):
        result = self.exercise("""
var panel = element(), events = [], finish;
window.location = {reload: () => events.push('reload')};
showUnsaved = () => {};
sendBatch = () => {
    events.push('save ' + stock['4:r']);
    return Promise.resolve({ok: true, parsed: true, data: {success: true}});
};
postForm = (url, data) => {
    events.push('add ' + data.item_id);
    return new Promise(resolve => { finish = resolve; });
};
subrecipeCache['4:r'] = {found: false};
renderSubrecipePanel(panel, '4:r', {craftable_item_id: 7}, () => 1, 1, []);
var button = panel.children[0];
setStockValue('4:r', 3);
button.click();
button.click();
await flush();
var disabled = button.disabled;
setStockValue('4:r', 8);
finish({success: true});
await flush();
flushSave();
await flush();
return [disabled, events];
""")
        self.assertEqual([True, ['save 3', 'add 7', 'save 8', 'reload']], result)

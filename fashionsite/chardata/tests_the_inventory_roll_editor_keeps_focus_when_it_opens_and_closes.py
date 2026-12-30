from unittest import skipIf

from django.test import TestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read


HARNESS = """
var body = {};
var document = {body: body, activeElement: null,
    getElementById: function () { return card; },
    querySelectorAll: function () { return [edit]; },
    createElement: node};
function node(tag) {
    return {tag: tag, style: {}, children: [], events: {},
        appendChild: function (child) { child.parent = this; this.children.push(child); },
        insertBefore: function (child, anchor) {
            child.parent = this;
            this.children.splice(this.children.indexOf(anchor), 0, child);
        },
        remove: function () {
            if (this.children.some(function (child) {
                return child === document.activeElement || child.children.includes(document.activeElement);
            })) document.activeElement = body;
            this.parent.children.splice(this.parent.children.indexOf(this), 1);
        },
        addEventListener: function (type, fn) { this.events[type] = fn; },
        focus: function () { document.activeElement = this; },
        setAttribute: function () {},
        querySelector: function (selector) {
            if (selector === '.inv-editor') return this.children.find(function (child) {
                return child.className === 'inv-editor';
            });
            var row = this.children.find(function (child) {
                return child.className === 'inv-editor-row';
            });
            return row && row.children.find(function (child) { return child.tag === 'input'; });
        }};
}
var edit = node('button');
edit.getAttribute = function () { return '42'; };
var cardBody = node('div'), statBlock = node('div'), actionBlock = node('div');
actionBlock.appendChild(edit);
var card = {querySelector: function (selector) {
    return {'.inv-card-body': cardBody, '.inv-card-stats': statBlock, '.inv-card-actions': actionBlock,
        '.inv-editor': cardBody.querySelector('.inv-editor'), '.inv-edit': edit}[selector];
}};
var hasRolls = JSON.parse(process.argv[2]);
var data = {42: {rows: hasRolls ? [{key: 'glow', name: 'Glow', base: 6, value: 7}] : []}};
function reloadOnceSaved() {}
function giveUp() {}
function save() { return Promise.resolve(false); }
function cardName() { return 'Glass Hat'; }
new Function('document', 'editorData', 'statOptions', 'save', 'cardName', 'updateUrl', 'reloadOnceSaved', 'giveUp', process.argv[1])(
    document, data, [], save, cardName, '/edit/', reloadOnceSaved, giveUp);
edit.focus();
edit.events.click();
var editor = cardBody.querySelector('.inv-editor');
var first = editor.querySelector('.inv-editor-row input') || editor.children[editor.children.length - 1].children[0];
var opened = document.activeElement === first;
var actions = editor.children[editor.children.length - 1];
var saveButton = actions.children[1], cancel = actions.children[2];
saveButton.focus();
saveButton.events.click();
var saving = document.activeElement === cancel && saveButton.disabled;
cancel.focus();
cancel.events.click();
console.log(JSON.stringify([opened, saving, document.activeElement === edit, !cardBody.querySelector('.inv-editor')]));
"""


@skipIf(NODE is None, 'node is not installed')
class TheInventoryRollEditorKeepsFocusTests(TestCase):

    def test_open_save_and_cancel_keep_focus_on_visible_controls(self):
        page = _read('templates', 'chardata', 'inventory.html')
        start = page.index("        document.querySelectorAll('.inv-edit').forEach")
        end = page.index("        var searchInput", start)
        source = _function(page, 'whileDisabled') + '\n' + _function(page, 'openEditor') + '\n' + page[start:end]
        for has_rolls in (True, False):
            with self.subTest(has_rolls=has_rolls):
                self.assertEqual([True, True, True, True], run_node(HARNESS, source, has_rolls))

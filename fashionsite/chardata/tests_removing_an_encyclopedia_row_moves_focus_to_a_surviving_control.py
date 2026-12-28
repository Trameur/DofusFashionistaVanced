from unittest import skipIf

from django.test import TestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read


HARNESS = """
var given = JSON.parse(process.argv[2]), focus = 'body';
function control(name) {
    return {name: name, focus: function () { if (!this.disabled) focus = this.name; },
        addEventListener: function () {}};
}
function group(kind) {
    var rows = [], add = control(kind + '-add');
    for (var index = 0; index < given.count; index++) {
        (function (name) {
            var select = control(name + '-select'), remove = control(name + '-remove');
            var row = {querySelector: function (selector) {
                    return selector[0] === '.' ? remove : select;
                },
                get nextElementSibling() { return rows[rows.indexOf(row) + 1]; },
                remove: function () {
                    rows.splice(rows.indexOf(row), 1);
                    if (focus === remove.name) focus = 'body';
                }};
            remove.closest = function () { return row; };
            rows.push(row);
        })(kind + index);
    }
    return {add: add, rows: rows, list: {dataset: {maxRows: given.count},
        querySelectorAll: function () { return rows; }}};
}
var stats = group('filter'), orders = group('order');
function removeButtons(group, selector) {
    return group.rows.map(function (row) { return row.querySelector(selector); });
}
var document = {
    getElementById: function (id) {
        return {'stat-filter-list': stats.list, 'add-stat-filter': stats.add,
            'stat-order-list': orders.list, 'add-order-stat': orders.add, 'order-rows-json': {}}[id];
    },
    querySelector: function () { return {addEventListener: function () {}}; },
    querySelectorAll: function (selector) {
        if (selector === '.remove-stat-filter') return removeButtons(stats, selector);
        if (selector === '.remove-order-stat') return removeButtons(orders, selector);
        return [];
    }};
new Function('document', process.argv[1])(document);
function remove(group, selector) {
    var button = group.rows[given.index].querySelector(selector);
    button.focus();
    button.onclick();
    return [focus, group.rows.length];
}
console.log(JSON.stringify([remove(stats, '.remove-stat-filter'), remove(orders, '.remove-order-stat')]));
"""


@skipIf(NODE is None, 'node is not installed')
class RemovingAnEncyclopediaRowMovesFocusTests(TestCase):

    def test_both_remove_buttons_focus_the_next_row_or_the_reenabled_add_button(self):
        source = _read('templates', 'chardata', 'encyclopedia_filter_script.html')
        source = source.replace('<script>', '').replace('</script>', '')
        self.assertEqual([['filter2-select', 2], ['order2-select', 2]],
                         run_node(HARNESS, source, {'count': 3, 'index': 1}))
        self.assertEqual([['filter-add', 1], ['order-add', 1]],
                         run_node(HARNESS, source, {'count': 2, 'index': 1}))

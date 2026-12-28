from unittest import skipIf

from django.test import TestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read


HARNESS = """
var way = JSON.parse(process.argv[2]);
var nodes = {}, keydown, success;
var document = {activeElement: null,
    getElementById: function (id) { return node('#' + id); },
    addEventListener: function (type, fn) { keydown = fn; },
    documentElement: {classList: {contains: function () { return false; }}}};
function node(key) {
    if (!nodes[key]) {
        nodes[key] = {style: {display: 'none'}, expanded: 'false',
            contains: function (other) { return key === '#other-themes' && other === node('#theme-dark'); }};
    }
    return nodes[key];
}
function $(key) {
    var element = typeof key === 'string' ? node(key) : key;
    return {0: element,
        click: function (fn) { if (fn) element.click = fn; else element.click(); },
        attr: function (name, value) {
            if (value === undefined) return element.expanded;
            element.expanded = value;
        },
        hide: function () { element.style.display = 'none'; },
        is: function () { return element.style.display !== 'none'; },
        first: function () { return this; },
        focus: function () { document.activeElement = element; }};
}
$.post = function (url, data, done) { success = done; return {fail: function () {}}; };
function popup(top, menu, blanket) {
    node('#' + menu).style.display = node('#' + blanket).style.display = 'block';
}
function fmApplyThemeClass() {}
function fmSetSheets() {}
function setAllImages() {}
function snapshot() {
    return [node('#other-themes').style.display, node('#blanket-theme').style.display,
        node('.current-theme').expanded, document.activeElement === node('.current-theme')];
}
var see = new Function('$', 'document', 'popup', 'fmApplyThemeClass', 'fmSetSheets', 'setAllImages',
    'node', 'snapshot', 'readKeydown', 'readSuccess', 'way', process.argv[1]);
console.log(JSON.stringify(see($, document, popup, fmApplyThemeClass, fmSetSheets, setAllImages,
    node, snapshot, function () { return keydown; }, function () { return success; }, way)));
"""

DRIVER = """
setThemeChoices();
$('.current-theme').click();
document.activeElement = node('#theme-dark');
var opened = snapshot();
$('#theme-dark').click();
if (way === 'escape') {
    readKeydown()({key: 'Escape', stopPropagation: function () {}});
} else if (way === 'blanket') {
    $('#blanket-theme').click();
} else if (way === 'trigger') {
    $('.current-theme').click();
}
var beforeReply = snapshot();
readSuccess()({});
return [opened, beforeReply, snapshot()];
"""


@skipIf(NODE is None, 'node is not installed')
class AThemeMenuStaysClosedTests(TestCase):

    def test_all_dismissals_and_the_save_keep_visibility_and_expansion_together(self):
        page = _read('templates', 'chardata', 'base.html')
        choices = page[page.index('    function chooseTheme('):page.index('    function setFlags(')]
        controls = page[page.index('        $("#blanket-theme").click('):
                        page.index('        {% if not advanced %}', page.index('        $("#blanket-theme").click('))]
        source = _function(page, 'toggleBlanket') + '\n' + choices + controls + DRIVER
        opened = ['block', 'block', 'true', False]
        closed = ['none', 'none', 'false', True]
        for way in ('escape', 'blanket', 'trigger', 'success'):
            with self.subTest(way=way):
                self.assertEqual([opened, opened if way == 'success' else closed, closed],
                                 run_node(HARNESS, source, way))

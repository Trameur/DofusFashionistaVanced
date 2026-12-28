from unittest import skipIf

from django.test import TestCase

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read


HARNESS = """
var document = {createElement: function (tag) { return {tag: tag}; }};
var window = {innerHeight: 640};
function $(html) {
    if (Array.isArray(html)) return html;
    var element = {markup: html, attributes: {}, style: {
        setProperty: function (key, value) { element[key] = value; }}};
    var child = {id: (html.match(/<input[^>]+id="([^"]+)"/) || [])[1]};
    function attr(name, value) {
        if (typeof name === 'object') Object.assign(element.attributes, name);
        else element.attributes[name] = value;
        return api;
    }
    var api = {0: element, attr: attr,
        children: function () { return {attr: function (name, value) {
            if (value === undefined) return child[name];
            child[name] = value;
        }}; },
        text: function (value) {
            if (value === undefined) return html.replace(/<[^>]+>/g, '');
            element.text = value;
            return api;
        },
        append: function () { return api; },
        click: function (fn) { element.click = fn; return api; },
        css: function (values) { element.css = values; return api; }};
    element.child = child;
    return api;
}
function get_questionmark_img() { return '/question.png'; }
var parts = new Function('$', 'document', 'window', 'get_questionmark_img', process.argv[1]
    + '\\nreturn createModeBox("solo", "Solo", "Initiative matters & so does range.");')(
    $, document, window, get_questionmark_img);
var button = parts[1] || {}, panel = parts[2] || {};
if (button.click) {
    button.getBoundingClientRect = function () { return {left: 300, top: 590, bottom: 618}; };
    button.click();
}
console.log(JSON.stringify({description: parts[0].child['aria-describedby'],
    button: button.markup, name: button.attributes && button.attributes['aria-label'],
    target: button.attributes && button.attributes.popovertarget,
    panel: panel.markup, id: panel.attributes && panel.attributes.id, text: panel.text,
    bottom: panel.css && panel.css.bottom}));
"""


class PlaystyleOptionsHaveHelpButtonsTests(TestCase):

    @skipIf(NODE is None, 'node is not installed')
    def test_a_mode_has_a_named_button_and_uses_its_description(self):
        page = _read('templates', 'chardata', 'projdetails.html')
        start = page.find('function optionWithHelp(')
        helper = '' if start < 0 else _function(page, 'optionWithHelp') + '\n'
        source = (helper + _function(page, 'createModeBox')).replace('{{ _("Details")|escapejs }}', 'Details')
        seen = run_node(HARNESS, source, None)
        self.assertIn('<button type="button"', seen.get('button', ''))
        self.assertIn('popover role="tooltip"', seen['panel'])
        self.assertEqual('Details: Solo', seen['name'])
        self.assertEqual('mode_solo-help', seen['description'])
        self.assertEqual(seen['description'], seen['target'])
        self.assertEqual(seen['target'], seen['id'])
        self.assertEqual('Initiative matters & so does range.', seen['text'])
        self.assertEqual('55px', seen['bottom'])

    def test_the_tooltip_can_open_above_the_tiles_without_reflow(self):
        page = _read('templates', 'chardata', 'projdetails.html')
        css = _read('static', 'chardata', 'modern-setup.css')
        setup = _read('static', 'chardata', 'setup.js')
        self.assertRegex(page, r'\.setup-option-tip\.spell-tip-panel\s*\{[^}]*position: fixed')
        self.assertIn('.setup-option-tip.spell-tip-panel:popover-open', page)
        self.assertIn("next.classList.contains('build-boxes-tip')", setup)
        self.assertIn('wrap.appendChild(panel)', setup)
        self.assertNotRegex(css, r'\.build-boxes-tip\s*\{[^}]*pointer-events:none')

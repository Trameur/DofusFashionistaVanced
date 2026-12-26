# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from pathlib import Path

from django.template import Context, Template
from django.test import TestCase

from chardata.node_for_tests import NODE, run_node


TEMPLATE_PATH = Path(__file__).parent / 'templates' / 'chardata' / 'compare_sets.html'

HARNESS = """
var vm = require('vm'), selectors = [], handlers = {}, opened = [], prevented = 0;
var ctx = {
    $: function (selector) {
        selectors.push(selector);
        return {
            click: function (handler) { handlers.click = handler; },
            keydown: function (handler) { handlers.keydown = handler; }
        };
    },
    populatePopUp: function (item) { opened.push(item.id); }
};
vm.runInNewContext(process.argv[1], ctx);
var icon = {getAttribute: function () { return '{"id":42}'; }};
handlers.click.call(icon);
['Enter', ' ', 'Tab'].forEach(function (key) {
    handlers.keydown.call(icon, {key: key, preventDefault: function () { prevented++; }});
});
console.log(JSON.stringify({selectors: selectors, opened: opened, prevented: prevented}));
"""


class OnlyAFilledComparisonSlotIsAButtonTests(TestCase):

    def test_only_the_worn_piece_has_keyboard_and_popup_attributes(self):
        source = TEMPLATE_PATH.read_text(encoding='utf-8')
        fragment = source.split('{% for item in all_items %}', 1)[1]
        fragment = fragment.split('{% endfor %}', 1)[0]
        template = Template('{% load static_s3 %}' + fragment)
        empty = template.render(Context({'item': {
            'item_added': False, 'file': '/empty.png', 'localized_name': 'Hat',
        }}))
        worn = template.render(Context({'item': {
            'item_added': True, 'file': '/hat.png', 'id': 42,
            'localized_name': 'Copper Hat', 'popup_json': '{"level": 12}',
        }}))
        self.assertIn('src="/empty.png"', empty)
        self.assertNotIn('tabindex=', empty)
        self.assertNotIn('role="button"', empty)
        self.assertNotIn('data-worn=', empty)
        self.assertIn('tabindex="0"', worn)
        self.assertIn('role="button"', worn)
        self.assertIn('alt="Copper Hat"', worn)
        self.assertIn('data-worn="{&quot;level&quot;: 12}"', worn)

    def test_click_and_keyboard_handlers_are_bound_to_worn_items(self):
        if NODE is None:
            self.skipTest('node is not installed')
        source = TEMPLATE_PATH.read_text(encoding='utf-8')
        handlers = source.split('    function openItemStats(icon) {', 1)[1]
        handlers = 'function openItemStats(icon) {' + handlers.split('$("#blanket")', 1)[0]
        self.assertEqual({
            'selectors': ['.solution-items-icon[data-worn]'] * 2,
            'opened': [42, 42, 42],
            'prevented': 2,
        }, run_node(HARNESS, handlers, {}))

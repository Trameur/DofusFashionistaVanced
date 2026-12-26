# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.template import Context, Template
from django.test import RequestFactory, TestCase
from django.utils.translation import override

from chardata import workshop_view
from chardata.node_for_tests import NODE, run_node


HARNESS = """
var vm = require('vm'), source = require('fs').readFileSync(process.argv[1], 'utf8');
var language = JSON.parse(process.argv[2]);
var key = '50:resources';
var ctx = {window: {WORKSHOP_CONFIG: {i18n: {stillMissingLabel: '{count}'}}}, document: {
    documentElement: {lang: language},
    readyState: 'loading',
    addEventListener: function () {},
    querySelector: function () { return null; },
    getElementById: function (id) {
        if (id === 'ws-undo-status') { return {}; }
        if (id === 'ws-stock-data') { return {textContent: '{"50:resources":1250}'}; }
        return null;
    }
}};
var end = source.lastIndexOf('window.FashionWorkshop = pure;');
source = source.slice(0, end) + 'window.inspectRow = function (row) {' +
    'updateRow(row); return stockUpdatesFor(["50:resources"])[0].owned;' +
    '};' + source.slice(end);
vm.runInNewContext(source, ctx);
var missing = {};
var row = {
    el: {getAttribute: function () { return key; }, setAttribute: function () {}},
    needIcon: {}, needText: {},
    getNeed: function () { return 6000; },
    nameEl: {classList: {toggle: function () {}}},
    input: {}, context: 'list',
    extra: {querySelector: function (selector) {
        return selector === '.ws-row-missing' ? missing : {};
    }}
};
var saved = ctx.window.inspectRow(row);
function normalize(text) { return text.replace(/[\\u00a0\\u202f]/g, ' '); }
console.log(JSON.stringify([normalize(row.needText.textContent),
    normalize(missing.textContent), row.input.value, saved]));
"""


class WorkshopGroupsOnlyQuantitiesShownAsTextTests(TestCase):

    def test_the_workshop_header_groups_the_total_and_markup_keeps_digits(self):
        items = [
            {'id': 4321, 'item_id': 12345, 'name': 'Copper Hat', 'quantity': 750},
            {'id': 4322, 'item_id': 12346, 'name': 'Ivory Ring', 'quantity': 750},
        ]
        request = RequestFactory().get('/workshop/')
        request.user = SimpleNamespace(is_authenticated=True)
        with (
            override('en'),
            self.settings(USE_THOUSAND_SEPARATOR=False),
            patch.object(workshop_view, '_items_for_user', return_value=(items, [])),
            patch.object(workshop_view, '_breakdown_for_user',
                         return_value={'items': {}, 'resources': []}),
            patch.object(workshop_view, '_stock_map', return_value={}),
            patch.object(workshop_view, 'set_response') as render,
        ):
            workshop_view.workshop(request)
            _, template_name, context = render.call_args.args
            source = (Path(__file__).parent / 'templates' / template_name).read_text(encoding='utf-8')
            summary = re.search(r'{% blocktrans trimmed count counter=workshop_count %}.*?'
                                r'{% endblocktrans %}', source, re.S).group()
            field = re.search(r'<input[^>]*ws-qty-input[^>]*>', source).group()
            rendered = Template('{% load i18n %}' + summary).render(Context(context))
            self.assertIn('1,500 total', rendered)
            with self.settings(USE_THOUSAND_SEPARATOR=True):
                rendered = Template('{% load i18n l10n %}' + field).render(Context({'it': items[0]}))
                self.assertIn('value="750"', rendered)
                self.assertIn('data-workshop-id="4321"', rendered)

    def test_shopping_row_groups_its_counts_and_keeps_stock_as_digits(self):
        if NODE is None:
            self.skipTest('node is not installed')
        script = Path(__file__).parent / 'static' / 'chardata' / 'workshop.js'
        for language, counts, missing in (
            ('en', '1,250 / 6,000', '4,750'),
            ('fr', '1 250 / 6 000', '4 750'),
        ):
            with self.subTest(language=language):
                self.assertEqual([counts, missing, '1250', 1250],
                                 run_node(HARNESS, str(script), language))

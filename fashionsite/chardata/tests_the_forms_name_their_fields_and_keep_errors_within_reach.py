# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Form errors, import choices and a failed workshop add stay reachable by keyboard."""
import re
from html import unescape

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts
from chardata.models import Char
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_form_for_tests import wakfu_form


class WakfuLevelTests(TestCase):
    def test_creation_and_setup_describe_the_level_with_the_same_range_as_the_summary(self):
        cache.clear()
        create = '/wakfu/createproject/'
        with wakfu_flag(True):
            self.check_level(create)
            self.assertEqual(302, self.client.post(create, wakfu_form()).status_code)
            self.check_level('/wakfu/saveproject/%d/' % Char.objects.get().pk)

    def check_level(self, path):
        response = self.client.post(path, wakfu_form(level='0'))
        self.assertEqual(400, response.status_code)
        page = response.content.decode()
        field = re.search(r'<input\b[^>]*id="wk-level"[^>]*>', page).group()
        self.assertIn('aria-invalid="true"', field)
        self.assertIn('aria-describedby="wk-level-error"', field)
        error = re.search(r'<span\b[^>]*id="wk-level-error"[^>]*>(.*?)</span>', page, re.S)
        summary = re.search(r'<div\b[^>]*role="alert"[^>]*>.*?<ul>(.*?)</ul>', page, re.S)
        reason = response.context['refusals']['level']
        self.assertEqual(reason, unescape(error.group(1)).strip())
        self.assertIn(reason, unescape(summary.group(1)))


class FormControlTests(SimpleTestCase):
    _node = scripts.FailedChangeTests._node

    def test_the_comparison_refusal_is_an_alert(self):
        page = scripts._read('templates', 'chardata', 'choose_compare_sets.html')
        error = re.search(r'<span\b[^>]*id="error-text"[^>]*>', page).group()
        self.assertIn('role="alert"', error)

    def test_both_import_selects_have_translated_names(self):
        page = scripts._read('templates', 'chardata', 'inventory.html')
        item = re.search(r'<select\b[^>]*id="inv-ocr-item-select"[^>]*>', page).group()
        stat = re.search(r'<select\b[^>]*id="inv-ocr-add-stat"[^>]*>', page).group()
        self.assertIn('aria-labelledby="inv-ocr-item-label"', item)
        self.assertRegex(page, r'<div\b[^>]*id="inv-ocr-item-label"[^>]*>\s*\{\{ t.ocr_pick_item \}\}')
        self.assertIn('aria-label="{{ t.editor_add_stat }}"', stat)

    def test_a_failed_workshop_add_returns_focus_before_the_request_finishes(self):
        source = scripts._read('static', 'chardata', 'workshop.js')
        functions = '\n'.join(scripts._function(source, name) for name in (
            'hideResults', 'addSearchResult', 'renderResults'))
        for key in ('Enter', ' '):
            with self.subTest(key=key):
                self.assertEqual(['input', True, 'failed'], self._node(functions + """
                    var key = '%s', active = 'row', sent, message, row, timer, searchNumber = 0;
                    var cfg = {}, i18n = {}, input = {focus() { active = 'input'; }};
                    var results = {appendChild(el) { row = el; }};
                    var document = {createElement: () => ({setAttribute() {}, appendChild() {},
                        addEventListener(name, fn) { this[name] = fn; }})};
                    function announce(text) { message = text; }
                    function postForm() {
                        sent = active;
                        return Promise.resolve({success: false, error: 'failed'});
                    }
                    renderResults([{id: 5, name: 'Boots'}]);
                    row.keydown({key, preventDefault() {}});
                    setImmediate(() => console.log(JSON.stringify([sent, results.hidden, message])));
                """ % key))

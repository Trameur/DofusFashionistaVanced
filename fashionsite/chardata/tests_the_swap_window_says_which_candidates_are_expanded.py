# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The name toggles the same details as a click anywhere on the heading or warning."""
import re

from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts
from chardata.tests_the_setup_stylesheet_support import declared, stylesheet


class SwapDisclosureTests(SimpleTestCase):
    _node = scripts.FailedChangeTests._node

    def test_candidate_names_are_buttons_with_the_original_alignment_and_font(self):
        source = scripts._read('static', 'chardata', 'solution_popup.js')
        button = re.search(r'<button\b[^>]*class="item-exchange-name"[^>]*>%name%</button>', source)
        self.assertIsNotNone(button)
        self.assertIn('type="button"', button.group())
        self.assertIn('aria-expanded="true"', button.group())
        css = stylesheet('solution.css')
        for prop, value in [('font', 'inherit'), ('text-align', 'inherit'),
                            ('background', 'transparent'), ('border', '0'), ('padding', '0')]:
            self.assertEqual((value, False), declared(css, 'button.item-exchange-name', prop))

    def test_the_fourth_row_starts_closed_and_both_click_targets_keep_its_state_in_sync(self):
        source = scripts._read('static', 'chardata', 'solution_popup.js')
        functions = '\n'.join(scripts._function(source, name) for name in (
            'toggle_expand_header', 'toggle_expand_violate', 'populateSwitchDiv'))
        self.assertEqual(['true', 'true', 'true', 'false', 'true', 'false'], self._node(functions + """
            function row() {
                var details = {display: 'block', stop() { return this; },
                    css() { return this.display; },
                    slideToggle(ms, done) {
                        this.display = this.display === 'none' ? 'block' : 'none';
                        if (done) done();
                    }};
                var warning = {next: () => details, prev: () => [head], text: () => 'warning', css() {}};
                var head = {next: () => warning, expanded: 'true', warning,
                    find(name) { if (name === '.item-exchange-name') return this; },
                    attr(key, value) { if (key === 'aria-expanded') this.expanded = value; },
                    state() { return this.expanded === String(details.display !== 'none')
                                     ? this.expanded : 'wrong'; }};
                return head;
            }
            var heads = [row(), row(), row(), row()];
            function $(target) {
                if (typeof target !== 'string') return target;
                var list = target === '.item-exchange-header' ? heads : heads.map(h => h.warning);
                list.click = fn => list.forEach(el => el.click = fn);
                return list;
            }
            $.each = (list, fn) => list.forEach((v, i) => fn(i, v));
            $.post = (url, data, ok) => { ok({}); return {fail() {}}; };
            var apiBase = '', popupInventoryOnly = false, popupSourceFilter = '';
            function getStatFiltersPayload() { return []; }
            function popupDracoruneVariantsOn() {}
            function popupSetBonusesOn() {}
            function populateItems() {}
            function setPage() {}
            populateSwitchDiv('hat', 1, {}, 7);
            var states = heads.map(h => h.state());
            heads[3].click();
            states.push(heads[3].state());
            heads[3].warning.click();
            states.push(heads[3].state());
            console.log(JSON.stringify(states));"""))

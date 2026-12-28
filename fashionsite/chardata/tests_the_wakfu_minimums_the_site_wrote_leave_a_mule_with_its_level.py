# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The minimums the site wrote for a damage build follow the level after a switch to the mule."""
import json
import re
from html import unescape

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts
from chardata import wakfu_build_options as options
from chardata.wakfu_form_for_tests import wakfu_form
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char

LEVEL = 200
LOW = min(options.STARTING_MINIMUMS) - 1


class MuleMinimumsTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        page = options.starting_minimums(LEVEL)
        self.char = make_char(self.owner, level=LEVEL, preset='mule', elements=(),
                              minimums={**page, 'wp': 6}, proposed=tuple(sorted(page)))
        self.page = {key: str(value) for key, value in page.items()}

    def fields(self, levels, role='mule', typed=''):
        """The minimum fields of the settings page after each level typed."""
        html = self.client.get(self.path('project')).content.decode('utf-8')
        data = {name: unescape(re.search(r'data-%s=(["\'])(.*?)\1' % name, html).group(2))
                for name in ('by-level', 'stored', 'followed')}
        source = scripts._read('static', 'chardata', 'wakfu-setup.js')
        block = source[source.index('    var starting = document'):source.index("    form.addEventListener('change'")]
        return scripts.FailedChangeTests._node(self, """
            var level = {value: '%d'}, hidden = {}, inputs = %s, role = %s;
            var nodes = {'wk-level': level, 'wk-starting-minimums': {dataset: {
                byLevel: %s, stored: %s, followed: %s, storedLevel: '%d'}}};
            var document = {getElementById: function(id) { return nodes[id]; }};
            var form = {querySelector: function(name) {
                var key = /min_(\\w+)/.exec(name);
                return key ? inputs[key[1]] : hidden;
            }};
            function checked() { return role; }
            %s
            var seen = %s.map(function(one) {
                level.value = String(one);
                proposeMinimums();
                return [String(inputs.ap.value), String(inputs.mp.value)];
            });
            console.log(JSON.stringify(seen));""" % (
                LEVEL, json.dumps({key: {'value': typed or value} for key, value in self.page.items()}),
                json.dumps(role), *(json.dumps(data[name]) for name in ('by-level', 'stored', 'followed')),
                LEVEL, block, json.dumps(levels)))

    def test_the_page_empties_them_at_a_new_level_and_gives_them_back_at_the_stored_one(self):
        written = [self.page['ap'], self.page['mp']]
        self.assertEqual([['', ''], written], self.fields([LOW, LEVEL]))

    def test_a_typed_value_stays(self):
        self.assertEqual([['3', '3']], self.fields([LOW], typed='3'))

    def test_the_saved_build_keeps_only_the_minimum_the_player_typed(self):
        form = wakfu_form(level=str(LOW), role='mule', element=None, minimums_level=str(LOW),
                          min_wp='6')
        self.assertEqual(302, self.client.post(self.path('saveproject'), form).status_code)
        saved = self.choices()
        self.assertEqual(({'wp': 6}, ()), (saved.minimums, saved.proposed))

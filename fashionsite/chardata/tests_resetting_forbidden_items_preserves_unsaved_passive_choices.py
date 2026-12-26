import re

from django.test import TestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class ForbiddenItemsResetTests(TestCase):

    def test_reset_restores_the_item_but_keeps_the_passive_and_its_change_marker(self):
        source = _read('static', 'chardata', 'setup.js')
        restore = re.search(r'window.setupMoreDofusRestore = function\(saved\).*?\n        \};', source, re.S)
        result = run_script(self, """
var table = {levels: {orb: 12, passive_42: 15}, passives: ['passive_42'],
             groups: [['dofus', ['orb']], ['passives', ['passive_42']]]};
var baseline = {orb: 'on', passive_42: null}, current = {orb: 'on', passive_42: 'on'};
var pendingDofus = new Set(['orb']), pendingGroups = ['dofus'], changed;
var $section = {find: function() { return {text: function() {}}; }};
$.each = function(values, fn) { Object.keys(values).forEach(function(key) { fn(key, values[key]); }); };
function shownValues(values) { return values; }
function read() { return Object.assign({}, current); }
function write(values) { Object.assign(current, values); }
function showChanges() { changed = setupMoreChanged(table.groups, baseline, read()); }
""" + restore.group(0) + """
window.setupMoreDofusRestore({values: {orb: null, passive_42: null}});
return [current, baseline, changed];
""")
        self.assertEqual([{'orb': None, 'passive_42': 'on'}, {'orb': None, 'passive_42': None},
                          ['passives']], result)

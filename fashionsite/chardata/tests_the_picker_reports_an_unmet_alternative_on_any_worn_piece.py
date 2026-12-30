import json
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase

from chardata import item_exchange, tests_a_failed_theme_or_swap_box_change_is_said as scripts
from fashionistapulp.modelresult import ModelResult
from fashionistapulp.structure import set_current_game_version


class PickerConditionTests(TestCase):

    _node = scripts.FailedChangeTests._node

    def test_changing_a_hat_checks_both_branches_on_the_ring(self):
        set_current_game_version('dofus2')
        self.addCleanup(set_current_game_version, 'dofus3')
        result = ModelResult({})
        ring = SimpleNamespace(id=2, slot='ring1', item_added=True, localized_name='Storm loop',
                               or_conditions=((('ap', True, 11),), (('mp', True, 5),)))
        hat = SimpleNamespace(id=1, slot='hat', item_added=True, type=3, transcendence_rune=None)
        result.item_list = [hat, ring]
        with patch.object(item_exchange, 'get_solution', return_value=result), \
                patch.object(item_exchange, 'get_min_stats_digested_by_key', return_value={}), \
                patch.object(result, 'switch_item'), patch.object(result, 'get_all_project_violations', return_value=[]), \
                patch('fashionistapulp.modelresult.or_conditions_text', return_value='AP < 12 or MP < 6'):
            for ap, mp, expected in ((11, 6, []), (12, 5, []), (12, 6, [('Storm loop', 'or')])):
                result.stats_total = {'ap': ap, 'mp': mp}
                violations = item_exchange.check_if_violates(hat, 'hat', object())
                self.assertEqual(expected, [(one.item_name, one.condition_type) for one in violations])

    def test_the_popup_names_the_piece_and_both_alternatives(self):
        source = scripts._read('static', 'chardata', 'solution_popup.js')
        popup = scripts._function(source, 'popupRowKey') + '\n' + scripts._function(source, 'setItemViolations')
        violation = dict(condition_type='or', item_name='Storm loop', stat_name='AP < 12 or MP < 6',
                         is_red=True, cant_equip=False)
        shown = self._node(popup + """
            function gettext(text) { return text; }
            function interpolate(text, data) {
                return text.replace('%(item)s', data.item).replace('%(condition_text)s', data.condition_text);
            }
            var $ = {each: function(rows, fn) { rows.forEach(function(one, i) { fn(i, one); }); }};
            var apiBase = '', violations = """ + json.dumps({'8': [violation]}) + """;
            var log = console.log;
            console.log = function() {};
            log(JSON.stringify(setItemViolations({id: 8}, violations, 3)));
        """)
        self.assertIn('Storm loop', shown)
        self.assertIn('AP < 12 or MP < 6', shown)

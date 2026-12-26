import json
import shutil
import subprocess
from unittest import mock

from django.test import TestCase

from chardata import spell_combo, spells_view
from chardata.tests_a_caster_state_lends_the_casts_made_after_it_is_put import _cast
from chardata.tests_a_duel_reads_the_same_function_both_ways import fake_build
from chardata.tests_the_compare_page_and_the_spell_table_hit_alike import _between
from chardata.turn_reach import DEALT_AT, MELEE, MIXED, RANGED, at_reach
from fashionistapulp.structure import set_current_game_version


class BuffedReachTests(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        self.near = _cast('Tap', 3, 30)
        self.far = _cast('Beam', 3, 30)
        self.near.reach, self.far.reach = 1, 5

    def _card(self, reach, equipment):
        char, solution = fake_build('dofus3', 1, 'Torch', 'Test', dict(equipment, str=900))
        solution.items = {}
        casts = [self.near, self.far]
        with mock.patch.object(spells_view, 'turn_reach', return_value=reach), \
                mock.patch.object(spells_view, 'turn_distance', return_value=2), \
                mock.patch.object(spells_view, 'get_damage_spells_for_version',
                                  return_value={'Test': [cast.spell for cast in casts]}), \
                mock.patch.object(spell_combo, 'castable_spells', return_value=casts):
            return spells_view._reach_percents(char, solution, 'dofus3', {}), solution.get_stats_total()

    def test_zero_on_the_build_keeps_the_stat_only_for_ranks_in_reach(self):
        self.assertEqual({'Tap': ['permedam'], 'Beam': [0]}, self._card(MELEE, {})[0])
        self.assertEqual({'Tap': [0], 'Beam': ['perrandam']}, self._card(RANGED, {})[0])
        self.assertEqual({}, self._card(MIXED, {})[0])

    def test_ticking_and_clearing_a_buff_changes_only_matching_immediate_hits(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('node is not installed')
        source = ''.join(_between('spells.html', start, end) for start, end in (
            ('getBestElementKey', 'getStatKeyForElement'),
            ('whatRowWaitsFor', 'aggregatesWithRowsThatAlwaysLand'),
            ('getBuffScaling', 'formatStackOptionLabel'),
            ('recalculateBuffsForSpell', 'range')))
        for reach, cast, base in ((RANGED, self.far, 0), (MELEE, self.near, 10)):
            stat = DEALT_AT[reach]
            ranks, stats = self._card(reach, {stat: base})
            expected = []
            for added in (20, 0):
                own = at_reach(dict(stats, **{stat: base + added}), reach, 'dofus3')
                burst, _ = spell_combo.one_cast_damage(own, cast, game_version='dofus3', reach=reach)
                expected.append([round(burst), 300, 300, 300])
            values = 'var charStats = %s, ranks = %s, stat = %s;\n' % (
                json.dumps(stats), json.dumps(ranks.get(cast.name, [])), json.dumps(stat))
            with self.subTest(reach=reach):
                result = subprocess.run([node, '-'], input=values + source + _CARD, capture_output=True,
                                        text=True, check=True, timeout=10)
                self.assertEqual(expected, json.loads(result.stdout))


_CARD = """
var $ = {extend: Object.assign, each(items, visit) {
    Object.keys(items).forEach(key => visit(key, items[key]));
}};
var buffsForSpell = {}, comboBoosts = {}, spellLevel = {Lift: 0}, buffState = {};
var NON_DAMAGE_ELEMENTS = {}, HEAL_ROUNDING = 'none';
var other = stat === 'permedam' ? 'perrandam' : 'permedam';
var buff = {name: 'Lift', non_crit_dams: [[{element: 'buff_' + stat, min_dam: 20, max_dam: 20},
                                          {element: 'buff_' + other, min_dam: 50, max_dam: 50}]]};
var spell = {type: 'spell', reach_percent: ranks, delayed: {1: 'later'}, conditional: {2: 'trap'}};
var hit = {element: 'earth', min_dam: 30, max_dam: 30};
var rows = [hit, hit, hit, Object.assign({heals: true}, hit)];
console.log(JSON.stringify(['n1', 'n0'].map(function(value) {
    buffState.Lift = value;
    recalculateBuffsForSpell(buff);
    return calculateFinalDamage(spell, rows, false, 0).map(row => row.max_dam);
})));
"""

from unittest import skipUnless

from django.test import TestCase

from chardata.node_for_tests import NODE, run_node
from chardata.spells_view import _create_spell_web_digest
from chardata.tests_the_compare_page_and_the_spell_table_hit_alike import BASE, _between
from fashionistapulp.dofus_constants import EARTH, Effects, Spell

HARNESS = """
var data = JSON.parse(process.argv[2]);
var $ = {extend: Object.assign, each: function (items, run) { items.forEach((v, i) => run(i, v)); }};
var NON_DAMAGE_ELEMENTS = {}, HEAL_ROUNDING = 'none';
function getTotalStats() { return data.stats; }
eval(process.argv[1]);
var hits = calculateFinalDamage(data.spell, data.rows, data.critical, 0);
console.log(JSON.stringify(hits.map(hit => [hit.min_dam, hit.max_dam])));
"""

COMPARE = """
var data = JSON.parse(process.argv[2]);
var $ = {extend: Object.assign, each: function (items, run) { items.forEach((v, i) => run(i, v)); }};
var COMPARE_HEAL_ROUNDING = 'none', COMPARE_NON_DAMAGE_ELEMENTS = {};
eval(process.argv[1]);
console.log(JSON.stringify(data.traps.map(traps => summarizeCompareHits(
    {type: 'spell', trap_rows: traps, conditional: {}, delayed: {}}, data.rows, false, data.stats, null, null, '').avg)));
"""


@skipUnless(NODE, 'node is not installed')
class TrapCardTests(TestCase):

    def test_only_the_trap_and_its_other_face_gain_power_and_flat_damage(self):
        source = ''.join(_between('spells.html', start, end) for start, end in (
            ('getBestElementKey', 'getTotalStats'), ('calculateFinalDamage', 'getStatKeyForElement'),
            ('whatRowWaitsFor', 'aggregatesWithRowsThatAlwaysLand')))
        rows = [['20-40']] * 6
        spell = Spell('Mist Field', [1], Effects(rows, rows, [EARTH] * 6,
                                              heals=[False] * 5 + [True]),
                      aggregates=[('Trap damage', [2])], casting={'ap': [3]},
                      conditional={1: 'trap', 2: 'target_in_a_state', 3: 'trap_then_later_turn',
                                   4: 'trap_damage', 5: 'trap'})
        stats = dict(BASE, dam=2, trapdamper=25, trapdam=7, cridam=3, heals=5)
        for version in ('retro', 'retrobeta', 'touch', 'touchbeta', 'dofus2', 'dofus3', 'beta'):
            digest = _create_spell_web_digest(spell, version, 100)
            for critical in (False, True):
                with self.subTest(version=version, critical=critical):
                    hits = digest['crit_dams' if critical else 'non_crit_dams'][0]
                    shown = run_node(HARNESS, source, {
                        'stats': stats, 'critical': critical, 'rows': [vars(hit) for hit in hits],
                        'spell': {'type': 'spell', 'trap_rows': digest.get('trap_rows', [])}})
                    bonus = 3 if critical else 0
                    plain = [22 + bonus, 42 + bonus]
                    trap = [34 + bonus, 59 + bonus]
                    self.assertEqual([plain, trap, trap, trap, plain, [25, 45]], shown)

    def test_the_compare_page_adds_the_same_bonuses(self):
        source = (_between('compare_sets.html', 'getCompareNumber', 'summarizeCompareHits')
                  + _between('compare_sets.html', 'summarizeCompareHits', 'compareStatsForSpell'))
        row = {'element': 'earth', 'min_dam': 20, 'max_dam': 40, 'heals': False}
        shown = run_node(COMPARE, source, {
            'rows': [row, row], 'traps': [None, [1], [0, 1]],
            'stats': dict(BASE, dam=2, trapdamper=25, trapdam=7)})
        self.assertEqual([64, 79, 93], shown)

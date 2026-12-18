# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The compare page's script hits and heals as the spell table's script does, both run under node on invented stats."""
import json
import os
import re
import shutil
import subprocess
import tempfile

from django.test import SimpleTestCase

TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata')

_DRIVER = r"""
global.$ = {
  each: function (items, callback) {
    var keys = Array.isArray(items) ? items.map(function (_v, i) { return i; }) : Object.keys(items);
    for (var i = 0; i < keys.length; i++) {
      if (callback.call(items[keys[i]], keys[i], items[keys[i]]) === false) break;
    }
  }
};
var vm = require('vm');
global.getTotalStats = function (spell) { return spell.stats; };
vm.runInThisContext(table);
vm.runInThisContext(compare);
console.log(JSON.stringify(cases.map(function (probe) {
  global.HEAL_ROUNDING = global.COMPARE_HEAL_ROUNDING = probe.rounding;
  var hit = {heals: probe.heals, element: probe.element, min_dam: probe.roll, max_dam: probe.roll};
  var spell = {type: probe.type, stats: probe.stats};
  return [calculateFinalDamageValue(hit, probe.crit, true, spell),
          calculateCompareDamageValue(hit, probe.crit, true, spell, probe.stats)];
})));
"""

BASE = {'str': 0, 'int': 0, 'cha': 0, 'agi': 0, 'pow': 0, 'powweap': 0, 'dam': 0, 'cridam': 0, 'neutdam': 0,
        'earthdam': 0, 'firedam': 0, 'waterdam': 0, 'airdam': 0, 'heals': 0, 'final': 0, 'negfinal': 0,
        'finalheals': 0, 'perweadam': 0, 'perspedam': 0}
STATS = (
    dict(BASE, finalheals=15),
    dict(BASE, str=120, int=873, cha=64, agi=22, pow=140, powweap=60, dam=31, firedam=48, cridam=25, heals=37,
         finalheals=15, final=12, perweadam=9, perspedam=7),
    dict(BASE, str=401, int=-85, cha=977, agi=-3, pow=-40, powweap=20, dam=12, waterdam=66, heals=112,
         finalheals=23, negfinal=10),
)


def _between(name, first, after):
    with open(os.path.join(TEMPLATES, name), encoding='utf-8') as handle:
        text = handle.read()
    found = re.search(r'^[ ]*function %s\b.*?(?=^[ ]*function %s\b)' % (first, after), text, re.S | re.M)
    assert found
    return found.group(0)


def _both(testcase, cases):
    node = shutil.which('node')
    if node is None:
        testcase.skipTest('node is not installed')
    with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
        handle.write('var table = %s;\nvar compare = %s;\nvar cases = %s;\n%s' % (
            json.dumps(_between('spells.html', 'getBestElementKey', 'getTotalStats')),
            json.dumps(_between('compare_sets.html', 'getCompareNumber', 'summarizeCompareHits')),
            json.dumps(cases), _DRIVER))
        name = handle.name
    try:
        done = subprocess.run([node, name], capture_output=True, text=True, encoding='utf-8')
    finally:
        os.unlink(name)
    testcase.assertEqual(done.returncode, 0, done.stderr[-800:])
    return json.loads(done.stdout)


def _case(**given):
    return dict({'rounding': 'float32', 'heals': False, 'element': 'fire', 'roll': 37, 'type': 'spell',
                 'crit': False, 'stats': STATS[0]}, **given)


class TheComparePageAndTheSpellTableHitAlikeTest(SimpleTestCase):

    def test_every_roll_reads_the_same_on_both_pages(self):
        cases = [_case(rounding=rounding, heals=heals, element=element, roll=roll, type=kind, crit=crit, stats=stats)
                 for rounding in ('integer', 'float32', 'none', '') for heals in (False, True)
                 for element in ('neut', 'earth', 'fire', 'water', 'air', 'best') for roll in (1, 21, 105)
                 for kind in ('spell', 'weapon') for crit in (False, True) for stats in STATS]
        for case, (table, compare) in zip(cases, _both(self, cases)):
            with self.subTest(**{key: case[key] for key in case if key != 'stats'}, stats=STATS.index(case['stats'])):
                self.assertEqual(table, compare)

    def test_final_heals_round_down_on_the_compare_page(self):
        self.assertEqual([[120, 120]], _both(self, [_case(heals=True, roll=105)]))

    def test_final_heals_change_nothing_where_the_version_has_none(self):
        self.assertEqual([[105, 105]], _both(self, [_case(heals=True, roll=105, rounding='none')]))

    def test_weapon_power_leaves_a_weapon_heal_alone(self):
        stats = dict(BASE, powweap=100)
        self.assertEqual([[100, 100]], _both(self, [_case(heals=True, roll=100, type='weapon', stats=stats)]))

    def test_a_negative_characteristic_takes_nothing_off_a_hit(self):
        stats = dict(BASE, int=-50, pow=-20)
        self.assertEqual([[100, 100]], _both(self, [_case(roll=100, stats=stats)]))

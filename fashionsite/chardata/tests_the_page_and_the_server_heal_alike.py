# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The spell table's script heals a roll as defense_turn.heal_of_roll does in each version with a sourced heal rule, run under node."""
import json
import os
import re
import shutil
import subprocess
import tempfile

from django.test import SimpleTestCase

from chardata import defense_turn
from fashionistapulp.game_versions import main_game

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'spells.html')

_DRIVER = r"""
var vm = require('vm');
global.$ = {
  each: function (items, callback) {
    var keys = Array.isArray(items) ? items.map(function (_v, i) { return i; }) : Object.keys(items);
    for (var i = 0; i < keys.length; i++) {
      if (callback.call(items[keys[i]], keys[i], items[keys[i]]) === false) break;
    }
  }
};
global.getTotalStats = function (spell) { return spell.stats; };
var out = cases.map(function (probe) {
  global.HEAL_ROUNDING = probe.rounding;
  vm.runInThisContext(source);
  var hit = {heals: true, element: probe.element, min_dam: probe.roll, max_dam: probe.roll};
  return calculateFinalDamageValue(hit, false, true, {type: 'spell', stats: probe.stats});
});
console.log(JSON.stringify(out));
"""

STATS = (
    {'str': 0, 'int': 0, 'cha': 0, 'agi': 0, 'heals': 0, 'finalheals': 15},
    {'str': 120, 'int': 873, 'cha': 64, 'agi': 22, 'heals': 37, 'finalheals': 15},
    {'str': 401, 'int': 12, 'cha': 977, 'agi': 3, 'heals': 112, 'finalheals': 23},
    {'str': 0, 'int': 250, 'cha': 0, 'agi': 640, 'heals': 9, 'finalheals': 7},
    {'str': 55, 'int': 55, 'cha': 55, 'agi': 55, 'heals': 0, 'finalheals': 0},
)
ROLLS = (1, 13, 21, 37, 105, 299)
ELEMENTS = ('fire', 'water', 'earth', 'air', 'best')


def _source():
    with open(TEMPLATE, encoding='utf-8') as handle:
        text = handle.read()
    found = re.search(r'^[ ]*function getBestElementKey\b.*?(?=^[ ]*function getTotalStats\b)', text, re.S | re.M)
    assert found
    return found.group(0)


def _page_heals(testcase, cases):
    node = shutil.which('node')
    if node is None:
        testcase.skipTest('node is not installed')
    with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
        handle.write('var source = %s;\nvar cases = %s;\n%s' % (json.dumps(_source()), json.dumps(cases), _DRIVER))
        name = handle.name
    try:
        done = subprocess.run([node, name], capture_output=True, text=True, encoding='utf-8')
    finally:
        os.unlink(name)
    testcase.assertEqual(done.returncode, 0, done.stderr[-800:])
    return json.loads(done.stdout)


class ThePageAndTheServerHealAlikeTest(SimpleTestCase):

    def test_every_roll_heals_the_same_on_the_page_and_on_the_server(self):
        for version in defense_turn.VERSIONS:
            cases = [{'rounding': defense_turn.heal_rounding(version), 'element': element, 'roll': roll,
                      'stats': stats}
                     for stats in STATS for roll in ROLLS for element in ELEMENTS]
            page = _page_heals(self, cases)
            server = [defense_turn.heal_of_roll(case['roll'], case['stats'], case['element'], version)
                      for case in cases]
            with self.subTest(version=version):
                self.assertEqual(server, page)

    def test_a_roll_of_105_with_15_final_heals_heals_120_where_the_game_has_final_heals(self):
        stats = dict(STATS[0])
        for version in defense_turn.VERSIONS:
            healed = 105 if main_game(version) in ('touch', 'retro') else 120
            case = {'rounding': defense_turn.heal_rounding(version), 'element': 'fire', 'roll': 105, 'stats': stats}
            with self.subTest(version=version):
                self.assertEqual([healed], _page_heals(self, [case]))
                self.assertEqual(healed, defense_turn.heal_of_roll(105, stats, 'fire', version))

    def test_a_version_without_a_heal_rule_keeps_the_rounding_of_the_table(self):
        case = {'rounding': '', 'element': 'fire', 'roll': 105, 'stats': dict(STATS[0])}
        self.assertEqual([121], _page_heals(self, [case]))
        self.assertIsNone(defense_turn.heal_rounding('wakfu'))

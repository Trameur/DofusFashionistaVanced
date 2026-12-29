# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Each build's spell and weapon rows on the compare page take the % melee or ranged its spell cards take."""
import json
import pickle
import subprocess
from types import SimpleNamespace
from unittest import skipUnless

from django.test import TestCase
from django.utils import translation

from chardata import compare_sets_view, spells_view
from chardata.models import Char
from chardata.node_for_tests import NODE
from chardata.tests_the_compare_page_and_the_spell_table_hit_alike import _between
from chardata.turn_reach import DEALT_AT, MELEE, MIXED, OPTION, RANGED, turn_reach
from fashionistapulp.structure import get_structure, set_current_game_version

STATS = {'str': 310, 'int': 420, 'cha': 260, 'agi': 510, 'pow': 60, 'dam': 13, 'airdam': 9, 'permedam': 15,
         'perrandam': 20, 'hp': 3400, 'range': 0}

PAGES = """
var $ = {extend: Object.assign, each: function (items, run) {
    if (Array.isArray(items)) { items.forEach((v, i) => run(i, v)); }
    else { Object.keys(items || {}).forEach(k => run(k, items[k])); }
}};
var NON_DAMAGE_ELEMENTS = {}, COMPARE_NON_DAMAGE_ELEMENTS = {}, HEAL_ROUNDING = 'none', COMPARE_HEAL_ROUNDING = 'none';
var COMPARE_LEVEL_TO_ELEMENT = ['N', 'E', 'F', 'W', 'A'];
var compareSpellDigestsByChar = {}, compareWeaponDigests = asked.weapons, compareReachPercents = asked.reaches;
var compareSpellsByKey = {};
asked.digests.forEach(spell => { compareSpellsByKey[spell.compare_key] = spell; });
function getTotalStats() { return asked.stats; }
eval(asked.source);
console.log(JSON.stringify(Object.keys(asked.percents).map(function (id) {
    var row = {};
    asked.digests.forEach(function (shared) {
        var level = shared.level.length - 1, hits = (shared.non_crit_dams || {})[level] || [];
        var card = Object.assign({}, shared, {reach_percent: asked.percents[id][shared.canonical]});
        var direct = calculateFinalDamage(card, hits, false, level).filter((hit, i) => !hit.heals
            && hit.element.indexOf('buff') === -1 && !whatRowWaitsFor(card, i, false));
        var compared = summarizeCompareSpell(getCompareSpellForRow(shared.compare_key, id), asked.stats, 200);
        var faces = shared.scored && shared.scored.non_crit[String(level)];
        if (hits.length === 1 && direct.length === 1 && !hits[0].drawn && !faces && !shared.hp_share) {
            row[shared.canonical] = [Math.round((direct[0].min_dam + direct[0].max_dam) / 2), compared.normalAvg];
        }
    });
    return row;
})));
"""


def _build(pk, reach):
    solution = SimpleNamespace(items={}, item_list=[])
    char = Char(pk=pk, name='Build %d' % pk, char_name='', level=200, char_class='Ecaflip', game_version='dofus3',
                options=pickle.dumps({OPTION: reach}))
    return compare_sets_view._CompareBuild(pk, char, solution, '', False, False), solution


class ComparedReachTests(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        translation.activate('en')
        self.addCleanup(translation.deactivate)
        self.stats = dict({stat.key: 0 for stat in get_structure('dofus3').get_stats_list()}, **STATS)

    def _context(self, builds, spell_class='Ecaflip'):
        request = SimpleNamespace(game_version='dofus3', GET={'spell_class': spell_class})
        for _char, solution in builds:
            solution.get_stats_total = lambda: dict(self.stats)
        return compare_sets_view._build_spell_preview_context(
            request, [char for char, _solution in builds], {char.pk: solution for char, solution in builds})

    @skipUnless(NODE, 'node is not installed')
    def test_each_row_reads_as_the_card_of_the_build_does(self):
        builds = [_build(1, MIXED), _build(2, MELEE), _build(3, RANGED)]
        source = ''.join(_between('spells.html', *names) for names in (
            ('getBestElementKey', 'getTotalStats'), ('calculateFinalDamage', 'getStatKeyForElement'),
            ('whatRowWaitsFor', 'aggregatesWithRowsThatAlwaysLand')))
        source += ''.join(_between('compare_sets.html', *names) for names in (
            ('getCompareNumber', 'compareHpShareTipLines'), ('summarizeCompareHits', 'formatCompareSpellSummary'),
            ('getCompareSpellForRow', 'updateSpellPreview')))
        raised = set()
        for spell_class in ('Ecaflip', 'Cra'):
            context = self._context(builds, spell_class)
            percents = {str(build.pk): {name: ranks for name, ranks in spells_view._reach_percents(
                build.char, solution, 'dofus3', {}, spell_class).items() if isinstance(name, str)}
                for build, solution in builds}
            asked = json.dumps({
                'source': source, 'stats': self.stats, 'percents': percents, 'weapons': {},
                'digests': json.loads(context['spell_preview_digests_json']),
                'reaches': json.loads(context['reach_percents_json'])})
            done = subprocess.run([NODE, '-'], input='var asked = %s;\n%s' % (asked, PAGES), capture_output=True,
                                  text=True, encoding='utf-8', timeout=60)
            self.assertEqual(0, done.returncode, done.stderr[-800:])
            rows = json.loads(done.stdout)
            for (char, _solution), row in zip(builds, rows):
                for name, (card, compared) in row.items():
                    with self.subTest(spell=name, reach=turn_reach(char.char)):
                        self.assertEqual(card, compared)
            raised.update((spell_class, turn_reach(char.char)) for (char, _solution), row in zip(builds, rows)
                          if any(row[name][1] > rows[0][name][1] for name in row))
        self.assertEqual({('Ecaflip', MELEE), ('Ecaflip', RANGED), ('Cra', RANGED)}, raised)

    def test_a_reach_is_named_for_the_build_that_chose_it_and_the_class_shown(self):
        builds = [_build(1, MIXED), _build(2, RANGED)]
        for spell_class in ('Ecaflip', 'Cra'):
            context = self._context(builds, spell_class)
            reaches = json.loads(context['reach_percents_json'])
            self.assertEqual(['2'], list(reaches))
            self.assertEqual({DEALT_AT[RANGED]}, {stat for ranks in reaches['2'].values() for stat in ranks if stat})
            self.assertGreater(len(reaches['2']), 5)

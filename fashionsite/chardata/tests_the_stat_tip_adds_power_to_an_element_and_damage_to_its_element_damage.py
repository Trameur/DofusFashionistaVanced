# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The tip of an element stat adds Power to it, the tip of an element damage adds Damage, with the names the page's own rows carry."""
import json
import os
import pickle
import re
import shutil
import subprocess
import tempfile

from django.test import TestCase

LEVEL = 200

_DRIVER = r"""
var vm = require('vm');
var names = JSON.parse(namesJson);
var sandbox = {
  STAT_SOURCES: {}, SPELL_BUFFS: {}, STAT_GEAR_KINDS: {item: 1, set: 1, exo: 1}
};
sandbox.$ = function (selector) {
  var match = /data-stat-key="(\w+)"/.exec(selector);
  var node = {
    is: function () { return false; },
    first: function () { return node; },
    data: function (key) { return match ? names[match[1]] : undefined; }
  };
  return node;
};
sandbox.$.each = function (items, callback) {
  Object.keys(items).forEach(function (key) { callback(key, items[key]); });
};
vm.createContext(sandbox);
vm.runInContext(source, sandbox);
vm.runInContext('currentTotals = ' + totalsJson + ';', sandbox);
var result = {};
['str', 'int', 'cha', 'agi', 'earthdam', 'firedam', 'waterdam', 'airdam', 'neutdam', 'pow', 'dam', 'vit']
  .forEach(function (key) {
    result[key] = vm.runInContext('statTipLines(' + JSON.stringify(key) + ', false)', sandbox);
  });
console.log(JSON.stringify(result));
"""

_TOTALS = {'str': 500, 'int': 300, 'cha': 120, 'agi': -50, 'pow': 200,
           'earthdam': 40, 'firedam': 10, 'waterdam': 0, 'airdam': -5, 'neutdam': 25,
           'dam': 30, 'vit': 1000}


def _block(script, start):
    """The source from start up to the brace that closes the first brace opened after it."""
    begin = script.index(start)
    depth = 0
    for position in range(script.index('{', begin), len(script)):
        if script[position] == '{':
            depth += 1
        elif script[position] == '}':
            depth -= 1
            if depth == 0:
                return script[begin:position + 1]
    raise AssertionError('no closing brace after ' + start)


class TheStatTipSumsTests(TestCase):

    def _page(self, version):
        from django.contrib.auth.models import User
        from chardata.models import Char
        from fashionistapulp.modelresult import ModelResultMinimal
        from fashionistapulp.structure import set_current_game_version
        set_current_game_version(version)
        self.addCleanup(set_current_game_version, 'dofus3')
        owner = User.objects.create_user('tipsum_' + version, 'tipsum@test.local',
                                         'pw-42-solid')
        base_input = {
            'options': {'ap_exo': False, 'mp_exo': False},
            'origin': 'generated', 'char_level': LEVEL,
            'base_stats_by_attr': {'Vitality': 0, 'Wisdom': 0, 'Strength': 0,
                                   'Intelligence': 0, 'Chance': 0, 'Agility': 0},
            'locked_equips': {},
        }
        stats = {'vit': 0, 'wis': 0, 'str': 0, 'int': 0, 'cha': 0, 'agi': 0}
        self.client.force_login(owner)
        char = Char.objects.create(
            name='TipSum', char_name='tipsum', char_class='Sacrier',
            char_build='build', level=LEVEL,
            minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
            options=b'', inclusions=b'', exclusions=b'',
            minimal_solution=pickle.dumps(ModelResultMinimal({}, base_input, stats)),
            owner=owner, link_shared=True, game_version=version)
        prefix = '' if version == 'dofus3' else version + '/'
        page = self.client.get('/%ssolution/%d/' % (prefix, char.pk),
                               HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, page.status_code)
        return page.content.decode('utf-8')

    def _tips(self, version):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        html = self._page(version)
        names = dict(re.findall(r'data-stat-key="(\w+)" data-stat-name="([^"]*)"', html))
        scripts = [body for body in re.findall(r'<script\b[^>]*>(.*?)</script\b[^>]*>',
                                               html, re.S | re.I)
                   if 'function statTipLines' in body]
        self.assertEqual(1, len(scripts))
        script = scripts[0]
        source = '\n'.join([
            re.search(r'var STAT_PLUS_POWER = .*?;', script).group(0),
            re.search(r'var STAT_PLUS_DAMAGE = .*?;', script).group(0),
            'var currentTotals = {};',
            _block(script, 'function statTipLines'),
            _block(script, 'function statName')])
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8',
                                         delete=False) as handle:
            handle.write('var source = %s;\nvar namesJson = %s;\nvar totalsJson = %s;\n%s' % (
                json.dumps(source), json.dumps(json.dumps(names)),
                json.dumps(json.dumps(_TOTALS)), _DRIVER))
            path = handle.name
        try:
            done = subprocess.run([node, path], capture_output=True, text=True,
                                  encoding='utf-8')
        finally:
            os.unlink(path)
        self.assertEqual(done.returncode, 0, done.stderr[-800:])
        return names, json.loads(done.stdout)

    def _check(self, version):
        names, tips = self._tips(version)
        for key in ('str', 'int', 'cha', 'agi'):
            with self.subTest(version=version, stat=key):
                self.assertEqual(
                    [{'label': '%s + %s' % (names[key], names['pow']),
                      'value': _TOTALS[key] + _TOTALS['pow'], 'total': True}],
                    tips[key])
        for key in ('earthdam', 'firedam', 'waterdam', 'airdam', 'neutdam'):
            with self.subTest(version=version, stat=key):
                self.assertEqual(
                    [{'label': '%s + %s' % (names[key], names['dam']),
                      'value': _TOTALS[key] + _TOTALS['dam'], 'total': True}],
                    tips[key])
        for key in ('pow', 'dam', 'vit'):
            with self.subTest(version=version, stat=key):
                self.assertEqual([], tips[key])
        return names, tips

    def test_the_tip_carries_700_for_strength_and_70_for_earth_damage_on_dofus3(self):
        names, tips = self._check('dofus3')
        self.assertEqual(700, tips['str'][0]['value'])
        self.assertEqual(70, tips['earthdam'][0]['value'])

    def test_every_version_adds_power_and_damage_under_its_own_names(self):
        for version in ('dofus3', 'beta', 'touch', 'retro'):
            with self.subTest(version=version):
                self._check(version)

    def test_a_negative_total_is_summed_without_a_clamp(self):
        _names, tips = self._tips('dofus3')
        self.assertEqual(150, tips['agi'][0]['value'])
        self.assertEqual(25, tips['airdam'][0]['value'])

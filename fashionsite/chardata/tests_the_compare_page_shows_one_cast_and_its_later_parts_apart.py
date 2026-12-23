# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The spell rows of the comparison give the damage of one cast, and what waits for a recast, a later turn or a condition has a row of its own, on every spell of every version."""
import json
import os
import re
import shutil
import subprocess
import tempfile
from html.parser import HTMLParser

import jsonpickle
from django.contrib.auth.models import User
from django.test import TestCase

from chardata.compare_sets_view import _is_direct_damage_effect, _landing_and_waits
from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spells_view import _create_spell_web_digest
from chardata.tests_the_character_tab_of_the_target_picker import _make_build, _prefix
from fashionistapulp.structure import set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'touchbeta', 'retro', 'retrobeta')
IOPS_WRATH = "Iop's Wrath"
AMBUSH = 'Guet-Apens'

_DRIVER = r"""
var nodes = {};
function node() {
  var self = {
    said: '', kids: 0,
    html: function (value) { self.said = String(value); return self; },
    append: function () { self.kids += 1; return self; },
    addClass: function () { return self; }, removeClass: function () { return self; },
    ready: function () {}, is: function () { return false; }, val: function () { return 'final'; }
  };
  return self;
}
global.window = global;
global.document = {};
global.$ = function (selector) {
  if (selector && selector.row) {
    return {data: function (name) { return selector.row[name]; }};
  }
  if (selector === '.compare-spell-row') {
    return {each: function (callback) { rows.forEach(function (row) { callback.call({row: row}); }); }};
  }
  var cell = /^td\[name=(.+)\]$/.exec(selector);
  if (!cell) return node();
  nodes[cell[1]] = nodes[cell[1]] || node();
  return nodes[cell[1]];
};
$.each = function (items, callback) {
  var keys = Array.isArray(items) ? items.map(function (_v, i) { return i; }) : Object.keys(items || {});
  for (var i = 0; i < keys.length; i++) {
    if (callback.call(items[keys[i]], keys[i], items[keys[i]]) === false) break;
  }
};
$.extend = function (target) {
  for (var i = 1; i < arguments.length; i++) Object.assign(target, arguments[i]);
  return target;
};
$.ajaxSetup = function () {};
require('vm').runInThisContext(source);
"""
_EVERY_SPELL = """
console.log(JSON.stringify(cases.map(function (spell) {
  return [''].concat(spell.waits).map(function (wait) {
    var summary = summarizeCompareSpell(spell, {}, 200, 0, wait);
    return summary && [summary.normalAvg, summary.criticalAvg];
  });
})));
"""
_THE_PAGE = """
updateSpellPreview();
var out = {};
Object.keys(nodes).forEach(function (name) { out[name] = nodes[name].said; });
console.log(JSON.stringify(out));
"""


class _SpellRows(HTMLParser):

    def __init__(self, html):
        super().__init__()
        self.rows = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        found = {name[len('data-'):]: value for name, value in attrs if name.startswith('data-spell-')}
        if tag == 'tr' and found:
            if 'spell-wait' in found:
                found['spell-wait'] = int(found['spell-wait'])
            self.rows.append(found)


def _page_script(html):
    script, = [body for body in re.findall(r'<script\b[^>]*>(.*?)</script>', html, re.S)
               if 'var compareSpellDigests' in body]
    return script


def _half_up(value):
    return int(value + 0.5)


def _score(faces):
    """What the page writes of the faces a cast may land, with no stats: the strongest, by its average."""
    totals = [sum((effect.min_dam + effect.max_dam) / 2.0 for effect in face if not effect.heals)
              for face in faces if any(not effect.heals for effect in face)]
    return _half_up(max(totals)) if totals else None


def _landing(spell, digest, rank, crit, wait):
    """What the rows of this wait land in each face the spell can show for one cast."""
    ranks = spell.get_effects_digest()
    ranks = ranks.crit_dams if crit else ranks.non_crit_dams
    if rank >= len(ranks):
        return []
    scored = digest['scored']
    faces = ([list(range(len(ranks[rank])))] if scored is None
             else scored['crit' if crit else 'non_crit'].get(str(rank), []))
    kept = _rows_by_wait(spell, digest, rank, crit).get(wait, ())
    return [[ranks[rank][index] for index in face if index in kept] for face in faces]


def _rows_by_wait(spell, digest, rank, crit):
    ranks = spell.get_effects_digest()
    ranks = ranks.crit_dams if crit else ranks.non_crit_dams
    late = digest['delayed'] if not crit or digest['delayed_crit'] is None else digest['delayed_crit']
    rows = {}
    for index, effect in enumerate(ranks[rank] if rank < len(ranks) else []):
        if _is_direct_damage_effect(effect) and (effect.min_dam or effect.max_dam):
            wait = digest['conditional'].get(str(index)) or late.get(str(index)) or ''
            rows.setdefault(wait, set()).add(index)
    return rows


class TheComparePageShowsOneCastTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('owner', 'o@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)

    def _run(self, source, more, **given):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
            handle.write('var source = %s;\n' % json.dumps(source))
            for name, value in given.items():
                handle.write('var %s = %s;\n' % (name, jsonpickle.encode(value, unpicklable=False)))
            handle.write(_DRIVER + more)
        try:
            done = subprocess.run([node, handle.name], capture_output=True, text=True, encoding='utf-8')
        finally:
            os.unlink(handle.name)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        return json.loads(done.stdout)

    def _page(self, version, char_class, spell_name=''):
        set_current_game_version(version)
        pair = [_make_build(self.owner, version, name, char_class) for name in 'AB']
        page = self.client.get('%s/compare_sets/%d/%d/' % (_prefix(version), pair[0].pk, pair[1].pk),
                               {'spell_name': spell_name})
        self.assertEqual(200, page.status_code)
        return pair, page

    def test_each_row_holds_the_damage_of_its_own_wait_on_every_spell_of_every_version(self):
        _pair, page = self._page('dofus3', 'Iop')
        source = _page_script(page.content.decode('utf-8'))
        for version in VERSIONS:
            set_current_game_version(version)
            spells, digests = [], []
            for char_class, listed in sorted(get_damage_spells_for_version(version).items()):
                for spell in listed:
                    digest = _create_spell_web_digest(spell, version)
                    _lands, digest['waits'] = _landing_and_waits(spell, digest)
                    if digest['waits'] and spell.level_req[0] <= 200:
                        spells.append((char_class, spell, digest))
                        digests.append(digest)
            self.assertTrue(spells)
            for (char_class, spell, digest), shown in zip(spells, self._run(source, _EVERY_SPELL, rows=[], cases=digests)):
                rank = max(index for index, need in enumerate(spell.level_req) if need <= 200)
                expected = []
                for wait in [''] + digest['waits']:
                    pair = [_score(_landing(spell, digest, rank, critical, wait)) for critical in (False, True)]
                    expected.append(pair if any(value is not None for value in pair) else None)
                with self.subTest(version=version, char_class=char_class, spell=spell.name):
                    self.assertEqual(expected, shown)
                    self.assertNotIn(None, shown[1:])

    def test_a_recast_is_a_row_under_the_first_cast_and_not_a_part_of_it(self):
        pair, page = self._page('dofus3', 'Iop', IOPS_WRATH)
        first, later = page.context['spell_preview_rows']
        self.assertEqual((None, 0), (first['wait'], later['wait']))
        self.assertEqual((IOPS_WRATH, '', ''), (first['name'], first['label'], later['name']))
        self.assertIn('turns later', later['label'])
        html = page.content.decode('utf-8')
        cells = self._run(_page_script(html), _THE_PAGE, rows=_SpellRows(html).rows)
        spell = next(spell for spell in get_damage_spells_for_version('dofus3')['Iop'] if spell.name == IOPS_WRATH)
        now, then = [effect for effect in spell.get_effects_digest().non_crit_dams[-1] if _is_direct_damage_effect(effect)]
        for build in pair:
            for row, effect in ((first, now), (later, then)):
                shown = int(cells['spell_damage_%s_%d' % (row['cell'], build.pk)].split('<')[0])
                self.assertGreaterEqual(shown, effect.min_dam)
                self.assertLess(shown, now.min_dam + then.min_dam)
        self.assertTrue(cells['spell_damage_%s_diff' % later['cell']].startswith('0'))

    def test_a_spell_that_only_waits_names_each_wait_when_it_has_several(self):
        _pair, page = self._page('touch', 'Sram', AMBUSH)
        spell = next(spell for spell in get_damage_spells_for_version('touch')['Sram'] if spell.name == AMBUSH)
        digest = _create_spell_web_digest(spell, 'touch')
        lands, waits = _landing_and_waits(spell, digest)
        self.assertFalse(lands)
        rows = [row for row in page.context['spell_preview_rows'] if row['kind'] == 'spell']
        self.assertEqual(waits, [row['label'] for row in rows])
        self.assertEqual([0, 1], [row['wait'] for row in rows])
        self.assertEqual([digest['name'], ''], [row['name'] for row in rows])

    def test_a_spell_with_one_wait_and_nothing_else_keeps_its_single_row(self):
        for version in VERSIONS:
            for listed in get_damage_spells_for_version(version).values():
                for spell in listed:
                    lands, waits = _landing_and_waits(spell, _create_spell_web_digest(spell, version))
                    self.assertTrue(lands or waits)
        _pair, page = self._page('retro', 'Sram')
        self.assertEqual({''}, {row['label'] for row in page.context['spell_preview_rows']})
        cells = [row['cell'] for row in page.context['spell_preview_rows']]
        self.assertEqual(len(cells), len(set(cells)))

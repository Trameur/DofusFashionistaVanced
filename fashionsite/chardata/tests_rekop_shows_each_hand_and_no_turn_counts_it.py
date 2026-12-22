# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Rekop hits with the hand its caster holds: the page shows each hand's own hits, named in five languages, and no turn counts a hand nobody knows the odds of."""
import json
import os
import re
import shutil
import subprocess
import tempfile

from django.test import SimpleTestCase
from django.utils import translation

from chardata.spell_buffs import get_damage_spells_for_version

VERSIONS = ('dofus3', 'beta', 'dofus2')
MODERN = ('dofus3', 'beta')
REKOP = 12853
BEST = 'Hit in best element'
WORST = 'Hit in worst element'

# {state: [hits of the hand]}: 'each' lands one hit per element, 'best' and 'worst' in that element
PAIRS = {5675: 36, 5676: 24, 5677: 21, 5678: 21, 5679: 18, 5680: 15}
THREES = {5706: 18, 5707: 14, 5708: 10, 5709: 8}
FOURS = {5488: 20, 5487: 16, 5486: 12, 5485: 8, 5480: 14, 5533: 8}
FLUSHES = {5481: ('air', 14), 5482: ('water', 14), 5483: ('fire', 14), 5484: ('earth', 14)}
STRAIGHT = {5532: 54}


def _in_version(test, version):
    from fashionistapulp.structure import set_current_game_version
    test.addCleanup(set_current_game_version, 'dofus3')
    set_current_game_version(version)


def _rekop(version):
    return next(spell for spell in get_damage_spells_for_version(version)['Ecaflip']
                if spell.spell_id == REKOP)


def _groups(version):
    from chardata.spells_view import convert_aggregates
    digest = _rekop(version).get_effects_digest()
    return convert_aggregates(digest.aggregates, version, digest.non_crit_dams[-1])


class TheHandsTests(SimpleTestCase):

    def test_every_hand_lands_its_own_hits_and_no_other_row_is_left(self):
        for version in VERSIONS:
            spell = _rekop(version)
            rows = spell.get_effects_digest().non_crit_dams[-1]
            hands = {}
            label = None
            for name, indices in spell.aggregates:
                label = name or label
                state, _dash, kind = label[len('State '):].partition(' - ')
                hands.setdefault(int(state), {}).setdefault(kind, []).append(
                    [(rows[index].element, rows[index].min_dam) for index in indices])
            expected = {state: {'': [sorted([(element, hit) for element in ('air', 'earth', 'fire', 'water')])]}
                        for state, hit in FOURS.items()}
            expected.update({state: {'': [[(element, hit)] * 4]} for state, (element, hit) in FLUSHES.items()})
            several = dict.fromkeys(PAIRS, 2)
            several.update(dict.fromkeys(THREES, 3))
            several.update(dict.fromkeys(STRAIGHT, 1))
            for state, hit in list(PAIRS.items()) + list(THREES.items()) + list(STRAIGHT.items()):
                counts = {BEST: several[state]}
                if version == 'dofus2' and several[state] > 1:
                    counts = {BEST: 1, WORST: several[state] - 1}
                expected[state] = {kind: [[(element, hit)] * count
                                          for element in ('earth', 'fire', 'water', 'air')]
                                   for kind, count in counts.items()}
            found = {state: {kind: [sorted(face) for face in faces] if not kind else faces
                             for kind, faces in kinds.items()} for state, kinds in hands.items()}
            with self.subTest(version=version):
                self.assertEqual(expected, found)
                self.assertEqual(list(range(len(rows))),
                                 sorted(index for _label, indices in spell.aggregates for index in indices))

    def test_a_critical_hand_has_the_rows_of_the_normal_one(self):
        for version in VERSIONS:
            digest = _rekop(version).get_effects_digest()
            with self.subTest(version=version):
                self.assertEqual([row.element for row in digest.non_crit_dams[-1]],
                                 [row.element for row in digest.crit_dams[-1]])
                # The files give Pairs of Jacks and Queens 15 and 11 on a critical hit, every other hand more
                self.assertEqual({(15, 11)}, {(row.min_dam, critical.min_dam) for row, critical
                                              in zip(digest.non_crit_dams[-1], digest.crit_dams[-1])
                                              if critical.min_dam <= row.min_dam})


class NoTurnCountsAHandTests(SimpleTestCase):

    def test_rekop_is_in_no_turn_and_its_variant_still_is(self):
        from chardata.spell_combo import castable_spells
        for version in VERSIONS:
            _in_version(self, version)
            offered = {castable.spell_id for castable in castable_spells('Ecaflip', 200, version)}
            with self.subTest(version=version):
                self.assertNotIn(REKOP, offered)
                self.assertIn(29785, offered)

    def test_only_rekop_is_held_out_for_its_hand(self):
        for version in VERSIONS + ('touch', 'touchbeta', 'retro', 'retrobeta'):
            held = {spell.spell_id for spells in get_damage_spells_for_version(version).values()
                    for spell in spells if getattr(spell, 'held_hand', False)}
            with self.subTest(version=version):
                self.assertEqual({REKOP} if version in VERSIONS else set(), held)

    def test_the_comparison_of_builds_gives_it_no_value(self):
        from chardata.spells_view import _create_spell_web_digest
        for version in VERSIONS:
            _in_version(self, version)
            digest = _create_spell_web_digest(_rekop(version), version, 200)
            with self.subTest(version=version):
                self.assertEqual({'non_crit': {}, 'crit': {}, 'draw': False}, digest['scored'])


class ThePageNamesEveryHandTests(SimpleTestCase):

    def test_each_hand_is_named_in_five_languages(self):
        said = {'en': 'With Four Aces', 'fr': "Avec Carré d'As", 'es': None, 'pt': None, 'de': None}
        for version in VERSIONS:
            _in_version(self, version)
            seen = {}
            for language in said:
                with translation.override(language):
                    labels = [group[0] for group in _groups(version)]
                seen[language] = labels
                with self.subTest(version=version, language=language):
                    self.assertTrue(all(labels))
                    self.assertEqual(len(labels), len(set(labels)))
                    self.assertFalse([label for label in labels if '{' in label or 'State' in label])
                    if said[language]:
                        self.assertEqual(said[language], labels[0].replace('’', "'"))
            for language in ('fr', 'es', 'pt', 'de'):
                self.assertNotEqual(seen['en'], seen[language])

    def test_no_dofus2_state_keeps_the_link_the_client_wraps_its_name_in(self):
        from chardata.spell_reference import get_spell_states
        self.assertFalse([names for names in get_spell_states('dofus2').values()
                          for name in names.values() if '{spell' in name])

    def test_the_card_totals_the_hits_of_a_hand_in_the_element_the_build_lands(self):
        from chardata.spells_view import _create_spell_web_digest
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        page = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'spells.html')
        with open(page, encoding='utf-8') as handle:
            text = handle.read()
        source = '\n'.join(re.search(r'^    function %s\(.*?^    }' % name, text, re.S | re.M).group(0)
                           for name in ('indexOfLandedFace', 'membersOfFaces', 'landedMembers'))
        script = '''
global.$ = {each: function (items, callback) {
  items.forEach(function (item, key) { callback.call(item, key, item); }); }};
var worth = {earth: 5, fire: 50, water: 0, air: 7};
var hits = spell.non_crit_dams[spell.non_crit_dams.length - 1].map(function (hit) {
  return {element: hit.element, min_dam: hit.min_dam + worth[hit.element], max_dam: hit.max_dam + worth[hit.element]};
});
console.log(JSON.stringify(spell.aggregates.map(function (group) {
  var landed = group[1].map(function (row, at) { return at; });
  if (group[2]) {
    landed = landedMembers(membersOfFaces(group[3], group[1]), group[1].map(function (row) { return hits[row]; }), group[2]);
  }
  return landed.map(function (at) { return hits[group[1][at]].element; });
})));
'''
        for version in VERSIONS:
            _in_version(self, version)
            digest = _create_spell_web_digest(_rekop(version), version, 200)
            with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
                handle.write('var spell = %s;\n%s\n%s' % (json.dumps(digest, default=vars), source, script))
            try:
                done = subprocess.run([node, handle.name], capture_output=True, text=True, encoding='utf-8')
            finally:
                os.unlink(handle.name)
            with self.subTest(version=version):
                self.assertEqual(0, done.returncode, done.stderr[-800:])
                landed = json.loads(done.stdout)
                if version in MODERN:
                    self.assertEqual(['fire', 'fire'], landed[1])
                    self.assertEqual(['fire', 'fire', 'fire'], landed[2])
                else:
                    self.assertEqual([['fire'], ['water'], ['fire'], ['water', 'water']], landed[1:5])
        self.assertRegex(text, r"\(aggregates\[i\]\[3\] && damageInstances\.some\(")


class TheGeneratorReadsHandsTests(SimpleTestCase):

    def _entry(self, rows, critical=None):
        from chardata.tests import itemscraper_module
        generator = itemscraper_module('generate_damage_spells')
        return generator._held_hand_entry(
            {'ankama_id': REKOP, 'name_en': 'Rekop', 'description_fr': generator.HELD_HANDS[REKOP],
             'levels': [{'grade': 1, 'min_player_level': 1, 'effects': rows,
                         'critical_effects': rows if critical is None else critical}]}, [1], {})

    @staticmethod
    def _row(mask, element=1):
        return {'target_mask': mask, 'effect_element': element, 'triggers': 'I', 'dice': {'min': 8, 'max': 0},
                'effect_metadata': {'category': 2, 'description': {'en': 'damage'}}}

    def test_a_hit_under_no_hand_stops_it(self):
        self.assertEqual([('State 5488', [0])], self._entry([self._row('a,A,*E5488')]).aggregates)
        with self.assertRaisesRegex(SystemExit, 'not that of one hand'):
            self._entry([self._row('a,A,*E5488'), self._row('a,A')])

    def test_a_critical_hand_unlike_the_normal_one_stops_it(self):
        with self.assertRaisesRegex(SystemExit, 'critical hands'):
            self._entry([self._row('a,A,*E5488')], [self._row('a,A,*E5488', element=2)])

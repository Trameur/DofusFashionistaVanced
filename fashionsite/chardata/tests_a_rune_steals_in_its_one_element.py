# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Runification and Manifestation hit in the element of one rune, their four element rows the faces of one hit, each with its own buff; Runic Overcharge hits once per standing rune."""
import copy
import json
import os
import re
import shutil
import subprocess
import tempfile

from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_reference import get_spell_reference

VERSIONS = ('dofus3', 'beta')

RUNIFICATION = 13670
MANIFESTATION = 13710
RUNE_SPELLS = (RUNIFICATION, MANIFESTATION)
OVERCHARGE = 13724
FACES = [[0, 4], [1, 5], [2, 6], [3, 7]]
GIVEN = ('str', 'int', 'cha', 'agi')

BEST = 'Hit in best element'

# Ankama's words, lower case: one rune, and the rune's element
SAYS = {
    'one_rune': {'en': "triggers one of the caster's runes", 'fr': 'déclenche une rune du lanceur',
                 'es': 'activa una runa del lanzador', 'pt': 'aciona uma runa do lançador',
                 'de': 'löst eine rune des zaubernden aus'},
    'its_element': {'en': "based on the rune's element", 'fr': "selon l'élément de la rune",
                    'es': 'según el elemento de esta', 'pt': 'de acordo com o elemento dela',
                    'de': 'dem element der rune entsprechend'},
}


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_damage_spells')


def _in_version(test, version):
    from fashionistapulp.structure import set_current_game_version
    test.addCleanup(set_current_game_version, 'dofus3')
    set_current_game_version(version)


def _spell(version, spell_id):
    return next(spell for spell in get_damage_spells_for_version(version).get('Huppermage', [])
                if spell.spell_id == spell_id)


def _text(version, spell_id, language):
    for entry in get_spell_reference(version).get('Huppermage', []):
        if entry.get('id') == spell_id:
            text = (entry.get('description') or {}).get(language) or ''
            return text.replace('’', "'").lower()
    return ''


def _top_cast(spell):
    from chardata.spell_combo import Castable
    return Castable(spell, len(spell.level_req) - 1, False)


def _stats(version, **values):
    from fashionistapulp.structure import get_structure
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update(values)
    return stats


class TheFourStealsAreFacesOfOneTests(SimpleTestCase):

    def test_each_version_writes_the_steals_as_one_run_each_with_its_buff(self):
        for version in VERSIONS:
            for spell_id in RUNE_SPELLS:
                spell = _spell(version, spell_id)
                elements = list(spell.effects.elements)
                aggregates = list(spell.aggregates)
                with self.subTest(version=version, spell=spell.name):
                    self.assertEqual(['earth', 'fire', 'water', 'air'], elements[:4])
                    self.assertEqual(['buff_' + stat for stat in GIVEN], elements[4:])
                    self.assertEqual([(BEST, FACES[0])] + [('', face) for face in FACES[1:]],
                                     aggregates)

    def test_the_turn_lands_one_steal_the_caster_picks(self):
        from chardata.spell_combo import best_turn
        for version in VERSIONS:
            _in_version(self, version)
            for spell_id in RUNE_SPELLS:
                cast = _top_cast(_spell(version, spell_id))
                with self.subTest(version=version, spell=cast.name):
                    self.assertFalse(cast.random_draw)
                    self.assertEqual(4, len(cast.plain_alternatives))
                    for face in cast.plain_alternatives:
                        self.assertEqual(1, len(face))
                        self.assertTrue(face[0].steals)
                    stats = _stats(version, cha=800, pow=100)
                    total, _order = best_turn(stats, [cast], cast.cost, game_version=version)
                    alone = []
                    for face in cast.plain_alternatives:
                        one = copy.copy(cast)
                        one.plain_alternatives = one.alternatives = [face]
                        alone.append(best_turn(stats, [one], cast.cost,
                                               game_version=version)[0])
                    summed = copy.copy(cast)
                    summed.plain_alternatives = summed.alternatives = [
                        [face[0] for face in cast.plain_alternatives]]
                    self.assertAlmostEqual(max(alone), total, places=6)
                    self.assertLess(total, best_turn(stats, [summed], cast.cost,
                                                     game_version=version)[0])

    def test_the_table_shows_the_four_steals_as_one_line(self):
        from chardata.spells_view import convert_aggregates
        for version in VERSIONS:
            _in_version(self, version)
            for spell_id in RUNE_SPELLS:
                digest = _spell(version, spell_id).get_effects_digest()
                with self.subTest(version=version, spell=spell_id):
                    groups = convert_aggregates(digest.aggregates, version,
                                                digest.non_crit_dams[0])
                    self.assertEqual(1, len(groups))
                    self.assertEqual([row for face in FACES for row in face], groups[0][1])
                    self.assertEqual('best', groups[0][2])
                    self.assertEqual(FACES, groups[0][3])


class TheRunesElementGivesOneBuffTests(SimpleTestCase):

    def test_the_cast_raises_only_the_characteristic_of_the_face_it_lands(self):
        from chardata.spell_combo import settle_buffs
        for version in VERSIONS:
            _in_version(self, version)
            for spell_id in RUNE_SPELLS:
                cast = _top_cast(_spell(version, spell_id))
                for stat in GIVEN:
                    settle_buffs([cast], _stats(version, **{stat: 500}))
                    with self.subTest(version=version, spell=cast.name, best=stat):
                        self.assertEqual({stat: 50}, {key: value for key, value
                                                      in cast.buff_deltas(1).items() if value})

    def test_the_ticked_buff_raises_the_same_one_characteristic(self):
        from chardata.spell_combo import buffs_in_force
        for version in VERSIONS:
            _in_version(self, version)
            name = _spell(version, RUNIFICATION).name
            given = buffs_in_force('Huppermage', 200, version, {name: 'n6'},
                                   stats=_stats(version, cha=500, str=100))
            with self.subTest(version=version):
                self.assertEqual({'cha': 300}, {key: value for key, value in given.items() if value})


class RunicOverchargeHitsOncePerRuneTests(SimpleTestCase):

    def test_a_target_takes_the_hit_of_a_rune_of_each_element(self):
        from chardata.spell_combo import best_turn
        for version in VERSIONS + ('dofus2',):
            _in_version(self, version)
            cast = _top_cast(_spell(version, OVERCHARGE))
            total, _order = best_turn(_stats(version, agi=200), [cast], cast.cost,
                                      game_version=version)
            with self.subTest(version=version):
                self.assertAlmostEqual(10 + 10 + 10 + 30, total)

    def test_its_card_and_its_rows_speak_of_every_rune(self):
        for version in VERSIONS + ('dofus2',):
            spell = _spell(version, OVERCHARGE)
            with self.subTest(version=version):
                self.assertIn('runes', _text(version, OVERCHARGE, 'fr'))
                self.assertFalse(spell.aggregates)
                self.assertNotIn(OVERCHARGE, _generator().ONE_ELEMENT_FACES_BY_VERSION[version])


class TheDofus2RunesTests(SimpleTestCase):

    def test_the_cast_lands_the_damage_and_the_characteristic_of_the_runes_grade(self):
        from chardata.spell_combo import Castable, settle_buffs
        expected = {RUNIFICATION: [(5, 9, 30), (72, 12, 40), (139, 15, 50)],
                    MANIFESTATION: [(115, 12, 40), (182, 15, 50)]}
        _in_version(self, 'dofus2')
        for spell_id, ranks in expected.items():
            spell = _spell('dofus2', spell_id)
            self.assertEqual([level for level, _hit, _given in ranks], spell.level_req)
            self.assertEqual(4, spell.stacks)
            for rank, (_level, hit, given) in enumerate(ranks):
                cast = Castable(spell, rank, False)
                settle_buffs([cast], _stats('dofus2', cha=500))
                with self.subTest(spell=spell.name, rank=rank):
                    self.assertEqual([[(hit, hit, False)]] * 4, [
                        [(row.min_dam, row.max_dam, row.steals) for row in face]
                        for face in cast.plain_alternatives])
                    self.assertEqual({'cha': given}, {key: value for key, value
                                                      in cast.buff_deltas(1).items() if value})

    def test_a_rune_that_no_longer_lands_one_hit_stops_the_generator(self):
        generator = _generator()
        generator.RUNES_TRIGGERED = generator.RUNES_TRIGGERED_BY_VERSION['dofus2']
        cast = {'ankama_id': RUNIFICATION, 'type_name_en': 'Huppermage',
                'description_fr': generator.RUNES_TRIGGERED[RUNIFICATION],
                'levels': [{'grade': 1, 'min_player_level': 5, 'effects': []}]}
        placing = {'type_name_en': 'Huppermage', 'levels': [{'min_player_level': 1, 'effects': [
            {'effect_id': 2022, 'dice': {'min': 13665, 'max': 1}}]}]}
        rune = {'levels': [{'grade': 1, 'effects': []}]}
        with self.assertRaisesRegex(SystemExit, 'rune 13665 no longer lands one hit'):
            generator._runes_triggered(cast, {13666: placing, 13665: rune})


_PAGE = r'''
global.$ = {
  each: function (items, callback) {
    Object.keys(items).forEach(function (key) {
      callback.call(items[key], Array.isArray(items) ? Number(key) : key, items[key]);
    });
  },
  extend: Object.assign
};
var comboBoosts = {}, buffsForSpell = {other: [{stat: 'str', value: 9999}]};
var buffState = {}, spellLevel = {};
buffState[spell.name] = 'n6';
spellLevel[spell.name] = spell.non_crit_dams.length - 1;
function getBuffScalingForStat() { return null; }
function calculateFinalDamage(_spell, hits) {
  return hits.map(function (hit) {
    var raised = hit.element.indexOf('buff') == -1 ? stats[hit.element] || 0 : 0;
    if (hit.element == 'earth' && buffsForSpell.other) { raised += 9999; }
    return {element: hit.element, min_dam: hit.min_dam + raised, max_dam: hit.max_dam + raised};
  });
}
recalculateBuffsForSpell(spell);
console.log(JSON.stringify([buffsForSpell[spell.name], Object.keys(buffsForSpell).length]));
'''


class ThePageTicksOneBuffTests(SimpleTestCase):

    def test_the_page_gives_the_whole_buff_to_the_face_the_build_lands(self):
        from chardata.spells_view import _create_spell_web_digest
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        page = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            'templates', 'chardata', 'spells.html')
        with open(page, encoding='utf-8') as handle:
            text = handle.read()
        source = '\n'.join(
            re.search(r'^    function %s\(.*?^    }' % name, text, re.S | re.M).group(0)
            for name in ('indexOfLandedFace', 'membersOfFaces', 'landedMembers', 'buffAmount',
                         'calculateBuffValue', 'landedRowsUnbuffed', 'recalculateBuffsForSpell'))
        for version in VERSIONS:
            _in_version(self, version)
            digest = _create_spell_web_digest(_spell(version, RUNIFICATION), version, 200)
            with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8',
                                             delete=False) as handle:
                handle.write('var spell = %s;\nvar stats = {water: 50};\n%s\n%s' % (
                    json.dumps(digest, default=vars), source, _PAGE))
            try:
                done = subprocess.run([node, handle.name], capture_output=True, text=True,
                                      encoding='utf-8')
            finally:
                os.unlink(handle.name)
            with self.subTest(version=version):
                self.assertEqual(0, done.returncode, done.stderr[-800:])
                self.assertEqual([[{'stat': 'cha', 'value': 300}], 2], json.loads(done.stdout))


class AnkamasTextSaysOneRuneTests(SimpleTestCase):

    def test_in_five_languages_and_both_versions(self):
        for version in VERSIONS:
            for spell_id in RUNE_SPELLS:
                for rule, words in SAYS.items():
                    for language, said in words.items():
                        with self.subTest(version=version, spell=spell_id, rule=rule,
                                          language=language):
                            self.assertIn(said, _text(version, spell_id, language))

    def test_the_generator_quotes_the_card_of_each_version(self):
        generator = _generator()
        for version in VERSIONS:
            listed = generator.ONE_ELEMENT_FACES_BY_VERSION[version]
            for spell_id in RUNE_SPELLS:
                with self.subTest(version=version, spell=spell_id):
                    self.assertIn(listed[spell_id], _text(version, spell_id, 'fr'))
        for spell_id in RUNE_SPELLS:
            for listed in (generator.ONE_ELEMENT_FACES_BY_VERSION, generator.RUNES_TRIGGERED_BY_VERSION):
                self.assertIn(listed['dofus2'][spell_id], _text('dofus2', spell_id, 'fr'))

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Huppermage cast leaves an elemental state on the target: two of them combine into Power, and the casts reading one land nothing without it."""
import copy
from contextlib import ExitStack
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase
from django.utils.translation import override

from chardata import spell_combo, spells_view
from chardata.elemental_states import UNSURE, elements_by_cast, lift_at
from chardata.spell_combo import best_turn, castable_spells, one_cast_damage, same_turn, turn_tables
from chardata.targets import Target
from chardata.tests_a_duel_reads_the_same_function_both_ways import fake_build, turn_patches
from chardata.tests_the_panel_names_the_stats_it_leaves_out import LANGUES
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')
CLASS = 'Huppermage'
STATS = {'str': 400, 'int': 400, 'cha': 400, 'agi': 400, 'pow': 100, 'dam': 40, 'hp': 4000, 'ap': 12}
FIRE, EARTH, WATER, AIR = 'Sun Lance', 'Meteor', 'Glacier', 'Astral Blade'
TWICE_EARTH, TORRENT = 'Telluric Lances', 'Arcane Torrent'
DRAIN, JOURNEY, CYCLE, RUNES = 'Elemental Drain', 'Journey', 'Elemental Cycle', 'Runification'
PLAIN = -1


def _stats(version='dofus3', **wanted):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update(STATS, **wanted)
    return stats


def _turn(order, version='dofus3', level=200, **stats):
    """[damage] of these casts in this order, None when one cannot be made."""
    turn = same_turn(_stats(version, **stats), castable_spells(CLASS, level, version), 40,
                     [(name, 0) for name in order], game_version=version)
    return turn and [round(damage, 6) for _name, damage in turn]


def _place(order, version='dofus3', level=200):
    return elements_by_cast(castable_spells(CLASS, level, version), [(name, 0) for name in order])[-1]


class _Dofus3(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')


class TheCombinationsTests(_Dofus3):

    def test_two_elements_give_their_power_to_the_casts_after_them(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                alone, = _turn([WATER], version)
                raised, = _turn([WATER], version, pow=STATS['pow'] + 50)
                self.assertGreater(raised, alone)
                self.assertEqual(raised, _turn([FIRE, AIR, WATER], version)[-1])
                self.assertEqual(_turn([AIR], version), _turn([FIRE, AIR], version)[-1:])
                self.assertEqual([alone, alone], _turn([WATER, WATER], version))

    def test_a_combination_takes_the_states_off(self):
        twice, = _turn([WATER], pow=STATS['pow'] + 100)
        self.assertEqual(_turn([WATER], pow=STATS['pow'] + 50), _turn([FIRE, AIR, WATER])[-1:])
        self.assertEqual(twice, _turn([FIRE, AIR, WATER, AIR, WATER])[-1])

    def test_the_same_combination_gives_its_power_once(self):
        self.assertEqual(_turn([WATER], pow=STATS['pow'] + 50), _turn([FIRE, AIR, FIRE, AIR, WATER])[-1:])

    def test_fire_and_earth_raise_the_damage_the_target_takes(self):
        for version in VERSIONS:
            raised, = _turn([WATER], version, pow=STATS['pow'] + 50)
            for pair in ([FIRE, EARTH], [EARTH, FIRE]):
                with self.subTest(version=version, pair=pair):
                    self.assertAlmostEqual(raised * 1.15, _turn(pair + [WATER], version)[-1], places=5)

    def test_a_cast_putting_its_state_twice_leaves_it_after_combining(self):
        self.assertEqual(0, _place([AIR, EARTH])[0])
        place, made, _raising, _stolen = _place([AIR, TWICE_EARTH])
        self.assertEqual((_place([EARTH])[0], 1), (place, len(made)))

    def test_changing_the_state_lets_one_element_combine_with_itself(self):
        place, made, _raising, _stolen = _place([FIRE, CYCLE, FIRE])
        self.assertEqual((0, 1), (place, len(made)))
        self.assertIsNone(_turn([CYCLE]))
        self.assertIsNone(_turn([FIRE, AIR, CYCLE]))

    def test_a_state_nothing_tells_is_counted_as_none(self):
        place = _place([FIRE, RUNES])
        self.assertEqual(UNSURE, place[0])
        self.assertEqual([0.0], _turn([FIRE, RUNES, DRAIN])[-1:])
        self.assertEqual(place, _place([FIRE, RUNES, AIR, WATER]))

    def test_each_combination_raises_arcane_torrent(self):
        order = [FIRE, AIR, FIRE, AIR, TORRENT]
        spells = castable_spells(CLASS, 200, 'dofus3')
        cast, _seen = spell_combo.counter_views_by_cast(spells, [(name, 0) for name in order])[-1]
        self.assertEqual([(2 + 4, 2 + 4)] * 4, [(row.min_dam, row.max_dam) for row in cast.alternatives[0]])
        self.assertEqual(0, _place(order)[2])


class TheReadingCastsTests(_Dofus3):

    def test_they_land_nothing_on_a_target_in_no_state(self):
        for version in VERSIONS:
            for level in (60, 130, 200):
                for spell in (DRAIN, JOURNEY):
                    if spell not in [found.name for found in castable_spells(CLASS, level, version)]:
                        continue
                    with self.subTest(version=version, level=level, spell=spell):
                        self.assertEqual([0.0], _turn([spell], version, level))
                        self.assertGreater(_turn([AIR, spell], version, level)[-1], 0)

    def test_they_land_in_the_element_of_the_state(self):
        for spell, element in ((FIRE, 'int'), (EARTH, 'str'), (WATER, 'cha'), (AIR, 'agi')):
            other = 'agi' if element != 'agi' else 'str'
            for reading in (DRAIN, JOURNEY):
                with self.subTest(spell=spell, reading=reading):
                    plain = _turn([spell, reading])[-1]
                    self.assertGreater(_turn([spell, reading], **{element: 900})[-1], plain)
                    self.assertEqual(plain, _turn([spell, reading], **{other: 900})[-1])

    def test_the_drain_steals_before_it_hits_and_for_the_casts_after(self):
        for version in VERSIONS:
            for level, stolen in ((60, 60), (100, 120), (200, 200)):
                with self.subTest(version=version, level=level):
                    spells = [spell.name for spell in castable_spells(CLASS, level, version)]
                    self.assertIn(DRAIN, spells)
                    _fire, drained, after = _turn([FIRE, DRAIN, FIRE], version, level)
                    self.assertEqual([after], _turn([FIRE], version, level, int=STATS['int'] + stolen))
                    self.assertGreater(drained, _turn([WATER, DRAIN], version, level, cha=STATS['cha'] - stolen)[-1])
                    self.assertEqual(_turn([WATER], version, level), _turn([FIRE, DRAIN, WATER], version, level)[-1:])

    def test_one_cast_alone_is_still_shown_on_the_state_it_asks_for(self):
        drain = next(spell for spell in castable_spells(CLASS, 200, 'dofus3') if spell.name == DRAIN)
        self.assertGreater(one_cast_damage(_stats(), drain, game_version='dofus3', caster_level=200)[0], 0)


class TheTableTests(_Dofus3):

    def test_no_other_class_or_version_has_one(self):
        for version in VERSIONS:
            self.assertIsNotNone(turn_tables(version, CLASS)[2])
            self.assertIsNone(turn_tables(version, 'Iop')[2])
        for version in ('dofus2', 'touch', 'touchbeta', 'retro', 'retrobeta'):
            self.assertIsNone(turn_tables(version, CLASS)[2])

    def test_six_combinations_stack_and_one_hurts(self):
        for version in VERSIONS:
            made = [(entry['power'], entry['taken']) for entry in turn_tables(version, CLASS)[2]['combinations']]
            self.assertEqual(6, len(made))
            self.assertEqual((300, 1.15, (None, 0)), lift_at(made, (0, frozenset(range(6)), 6, (None, 0))))


class TheSearchTests(_Dofus3):

    def test_it_finds_what_the_plain_one_does_and_replays_it(self):
        target = Target(version='dofus3', percent=(0, 25, 0, 10, -20), flat=(0, 20, 0, 7, 0),
                        received=(15, 25, 0), is_player=True)
        for level, aps in ((60, (6, 8)), (130, (6, 7)), (200, (6, 7))):
            spells = castable_spells(CLASS, level, 'dofus3')
            for element in ('str', 'int', 'cha', 'agi'):
                for ap, aim in zip(aps, (None, target)):
                    stats = _stats(**dict(dict.fromkeys(('str', 'int', 'cha', 'agi'), 50), **{element: 800}))
                    asked = {'game_version': 'dofus3', 'caster_level': level, 'target': aim}
                    found, order = spell_combo._search_best_turn(stats, spells, ap, **asked)
                    with mock.patch.object(spell_combo, 'CEILING_SCORES', PLAIN):
                        plain, _order = spell_combo._search_best_turn(stats, spells, ap, **asked)
                    with self.subTest(level=level, element=element, ap=ap):
                        self.assertAlmostEqual(plain, found, places=6)
                        again = same_turn(stats, spells, ap, order, **asked)
                        self.assertAlmostEqual(found, sum(damage for _name, damage in again), places=6)

    def test_the_states_change_the_turn_it_finds(self):
        asked = {'game_version': 'dofus3', 'caster_level': 200}
        spells = castable_spells(CLASS, 200, 'dofus3')
        found, order = best_turn(_stats(), spells, 11, **asked)
        self.assertTrue(elements_by_cast(spells, order)[-1][1])
        without = [copy.copy(spell) for spell in spells]
        for spell in without:
            vars(spell).pop('elements', None)
        stateless = best_turn(_stats(), without, 11, **asked)
        self.assertNotEqual(found, stateless[0])
        self.assertGreaterEqual(found, sum(_turn([name for name, _damage in stateless[1]]) or [0]))


class ThePanelTests(_Dofus3):

    def _notes(self, **stats):
        with ExitStack() as stack:
            for patch in turn_patches():
                stack.enter_context(patch)
            char, solution = fake_build('dofus3', 1, 'A', CLASS, dict(STATS, **stats))
            combo = spells_view._best_combo(char, solution, 'dofus3')
        return ' | '.join(cast['note'] for cast in combo['casts'])

    def test_each_cast_says_what_it_adds_to_those_after_it(self):
        said = {'en': ('Eruption: +50 Power and +15% damage taken by the target', 'Stymation: +50 Power',
                       'steals 200 Strength from the target'),
                'fr': ('Éruption : +50 Puissance et +15% de dommages subis par la cible',
                       'Enlisement : +50 Puissance', 'vole 200 Force à la cible'),
                'es': ('Erupción: +50 Potencia y +15% de daños sufridos por el objetivo',
                       'Hundimiento: +50 Potencia', 'roba 200 de Fuerza al objetivo'),
                'pt': ('Erupção: +50 Potência e +15% de danos sofridos pelo alvo', 'Estagnação: +50 Potência',
                       'rouba 200 de Força do alvo'),
                'de': ('Eruption: +50 Schlagkraft und +15% vom Ziel erlittener Schaden',
                       'Erlahmen: +50 Schlagkraft', 'stiehlt dem Ziel 200 Stärke')}
        for language in LANGUES:
            with override(language):
                notes = self._notes(str=900)
                for words in said[language]:
                    with self.subTest(language=language, words=words):
                        self.assertIn(words, notes)

    def test_a_cast_they_raise_says_by_how_much(self):
        said = {'en': 'Elemental Combinations: +4 base damage', 'fr': 'Combinaisons Élémentaires : +4 dommages de base',
                'es': 'Combinaciones elementales: +4 de daños básicos',
                'pt': 'Combinações Elementares: +4 de danos de base', 'de': 'Elementar-Kombinationen: +4 Grundschaden'}
        spells = castable_spells(CLASS, 200, 'dofus3')
        order = [(name, 0) for name in (FIRE, AIR, FIRE, AIR, TORRENT)]
        cast, _seen = spell_combo.counter_views_by_cast(spells, order)[-1]
        for language in LANGUES:
            with self.subTest(language=language), override(language):
                self.assertEqual(said[language], spells_view._with_elements_note(
                    '', cast, elements_by_cast(spells, order)[-2:], True, language))


def _row(effect_id, mask, value=0, least=0, grade=1, **more):
    return dict({'effect_id': effect_id, 'target_mask': mask, 'value': value, 'triggers': 'I',
                 'dice': {'min': least, 'max': grade}}, **more)


def _spell(number, *rows, **more):
    names = {'name_%s' % language: 'Boil <sprite name="eau">' for language in ('en', 'fr', 'es', 'pt', 'de')}
    return dict(names, ankama_id=number, levels=[dict({'grade': 1, 'effects': list(rows)}, **more)])


class TheGeneratorTests(SimpleTestCase):

    HOT, COLD = 1, 2

    def _read(self, boil=(), steps=((0, 1), (0, 1), (0, 0)), **more):
        """The table of an invented class whose two states boil, one spell putting the first on its target."""
        from chardata.tests import itemscraper_module
        reader = itemscraper_module('elemental_states')
        spells = [_spell(9, _row(1160, 'a,A,E1,E2', least=10)),
                  _spell(10, *(boil or (_row(1160, 'A', least=11), _row(138, 'C', least=30),
                                        _row(1163, 'A', least=110, triggers='D'))), **dict({'max_stack': 1}, **more)),
                  _spell(11, _row(951, 'A', self.HOT), _row(951, 'A', self.COLD)),
                  _spell(20, _row(99, 'A', effect_element=2), _row(950, 'A,e1', self.HOT), _row(1160, 'A', least=9)),
                  _spell(21, _row(271, 'A,E1', least=40, duration=3), _row(99, 'A,E1', effect_element=2),
                         _row(271, 'A,E2', least=40, duration=3), _row(97, 'A,E2', effect_element=1))]
        table = {'states': [[], ['target 1'], ['target 2']], 'steps': [list(map(list, steps))],
                 'spells': [{'spell_id': 20, 'steps': [0]}]}
        with mock.patch.dict(reader.COMBINERS_BY_VERSION, {'dofus3': {CLASS: 9}}):
            return reader.read({CLASS: {20, 21}}, spells, 'dofus3', {CLASS: {20, 21}}, {CLASS: table},
                               {1: 'EARTH', 2: 'FIRE'})[CLASS]

    def test_it_reads_the_combination_the_moves_and_the_casts_asking_for_a_state(self):
        found = self._read()
        self.assertEqual([(30, 110, 'Boil')], [(entry['power'], entry['taken'], entry['name']['en'])
                                               for entry in found['combinations']])
        self.assertEqual({20: [[[1, []], [1, []], [0, [0]]]]}, found['moves'])
        self.assertEqual({21: [{'hits': ['FIRE', 'EARTH'], 'steals': [['str', 40], ['str', 40]]}]}, found['reads'])

    def test_rows_that_no_longer_say_so_stop_it(self):
        power, clears = _row(138, 'C', least=30), _row(1160, 'A', least=11)
        for change in ({'boil': (power,)}, {'boil': (clears,)}, {'boil': (clears, power, power)}, {'max_stack': 2},
                       {'steps': ((0, 1), (0, 1), (0, 2))}):
            with self.subTest(change=change), self.assertRaises(SystemExit):
                self._read(**change)

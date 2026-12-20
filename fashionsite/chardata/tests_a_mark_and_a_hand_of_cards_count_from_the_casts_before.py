# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A mark left on the target (Enutrof) lands its hit when a later cast removes what it waits for, and a card spell (Ecaflip) counts the cards the casts before it left."""
from contextlib import ExitStack
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase
from django.utils.translation import override

from chardata import spell_combo, spells_view
from chardata.card_hand import EMPTY, UNSURE, hand_after
from chardata.spell_combo import best_turn, castable_spells, same_turn, turn_tables
from chardata.targets import Target
from chardata.tests_a_duel_reads_the_same_function_both_ways import fake_build, turn_patches
from chardata.tests_the_panel_names_the_stats_it_leaves_out import LANGUES
from chardata.turn_reach import MELEE, MIXED, RANGED, within_reach
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')
STATS = {'str': 800, 'int': 300, 'cha': 300, 'agi': 300, 'pow': 100, 'dam': 40, 'hp': 4000, 'ap': 11}
COLLAPSE, HARD_CASH, PLACER = 'Collapse', 'Hard Cash', 'Placer Mining'
SHOVEL, KEY, CLUMSINESS, LOAFYLACTIC = 'Shovel Throwing', 'Treasure Key', 'Clumsiness', 'Loafylactic'
BLUFF, JASS, REFLEX, TRICKERY, ALL_IN = 'Bluff', 'Jass', 'Reflex', 'Trickery', 'All or Nothing'
PLAIN = -1


def _stats(version='dofus3', **wanted):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update(STATS, **wanted)
    return stats


def _turn(char_class, order, version='dofus3', level=200):
    """[damage] of these casts in this order, None when one cannot be made."""
    turn = same_turn(_stats(version), castable_spells(char_class, level, version), 30,
                     [(name, 0) for name in order], game_version=version)
    return turn and [round(damage, 6) for _name, damage in turn]


def _spell(char_class, name, version='dofus3', level=200):
    return next(spell for spell in castable_spells(char_class, level, version) if spell.name == name)


class _Dofus3(SimpleTestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.addCleanup(set_current_game_version, 'dofus3')


class AMarkTests(_Dofus3):

    def test_it_lands_once_a_cast_after_it_removes_what_it_waits_for(self):
        for version in VERSIONS:
            for mark, remover in ((COLLAPSE, SHOVEL), (HARD_CASH, LOAFYLACTIC), (PLACER, CLUMSINESS)):
                with self.subTest(version=version, mark=mark):
                    (left,), (alone,) = _turn('Enutrof', [mark], version), _turn('Enutrof', [remover], version)
                    marked, set_off = _turn('Enutrof', [mark, remover], version)
                    self.assertEqual(left, marked)
                    self.assertGreater(set_off, alone)
                    self.assertEqual([alone, left], _turn('Enutrof', [remover, mark], version))

    def test_a_removal_of_another_kind_leaves_it_waiting(self):
        self.assertEqual(_turn('Enutrof', [LOAFYLACTIC]), _turn('Enutrof', [COLLAPSE, LOAFYLACTIC])[1:])

    def test_an_attempt_counts_at_each_cast_and_a_range_removal_at_the_first_alone(self):
        _mark, first, second = _turn('Enutrof', [HARD_CASH, LOAFYLACTIC, LOAFYLACTIC])
        self.assertEqual(first, second)
        _mark, first, second = _turn('Enutrof', [COLLAPSE, SHOVEL, SHOVEL])
        self.assertEqual(_turn('Enutrof', [SHOVEL]), [second])
        self.assertGreater(first, second)

    def test_it_lands_four_hits_at_most(self):
        for version in VERSIONS:
            marks, _hands, _elements = turn_tables(version, 'Enutrof')
            self.assertEqual({4}, {mark['hits'] for mark in marks['marks'].values()})
        self.assertEqual((('Hard Cash', 1),), spell_combo.marked_next(
            _spell('Enutrof', LOAFYLACTIC), (('Hard Cash', 2),), [('Hard Cash', 1)]))
        self.assertEqual((), spell_combo.marked_next(
            _spell('Enutrof', LOAFYLACTIC), (('Hard Cash', 1),), [('Hard Cash', 1)]))

    def test_a_spell_that_only_removes_is_offered_once_a_mark_waits_for_it(self):
        self.assertIn(KEY, [spell.name for spell in castable_spells('Enutrof', 200, 'dofus3')])
        self.assertNotIn(KEY, [spell.name for spell in castable_spells('Enutrof', 30, 'dofus3')])
        self.assertEqual([0.0], _turn('Enutrof', [KEY]))

    def test_no_other_version_has_one(self):
        for version in ('dofus2', 'touch', 'touchbeta', 'retro', 'retrobeta'):
            for char_class in ('Enutrof', 'Ecaflip'):
                self.assertEqual((None, None, None), turn_tables(version, char_class))


class AHandTests(_Dofus3):

    def test_each_card_held_raises_the_spell_of_its_suit(self):
        alone, = _turn('Ecaflip', [JASS])
        hand = _spell('Ecaflip', JASS).hand
        _draw, raised = _turn('Ecaflip', [REFLEX, JASS])
        self.assertEqual(hand['raises'][_spell('Ecaflip', REFLEX).hand['draws']] * 5, round(raised - alone, 6))

    def test_the_queen_a_suit_spell_draws_raises_it_as_its_stored_stack_does(self):
        for version in VERSIONS:
            for level in (60, 130, 200):
                for spell in castable_spells('Ecaflip', level, version):
                    hand = getattr(spell, 'hand', None)
                    if not hand or not hand['plays'] or not spell.recasts:
                        continue
                    queen = hand['raises'][hand['draws']]
                    plain, _critical = spell_combo.recast_alternatives(spell, 1)
                    with self.subTest(version=version, level=level, spell=spell.name):
                        self.assertEqual([(row.min_dam + queen, row.max_dam + queen)
                                          for row in spell.plain_alternatives[0]],
                                         [(row.min_dam, row.max_dam) for row in plain[0]])

    def test_a_suit_is_played_by_the_cast_that_reads_it(self):
        first, second, third = _turn('Ecaflip', [JASS, JASS, JASS])
        self.assertGreater(second, first)
        self.assertEqual(first, third)

    def test_the_whole_suit_adds_its_straight(self):
        hand = _spell('Ecaflip', JASS).hand
        raised = _turn('Ecaflip', [REFLEX, 'Claw of Ceangal', 'Pawpads', 'Nerve', JASS])[-1]
        self.assertEqual((sum(hand['raises'].values()) + hand['straight']) * 5,
                         round(raised - _turn('Ecaflip', [JASS])[0], 6))

    def test_bluff_is_cast_on_an_empty_hand_alone(self):
        for version in VERSIONS:
            self.assertIsNone(_turn('Ecaflip', [JASS, BLUFF], version))
            self.assertIsNone(_turn('Ecaflip', [TRICKERY, BLUFF], version))
            self.assertIsNone(_turn('Ecaflip', [ALL_IN, BLUFF], version))
            self.assertEqual(_turn('Ecaflip', [BLUFF], version), _turn('Ecaflip', [JASS, JASS, BLUFF], version)[-1:])
            self.assertEqual(_turn('Ecaflip', [JASS], version), _turn('Ecaflip', [BLUFF, JASS], version)[-1:])

    def test_a_hand_with_an_unknown_card_counts_none(self):
        self.assertEqual(_turn('Ecaflip', [JASS]), _turn('Ecaflip', [REFLEX, TRICKERY, JASS])[-1:])
        self.assertIs(UNSURE, hand_after(_spell('Ecaflip', TRICKERY), EMPTY))
        self.assertIs(UNSURE, hand_after(_spell('Ecaflip', JASS), UNSURE))

    def test_a_full_hand_draws_no_fifth_card(self):
        draws = {spell.hand['draws']: spell for spell in castable_spells('Ecaflip', 200, 'dofus3')
                 if getattr(spell, 'hand', None) and spell.hand.get('draws') and not spell.hand['plays']}
        hand = EMPTY
        for spell in list(draws.values())[:5]:
            hand = hand_after(spell, hand)
        self.assertEqual(4, len(hand))


class TheSearchTests(_Dofus3):

    def test_it_finds_what_the_plain_one_does_and_replays_it(self):
        target = Target(version='dofus3', percent=(0, 25, 0, 10, -20), flat=(0, 20, 0, 7, 0),
                        received=(15, 25, 0), is_player=True)
        for char_class in ('Enutrof', 'Ecaflip'):
            for level in (110, 200):
                spells = castable_spells(char_class, level, 'dofus3')
                for element in ('str', 'cha', 'agi'):
                    for ap, aim in ((8, None), (10, target)):
                        stats = _stats(str=50, int=50, cha=50, agi=50)
                        stats[element] = 800
                        asked = {'game_version': 'dofus3', 'caster_level': level, 'target': aim}
                        found, order = spell_combo._search_best_turn(stats, spells, ap, **asked)
                        with mock.patch.object(spell_combo, 'CEILING_SCORES', PLAIN):
                            plain, as_plain = spell_combo._search_best_turn(stats, spells, ap, **asked)
                        with self.subTest(char_class=char_class, level=level, element=element, ap=ap):
                            self.assertAlmostEqual(plain, found, places=6)
                            self.assertEqual([name for name, _d in as_plain], [name for name, _d in order])
                            again = same_turn(stats, spells, ap, order, **asked)
                            self.assertAlmostEqual(found, sum(damage for _name, damage in again), places=6)

    def test_a_spell_that_only_removes_stays_out_of_a_turn_it_cannot_reach(self):
        spells = castable_spells('Enutrof', 200, 'dofus3')
        for reach, distance, reached in ((MIXED, 1, {KEY, CLUMSINESS}), (RANGED, 9, {KEY, CLUMSINESS}),
                                         (RANGED, 12, {CLUMSINESS}), (MELEE, 1, set())):
            with self.subTest(reach=reach, distance=distance):
                self.assertEqual(reached, {KEY, CLUMSINESS}.intersection(
                    spell.name for spell in within_reach(spells, reach, distance, 0)))

    def test_a_turn_remembered_for_one_hand_is_not_read_for_another(self):
        spells = castable_spells('Ecaflip', 200, 'dofus3')
        asked = {'game_version': 'dofus3', 'caster_level': 200}
        before = best_turn(_stats(), spells, 11, **asked)
        for spell in spells:
            if getattr(spell, 'hand', None):
                spell.hand = dict(spell.hand, raises={})
        self.assertLess(best_turn(_stats(), spells, 11, **asked)[0], before[0])


class ThePanelTests(_Dofus3):

    def _notes(self, char_class, **stats):
        with ExitStack() as stack:
            for patch in turn_patches():
                stack.enter_context(patch)
            char, solution = fake_build('dofus3', 1, 'A', char_class, dict(STATS, **stats))
            combo = spells_view._best_combo(char, solution, 'dofus3')
        return ' | '.join(cast['note'] for cast in combo['casts'])

    def test_each_cast_says_what_the_casts_before_it_added(self):
        said = {'en': ('counts the damage of Collapse it triggers (×1)', 'Cards in the Hand: +'),
                'fr': ('compte les dommages de Éboulement qu\'il déclenche (×1)', 'Cartes dans la Main : +'),
                'es': ('cuenta los daños de Desprendimiento que activa (×1)', 'Cartas en la mano: +'),
                'pt': ('conta os danos de Desmoronamento que aciona (×1)', 'Cartas na mão: +'),
                'de': ('zählt den Schaden von Erdrutsch, den er auslöst (×1)', 'Karten auf der Hand: +')}
        for language in LANGUES:
            with self.subTest(language=language), override(language):
                self.assertIn(said[language][0], self._notes('Enutrof'))
                self.assertIn(said[language][1], self._notes('Ecaflip'))
        with override('en'):
            self.assertNotIn('Stack', self._notes('Ecaflip'))


class TheGeneratorTests(SimpleTestCase):

    def _marks(self, card, hits=4):
        from chardata.tests import itemscraper_module
        reader = itemscraper_module('removal_marks')
        spell = {'ankama_id': 1, 'description_fr': card, 'levels': [{'effects': [], 'grade': 1}]}
        mark = {'normal': ('earth', 1, 2), 'critical': ('earth', 1, 2), 'hits': hits}
        with mock.patch.object(reader, '_mark', return_value=mark), \
                mock.patch.object(reader, '_shown', return_value=True):
            return reader.read({'Enutrof': {1}}, [spell], 'dofus3', {'Enutrof': {1}}, {1: {1: 'ap_removal'}},
                               {}, None)

    def test_a_card_that_changes_its_trigger_or_its_hits_stops_the_generator(self):
        card = 'Si la cible subit une tentative de retrait de PA. Déclenchés 4 fois.'
        self.assertEqual(4, self._marks(card)['Enutrof']['marks'][1]['hits'])
        for other, hits in ((card.replace('une tentative de ', 'un '), 4), (card, 3), ('', 4)):
            with self.assertRaises(SystemExit):
                self._marks(other, hits)

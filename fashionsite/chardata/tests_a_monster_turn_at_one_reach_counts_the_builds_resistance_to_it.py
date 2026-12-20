# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A monster's turn on a build fought at one reach counts the build's % Melee or % Ranged Resist on the hits that can be made from there, landing with their cast; a mixed turn, the search and the versions without monster characteristics count neither."""
import sqlite3
from unittest import mock

from django.test import SimpleTestCase
from django.utils.translation import override

from chardata import attackers, duels
from chardata.attackers import cells_between, lands_at
from chardata.fight_value import Aim, _taken
from chardata.targets import Target, _monster_index, read_target
from chardata.tests_a_duel_reads_the_same_function_both_ways import fake_build
from chardata.tests_a_monster_turn_on_a_build_matches_a_brute_force import STATS, row, spell
from chardata.turn_reach import HIT_REACH, MELEE, MIXED, RANGED, REACHES, at_reach
from fashionistapulp.combat.rules import load_rules
from fashionistapulp.fashionista_config import get_items_db_path
from fashionistapulp.structure import set_current_game_version
from fashionistapulp.translation import LANGUAGES

RECEIVED = (15, 20, 5)
# 100 x 2.5 + 4 = 254, less 10 fixed and 25 %: 183; less 15 %: 155, less 20 %: 146
HIT = {MIXED: 183, MELEE: 155, RANGED: 146}
CLOSE, FAR, BOTH = (0, 1), (2, 6), (1, 6)


def build(received=RECEIVED, version='dofus3'):
    return Target(version=version, kind='build', ref=('b', 1), level=200, hp=3000, percent=(25,) * 5, flat=(10,) * 5,
                  crit_flat=5, received=received, is_player=True)


def hit(cells, low=100, **fields):
    return row(low, **fields)._replace(cells=cells)


def turn(reach, *spells, on=None):
    return attackers.strongest_turn(list(spells), frozenset(), at_reach(STATS, reach, 'dofus3'), on or build(),
                                    load_rules('dofus3'))


class OneHitTests(SimpleTestCase):

    def _worth(self, reach, *rows, **options):
        return turn(reach, spell(list(rows), limit=1), **options).casts[0][0]

    def test_a_hit_made_at_either_reach_is_the_one_worked_out_by_hand(self):
        for reach, value in HIT.items():
            with self.subTest(reach=reach):
                self.assertEqual(value, self._worth(reach, hit(BOTH)).now)

    def test_a_hit_that_cannot_be_made_from_there_still_counts_without_the_percent(self):
        for cells, reach, value in ((CLOSE, MELEE, 155), (CLOSE, RANGED, 183), (FAR, MELEE, 183), (FAR, RANGED, 146),
                                    (None, MELEE, 183), (None, RANGED, 183)):
            with self.subTest(cells=cells, reach=reach):
                self.assertEqual(value, self._worth(reach, hit(cells)).now)

    def test_a_negative_resistance_raises_the_hit(self):
        self.assertEqual(201, self._worth(MELEE, hit(BOTH), on=build((-10, 0, 0))).now)

    def test_what_lands_after_the_cast_is_the_same_at_every_reach(self):
        for when in (attackers.TURN_BEGIN, attackers.TURN_END, attackers.LATER_TURN, attackers.TRIGGER):
            for reach in REACHES:
                with self.subTest(when=when, reach=reach):
                    self.assertEqual({when: 183}, self._worth(reach, hit(BOTH, when=when)).apart)

    def test_the_turn_is_the_strongest_after_the_percent(self):
        near, far = spell([hit(CLOSE, 100)], 'Bite', limit=1, cost=9), spell([hit(FAR, 90)], 'Spit', limit=1, cost=9)
        for reach, name in ((MIXED, 'Bite'), (MELEE, 'Spit'), (RANGED, 'Bite')):
            with self.subTest(reach=reach):
                self.assertEqual([name], [cast.spell.name for cast, _times in turn(reach, near, far).casts])

    def test_the_same_casts_on_a_protected_build_keep_the_percent(self):
        played = turn(MELEE, spell([hit(BOTH)], limit=1))
        # 254 less 10 fixed and 35 %: 158, less 15 %: 134
        under = build().replace(percent=(35,) * 5)
        self.assertEqual(134, attackers.shown_total(attackers.same_turn(played, under, load_rules('dofus3'))))


class CellsTests(SimpleTestCase):

    def test_an_area_widens_the_cells_a_hit_can_be_made_from(self):
        for zone, low, high, cells in (('P1', 1, 1, (1, 1)), ('C2', 1, 1, (0, 3)), ('C2', 3, 6, (1, 8)),
                                       ('O2', 0, 0, (2, 2)), ('C3,1', 0, 0, (1, 3)), ('P1', 2, 5, (2, 5))):
            with self.subTest(zone=zone, low=low, high=high):
                self.assertEqual(cells, cells_between(zone, low, high))

    def test_a_hit_lands_in_melee_from_one_cell_and_at_range_from_two(self):
        for cells, melee, ranged in (((0, 0), True, False), ((1, 1), True, False), ((1, 2), True, True),
                                     ((2, 2), False, True)):
            with self.subTest(cells=cells):
                self.assertEqual((melee, ranged), (lands_at(row(1)._replace(cells=cells), MELEE),
                                                   lands_at(row(1)._replace(cells=cells), RANGED)))


class StoredMonstersTests(SimpleTestCase):

    def test_every_stored_spell_that_hits_has_a_range_and_both_reaches_are_held(self):
        for version in ('dofus3', 'beta'):
            conn = sqlite3.connect(get_items_db_path(version))
            try:
                ranges = conn.execute(
                    "SELECT DISTINCT l.range_min, l.range_max FROM monster_spell_levels l JOIN monster_spell_damage d "
                    "USING (spell_ankama_id, grade) WHERE d.kind != 'other'").fetchall()
            finally:
                conn.close()
            with self.subTest(version=version):
                self.assertTrue(all(low is not None and high is not None and low <= high for low, high in ranges))
                self.assertTrue(any(high <= 1 for _low, high in ranges))
                self.assertTrue(any(low >= 2 for low, _high in ranges))

    def test_a_stored_turn_only_loses_damage_to_a_resistance_and_none_when_mixed(self):
        for version in ('dofus3', 'beta'):
            rules = load_rules(version)
            lower = dict.fromkeys(REACHES, 0)
            for monster_id, _names, grades in _monster_index(version)[0][:400]:
                attacker = attackers.read_attacker(version, monster_id, grades[-1][0])
                if attacker is None:
                    continue
                spells, held, stats = attacker
                bare = attackers.shown_total(attackers.strongest_turn(
                    spells, held, stats, build((0, 0, 0), version), rules).casts)
                for reach in REACHES:
                    total = attackers.shown_total(attackers.monster_turn(
                        version, monster_id, grades[-1][0], build(version=version), reach=reach).casts)
                    self.assertLessEqual(total, bare)
                    lower[reach] += total < bare
            with self.subTest(version=version):
                self.assertEqual(0, lower[MIXED])
                self.assertGreater(min(lower[MELEE], lower[RANGED]), 100)

    def test_the_turn_an_aimed_search_reads_counts_no_reach(self):
        spells = [spell([hit(BOTH)], limit=1)]
        self.assertEqual(183, _taken(Aim(None, (spells, frozenset(), STATS), load_rules('dofus3')), build()))
        self.assertNotIn(HIT_REACH, attackers.read_attacker('dofus3', 165, 9)[2])


class ThePanelTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def _theirs(self, reach, *spells, received=RECEIVED):
        played = turn(reach, *spells, on=build(received))
        with mock.patch.object(attackers, 'monster_turn', return_value=played):
            return duels.monster_turn_on(build(received), read_target('dofus3', 'm165.9')[0], 'dofus3', (), reach)

    def _notes(self, *args, **options):
        return ' '.join(self._theirs(*args, **options)['notes'])

    def test_the_players_choice_of_reach_decides_what_the_monsters_turn_counts(self):
        char, solution = fake_build('dofus3', 1, 'Mine', 'Cra', {
            'hp': 4000, 'respermee': 15, 'resperran': 20, 'fireresper': 25})
        totals = {}
        for reach in REACHES:
            with mock.patch.object(duels, 'turn_reach', return_value=reach) as read:
                totals[reach] = duels.their_turn(char, solution, read_target('dofus3', 'm165.9')[0], 'dofus3')['total']
            read.assert_called_once_with(char)
        self.assertGreater(totals[MIXED], totals[MELEE])
        self.assertGreater(totals[MELEE], totals[RANGED])

    def test_the_notes_name_the_resistance_counted_and_the_spells_without_it(self):
        bite, spit = spell([hit(CLOSE)], 'Bite', limit=1), spell([hit(FAR)], 'Spit', limit=1)
        counted = 'Counted only on hits that land with their cast: % Melee Resist.'
        left = ('Counted without % Melee Resist, since these spells cannot hit you from that distance: Spit.')
        both = self._notes(MELEE, bite, spit)
        self.assertIn(counted, both)
        self.assertIn(left, both)
        self.assertIn('Not counted yet: % Weapon Resist 5.', both)
        self.assertNotIn('Counted without', self._notes(MELEE, bite))
        alone = self._notes(MELEE, spit)
        self.assertIn(left, alone)
        self.assertNotIn(counted, alone)

    def test_a_mixed_turn_lists_both_as_not_counted_and_a_build_without_any_says_nothing(self):
        bite = spell([hit(CLOSE)], 'Bite', limit=1)
        self.assertIn('Not counted yet: % Melee Resist 15, % Ranged Resist 20, % Weapon Resist 5.',
                      self._notes(MIXED, bite))
        self.assertEqual([str(duels.STRONGEST_NOTE)], self._theirs(MELEE, bite, received=(0, 0, 0))['notes'])

    def test_the_note_on_the_spells_without_it_is_told_in_every_language(self):
        said = set()
        for language in LANGUAGES:
            with override(language):
                said.add(self._theirs(MELEE, spell([hit(FAR)], 'Spit', limit=1))['notes'][1])
        self.assertEqual(len(LANGUAGES), len(said))
        self.assertTrue(all('Spit' in note for note in said))

    def test_dofus2_touch_and_retro_give_the_same_payload_at_every_reach(self):
        for version in ('dofus2', 'touch', 'retro'):
            set_current_game_version(version)
            monster_id, _names, grades = _monster_index(version)[0][0]
            monster = read_target(version, 'm%d.%d' % (monster_id, grades[0][0]))[0]
            payloads = [duels.monster_turn_on(build(version=version), monster, version, (), reach) for reach in REACHES]
            with self.subTest(version=version):
                self.assertEqual([payloads[0]] * 3, payloads)
                self.assertIsNone(payloads[0]['total'])

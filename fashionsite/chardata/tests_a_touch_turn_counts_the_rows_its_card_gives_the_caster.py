# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Touch turn counts the rows its card gives the caster: the plain line of a state, the best-element hit, the fixed buffs, each when it lands."""
import json
import os

from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import Castable

VERSIONS = ('touch', 'touchbeta')
REFERENCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'spell_reference')
EARTH_HIT, BEST_HIT, FIXED_DAMAGE, CASTS, PUTS_STATE = 97, 1200, 112, 1160, 950

#: {spell id: ((plain min, max), (critical min, max)) at the last rank, the caster in no state}
PLAIN_LINES = {7451: ((21, 24), (24, 27)), 7453: ((25, 28), (30, 30)), 7590: ((35, 38), (37, 40)),
               7441: ((34, 38), (38, 38))}

#: {spell id: (stat, value at the last rank, words of its French card)}
BUFFS = {3202: ('dam', 25, 'du lanceur et des alli'),
         5903: ('dam', 10, 'Dommages'),
         5523: ('ch', 10, 'ritique'),
         6115: ('dam', 40, 'augmente les Dommages du lanceur'),
         5707: ('pow', 50, 'la puissance du lanceur et de ses alli')}

VORTEX, FULGURANCE, GUET_APENS = 9737, 5925, 8751
CARNAVALO, FURIA, CAPER, SCAPHANDRE, EXPLOSIVE_ARROW = 6095, 6115, 6105, 3202, 5707


def _spells(version):
    return {spell.spell_id: spell for spells in get_damage_spells_for_version(version).values()
            for spell in spells}


def _card(version, spell_id):
    with open(os.path.join(REFERENCE, '%s.json' % version), encoding='utf-8') as card_file:
        return next(entry['description']['fr'] for entries in json.load(card_file).values()
                    for entry in entries if entry['id'] == spell_id)


def _reader():
    from chardata.tests import itemscraper_module
    return itemscraper_module('get_spells_touch')


def _row(effect, mask='A', low=10, high=12, **over):
    return dict({'effectId': effect, 'diceNum': low, 'diceSide': high, 'targetMask': mask,
                 'triggers': 'I', 'rawZone': 'P', 'duration': 0}, **over)


class TheReaderTests(SimpleTestCase):

    def test_the_line_of_a_caster_state_gives_way_to_the_plain_one(self):
        rows = [_row(EARTH_HIT, 'A,*e5'), _row(EARTH_HIT, 'A,*E5', 20, 22)]
        self.assertEqual({'earth': (10, 12, None)}, _reader().collect_damage(rows))

    def test_a_state_with_no_plain_line_keeps_its_own(self):
        self.assertEqual({'earth': (20, 22, None)},
                         _reader().collect_damage([_row(EARTH_HIT, 'A,*E5', 20, 22)]))

    def test_a_state_worn_for_good_that_a_row_needs_picks_the_same_side_everywhere(self):
        reader = _reader()
        mask = _row(PUTS_STATE, 'C', value=5, duration=-1)
        needing = _row(FIXED_DAMAGE, 'C,*E5', 40, 0, duration=2)
        pair = [_row(EARTH_HIT, 'A,*e5'), _row(EARTH_HIT, 'A,*E5', 20, 22)]
        for rows, worn in (([mask, needing], {'5'}), ([mask, *pair], set()),
                           ([dict(mask, duration=2), needing], set())):
            with self.subTest(rows=rows):
                self.assertEqual(worn, reader._assumed_states([{'effects': rows}]))
        self.assertEqual({'earth': (10, 12, None)}, reader.collect_damage(pair))
        self.assertEqual({'earth': (20, 22, None)},
                         reader.collect_damage(pair, assumed=frozenset({'5'})))

    def test_a_buff_over_before_the_next_cast_never_overlaps(self):
        overlaps = _reader()._never_overlaps
        for rank, duration, never in (
                ({'minCastInterval': 3}, 2, True), ({'minCastInterval': 2}, 2, True),
                ({'minCastInterval': 1}, 2, False), ({}, 1, False),
                ({'minCastInterval': 3}, -1, False),
                ({'minCastInterval': 3, 'maxCastPerTurn': 2}, 2, False),
                ({'minCastInterval': 3, 'maxCastPerTarget': 2}, 2, False)):
            with self.subTest(rank=rank, duration=duration):
                self.assertEqual(never, overlaps(rank, [{'duration': duration}]))
        self.assertFalse(overlaps({'minCastInterval': 3}, []))

    def test_a_best_element_hit_beside_named_rows_has_its_own_faces(self):
        reader = _reader()
        rows = reader.collect_damage([_row(EARTH_HIT), _row(BEST_HIT, low=7, high=9)], True,
                                     beside=True)
        self.assertEqual((10, 12, None), rows['earth'])
        for token in reader.BEST_ELEMENT_TOKENS:
            self.assertEqual((7, 9, None), rows[reader.BESIDE_TOKEN % token])

    def test_fixed_damage_counts_only_when_it_lands_on_the_caster_at_once(self):
        reader = _reader()
        for row, self_cast, kept in (
                (_row(FIXED_DAMAGE, 'C', 5, 0), False, True),
                (_row(FIXED_DAMAGE, 'a', 5, 0), True, True),
                (_row(FIXED_DAMAGE, 'a', 5, 0), False, False),
                (_row(FIXED_DAMAGE, 'a', 5, 0, rawZone='X1,1'), True, False),
                (_row(FIXED_DAMAGE, 'C', 5, 9), False, False),
                (_row(FIXED_DAMAGE, 'C', 5, 0, random=50), False, False),
                (_row(FIXED_DAMAGE, 'C', 5, 0, isPreview=True), False, False),
                (_row(FIXED_DAMAGE, 'C', 5, 0, triggers='TE'), False, False)):
            with self.subTest(row=row, self_cast=self_cast):
                self.assertEqual(kept, 'buff_dam' in reader.collect_damage(
                    [row], self_cast=self_cast))

    def test_a_tooltip_line_is_late_when_every_row_behind_it_waits_for_the_turn_end(self):
        reader = _reader()
        shown = _row(EARTH_HIT, isPreview=True)
        child = {'7': {'id': 7, 'spellLevels': [70]}}
        levels = {'70': {'grade': 1, 'effects': [_row(EARTH_HIT)], 'criticalEffect': []}}
        for trigger, late in (('TE', {'earth'}), ('I', set())):
            cast = _row(CASTS, 'C', 7, 1, triggers=trigger)
            with self.subTest(trigger=trigger):
                self.assertEqual(late, reader._paid_at_turn_end([shown, cast], child, levels))


class TheTouchTablesTests(SimpleTestCase):

    def test_a_spell_with_a_line_per_state_counts_the_plain_one(self):
        for version in VERSIONS:
            spells = _spells(version)
            for spell_id, (plain, critical) in PLAIN_LINES.items():
                spell = spells[spell_id]
                with self.subTest(version=version, spell=spell.name):
                    self.assertEqual([plain], sorted({
                        (rank[-1].min_dam, rank[-1].max_dam)
                        for rank in spell.effects.non_crit_ranges}))
                    self.assertEqual([critical], sorted({
                        (rank[-1].min_dam, rank[-1].max_dam)
                        for rank in spell.effects.crit_ranges}))

    def test_the_fixed_buffs_reach_the_caster_as_their_cards_say(self):
        for version in VERSIONS:
            spells = _spells(version)
            for spell_id, (stat, value, words) in BUFFS.items():
                with self.subTest(version=version, spell=spell_id):
                    self.assertIn(words.lower(), _card(version, spell_id).lower())
                    self.assertEqual(value, Castable(spells[spell_id], 5, crit=False)
                                     .buff_deltas(1).get(stat))

    def test_the_psychopath_mask_every_other_row_needs_is_on_for_carnavalo_too(self):
        for version in VERSIONS:
            spells = _spells(version)
            with self.subTest(version=version):
                for spell_id, stat in ((FURIA, 'dam'), (CAPER, 'pow')):
                    self.assertIn('Masque du Psychopathe', _card(version, spell_id))
                    self.assertIn(stat, Castable(spells[spell_id], 5, crit=False).buff_deltas(1))
                carnavalo = spells[CARNAVALO]
                self.assertEqual({(37, 41)}, {(rank[-1].min_dam, rank[-1].max_dam)
                                              for rank in carnavalo.effects.non_crit_ranges})
                for rank in carnavalo.effects.crit_ranges:
                    self.assertEqual([29, 31, 33, 35, 37, 40], [hit.min_dam for hit in rank])

    def test_scaphandre_is_over_before_its_next_cast_so_it_never_stacks(self):
        from types import SimpleNamespace
        from chardata.spell_buffs import compute_full_buff_stats
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(1, _spells(version)[SCAPHANDRE].stacks)
                full = compute_full_buff_stats(
                    SimpleNamespace(char_class='Foggernaut', level=200), version)
                self.assertEqual(30, full['dam'])

    def test_explosive_arrow_gives_more_power_on_a_critical(self):
        for version in VERSIONS:
            arrow = _spells(version)[EXPLOSIVE_ARROW]
            with self.subTest(version=version):
                self.assertEqual([50, 70], [Castable(arrow, 5, crit=crit).buff_deltas(1)['pow']
                                            for crit in (False, True)])

    def test_vortex_gives_its_power_the_turn_after(self):
        for version in VERSIONS:
            vortex = _spells(version)[VORTEX]
            with self.subTest(version=version):
                self.assertIn('appliqués au tour suivant', _card(version, VORTEX))
                self.assertEqual({0: 'later_turn'}, vortex.waiting_buffs)
                self.assertEqual([], Castable(vortex, 5, crit=False).buffs)

    def test_damage_dealt_when_the_turn_ends_says_so_on_both_hits(self):
        for version in VERSIONS:
            for spell_id in (FULGURANCE, GUET_APENS):
                for crit in (False, True):
                    castable = Castable(_spells(version)[spell_id], 5, crit=crit)
                    with self.subTest(version=version, spell=spell_id, crit=crit):
                        self.assertTrue(castable.hits)
                        self.assertEqual({'turn_end'}, {castable.late_by_effect.get(id(hit))
                                                        for hit in castable.hits})

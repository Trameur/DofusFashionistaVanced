# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Dofus 2 opens each Masqueraider spell under some masks only: a turn casts it under one of them, and changes mask once at most."""
from django.test import SimpleTestCase

from chardata.spell_combo import best_turn, castable_spells
from chardata.tests import itemscraper_module

INTREPID, PSYCHOPATH, COWARD = 98, 99, 100
# The statesCriterion of each spell in the 2.73 client
WORN = {
    13396: {INTREPID, PSYCHOPATH}, 14681: {INTREPID, PSYCHOPATH}, 14682: {INTREPID, PSYCHOPATH},
    13415: {INTREPID, PSYCHOPATH}, 13425: {INTREPID, COWARD}, 13389: {INTREPID, COWARD},
    13422: {INTREPID, COWARD}, 13407: {INTREPID, COWARD}, 13420: {INTREPID}, 13390: {INTREPID},
    13391: {INTREPID}, 13408: {INTREPID}, 13394: {PSYCHOPATH}, 13419: {PSYCHOPATH}, 13395: {PSYCHOPATH},
    13426: {PSYCHOPATH}, 13423: {PSYCHOPATH}, 13421: {COWARD}, 13405: {COWARD}, 13393: {COWARD}, 13392: {COWARD}}
PUTS_ON = {13386: INTREPID, 13409: INTREPID, 13388: PSYCHOPATH, 13414: PSYCHOPATH, 13387: COWARD, 13406: COWARD}
BOCCIARA, RETENTION, INTREPID_MASK, PSYCHOPATH_MASK = 13419, 13390, 13386, 13388
STATS = dict({key: 0 for key in (
    'pow', 'cridam', 'heals', 'final', 'negfinal', 'perspedam', 'perweadam', 'permedam', 'perrandam',
    'earthdam', 'firedam', 'waterdam', 'airdam', 'neutdam', 'pshdam')},
    str=300, int=300, cha=300, agi=300, dam=30, ch=20, hp=3500)


def _turn(ap, only=None, **stats):
    spells = [spell for spell in castable_spells('Masqueraider', 200, 'dofus2')
              if only is None or spell.spell_id in only]
    ids = {spell.name: spell.spell_id for spell in spells}
    return [ids[name] for name, _damage in best_turn(
        dict(STATS, **stats), spells, ap, game_version='dofus2', caster_level=200)[1]]


def _can_be_cast(order, mask):
    changes = 0
    for spell_id in order:
        if spell_id in PUTS_ON:
            mask, changes = PUTS_ON[spell_id], changes + 1
        elif mask not in WORN.get(spell_id, {mask}):
            return False
    return changes < 2


class ATurnWearsTheMaskEachSpellAsksTests(SimpleTestCase):

    def test_every_cast_of_the_best_turn_is_open_under_the_mask_worn_then(self):
        for ap in (8, 11, 12):
            for raised in ('str', 'int', 'cha', 'agi'):
                order = _turn(ap, **{raised: 900})
                with self.subTest(ap=ap, raised=raised, order=order):
                    self.assertTrue(order)
                    self.assertTrue(any(_can_be_cast(order, mask) for mask in (INTREPID, PSYCHOPATH, COWARD)))

    def test_two_spells_of_two_masks_need_the_mask_cast_between_them(self):
        both = {BOCCIARA, RETENTION}
        self.assertEqual(1, len(set(_turn(5, both))))
        self.assertEqual([BOCCIARA, INTREPID_MASK, RETENTION], _turn(5, both | {INTREPID_MASK}))

    def test_a_low_level_spell_of_a_mask_is_still_cast_before_the_mask_is_learned(self):
        spells = castable_spells('Masqueraider', 1, 'dofus2')
        self.assertTrue(best_turn(dict(STATS), spells, 6, game_version='dofus2', caster_level=1)[1])

    def test_a_mask_ticked_as_standing_leaves_only_the_spells_it_opens(self):
        name = next(spell.name for spell in castable_spells('Masqueraider', 200, 'dofus2')
                    if spell.spell_id == PSYCHOPATH_MASK)
        left = {spell.spell_id for spell in castable_spells('Masqueraider', 200, 'dofus2', standing={name: 'n1'})}
        self.assertIn(BOCCIARA, left)
        self.assertEqual(set(), {spell_id for spell_id in left if PSYCHOPATH not in WORN.get(spell_id, {PSYCHOPATH})})


class TheReaderTests(SimpleTestCase):

    def _asked(self, *criteria):
        generator = itemscraper_module('generate_damage_spells')
        kept, generator.MASK_STATES = generator.MASK_STATES, frozenset((INTREPID, PSYCHOPATH, COWARD))
        try:
            return generator._mask_states({'levels': [{'states_criterion': found} for found in criteria]}, {})
        finally:
            generator.MASK_STATES = kept

    def test_the_dofus_2_run_reads_the_masks(self):
        self.assertTrue(itemscraper_module('generate_damage_spells').MASK_STATES_READ_BY_VERSION['dofus2'])

    def test_one_mask_is_needed_and_two_masks_bar_the_third(self):
        self.assertEqual({'needs': [[PSYCHOPATH]] * 2, 'forbids': [[INTREPID, COWARD]] * 2},
                         self._asked('HS=99', 'HS=99&HS!7'))
        self.assertEqual({'forbids': [[COWARD]]}, self._asked('HS=98|HS=99'))

    def test_a_spell_open_without_a_mask_asks_nothing(self):
        for criterion in (None, '', 'HS!7', 'HS=3', 'HS=99|HS=3'):
            with self.subTest(criterion=criterion):
                self.assertIsNone(self._asked(criterion))

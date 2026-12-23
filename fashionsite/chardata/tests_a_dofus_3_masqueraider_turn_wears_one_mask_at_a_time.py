# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dofus 3 Masqueraider wears one mask at a time: a turn casts what each asks for, and changing mask ends the boost of the one before."""
from django.test import SimpleTestCase

from chardata.spell_combo import (best_turn, boosts_ended, castable_spells, counter_views_by_cast, has_held_state_hits,
                                  mark_state_swaps, same_turn)
from chardata.turn_reach import HIT_REACH, MELEE, RANGED

VERSIONS = ('dofus3', 'beta')
INTREPID, PSYCHOPATHIC, COWARDLY = MASK_STATES = 98, 99, 100
# {mask: the state it puts on}
MASKS = {13386: INTREPID, 13409: INTREPID, 13388: PSYCHOPATHIC, 13414: PSYCHOPATHIC,
         13406: COWARDLY, 13387: COWARDLY}
PSYCHOPATH_MASK, POLTROON_MASK, INTREPID_MASK = 13388, 13406, 13386
# {spell: the masks its criterion lets it be cast under}
CAST_UNDER = {13393: {COWARDLY}, 13392: {COWARDLY}, 13390: {INTREPID}, 13394: {PSYCHOPATHIC},
              13425: {INTREPID, COWARDLY}, 13415: {INTREPID, PSYCHOPATHIC}, 13403: set(MASK_STATES)}
STATS = dict({key: 0 for key in (
    'pow', 'cridam', 'heals', 'final', 'negfinal', 'perspedam', 'perweadam', 'permedam', 'perrandam',
    'earthdam', 'firedam', 'waterdam', 'airdam', 'neutdam', 'pshdam')},
    str=100, int=100, cha=100, agi=100, dam=30, ch=20, hp=3500)


def _spells(version, **kwargs):
    return castable_spells('Masqueraider', 200, version, **kwargs)


def _turn(version, spells, ap, reach=None, **stats):
    reaches = {'reach': reach} if reach else {}
    found = dict(STATS, **stats, **({HIT_REACH: reach} if reach else {}))
    return best_turn(found, spells, ap, game_version=version, caster_level=200, **reaches)


class TheMasksTests(SimpleTestCase):

    def test_each_mask_puts_its_state_on_in_place_of_the_two_others(self):
        for version in VERSIONS:
            by_id = {spell.spell_id: spell for spell in _spells(version)}
            for spell_id, state in MASKS.items():
                with self.subTest(version=version, spell=by_id[spell_id].name):
                    self.assertEqual({state}, by_id[spell_id].gives_states & set(MASK_STATES))
                    self.assertEqual(set(MASK_STATES) - {state}, by_id[spell_id].takes_states)

    def test_a_spell_is_cast_under_the_masks_its_criterion_names(self):
        for version in VERSIONS:
            by_id = {spell.spell_id: spell for spell in _spells(version)}
            for spell_id, under in CAST_UNDER.items():
                with self.subTest(version=version, spell=by_id[spell_id].name):
                    spell = by_id[spell_id]
                    self.assertEqual(under, {state for state in MASK_STATES
                                             if spell.needs_states <= {state}
                                             and state not in spell.forbids_states})


class TheTurnTests(SimpleTestCase):

    def test_every_cast_of_a_turn_finds_its_mask_on(self):
        for version in VERSIONS:
            spells = {spell.name: spell for spell in _spells(version)}
            for element in ('str', 'int', 'cha', 'agi'):
                for ap in (8, 12):
                    for reach in (None, MELEE, RANGED):
                        turn = _turn(version, list(spells.values()), ap, reach, **{element: 800})[1]
                        with self.subTest(version=version, element=element, ap=ap, reach=reach,
                                          turn=[name for name, _damage in turn]):
                            self.assertTrue(turn)
                            self.assertTrue(any(self._castable(turn, spells, mask) for mask in MASK_STATES))
                            self.assertLessEqual(sum(spells[name].spell_id in MASKS for name, _damage in turn), 1)

    @staticmethod
    def _castable(turn, spells, mask):
        for name, _damage in turn:
            spell = spells[name]
            if not spell.needs_states <= {mask} or mask in spell.forbids_states:
                return False
            mask = next(iter(spell.gives_states & set(MASK_STATES)), mask)
        return True

    def test_no_turn_keeps_the_boost_of_a_mask_another_replaced(self):
        for version in VERSIONS:
            spells = _spells(version)
            ended = {spells[index].spell_id: {spells[other].spell_id for other in others}
                     for index, others in boosts_ended(spells).items()}
            with self.subTest(version=version):
                self.assertIn(PSYCHOPATH_MASK, ended[POLTROON_MASK])
                self.assertIn(POLTROON_MASK, ended[PSYCHOPATH_MASK])
                self.assertIn(PSYCHOPATH_MASK, ended[INTREPID_MASK])
                self.assertEqual(set(MASKS), set(ended))

    def test_a_mask_that_deals_nothing_is_cast_to_reach_the_spells_of_its_state(self):
        for version in VERSIONS:
            spells = _spells(version)
            without = [spell for spell in spells if spell.spell_id not in MASKS]
            with self.subTest(version=version):
                self.assertGreater(_turn(version, spells, 8, int=800)[0],
                                   _turn(version, without, 8, int=800)[0])


class TheHitOfAPsychopathicCasterTests(SimpleTestCase):

    CARNAVALO = 18651
    EVERY_VERSION = VERSIONS + ('dofus2',)

    def _named(self, version, *spell_ids):
        return [next(spell for spell in _spells(version) if spell.spell_id == spell_id) for spell_id in spell_ids]

    @staticmethod
    def _base(castable):
        return {(row.min_dam, row.max_dam) for rows in castable.alternatives for row in rows}

    def test_carnavalo_lands_its_stronger_rows_after_a_psychopathic_mask_alone(self):
        for version in self.EVERY_VERSION:
            carnavalo, psychopath, poltroon, intrepid = spells = self._named(
                version, self.CARNAVALO, PSYCHOPATH_MASK, POLTROON_MASK, INTREPID_MASK)
            for before, base in (((), (24, 28)), ((psychopath,), (39, 43)), ((poltroon,), (24, 28)),
                                 ((intrepid,), (24, 28)), ((psychopath, poltroon), (24, 28)),
                                 ((poltroon, psychopath), (39, 43))):
                order = [(spell.name, 0) for spell in before + (carnavalo,)]
                with self.subTest(version=version, order=[name for name, _damage in order]):
                    self.assertEqual({base}, self._base(counter_views_by_cast(spells, order)[-1][0]))

    def test_a_turn_begun_in_the_mask_a_cast_asks_for_lands_them_too(self):
        for version in self.EVERY_VERSION:
            carnavalo, furia, poltroon = spells = self._named(version, self.CARNAVALO, 13394, POLTROON_MASK)
            for before, base in (((), (39, 43)), ((furia,), (39, 43)), ((furia, poltroon), (24, 28))):
                order = [(spell.name, 0) for spell in before + (carnavalo,)]
                with self.subTest(version=version, order=[name for name, _damage in order]):
                    self.assertEqual({base}, self._base(counter_views_by_cast(spells, order)[-1][0]))

    def test_the_best_turn_puts_the_mask_on_before_carnavalo_and_counts_its_stronger_rows(self):
        for version in self.EVERY_VERSION:
            carnavalo, psychopath = self._named(version, self.CARNAVALO, PSYCHOPATH_MASK)
            plain, _turn_alone = _turn(version, [carnavalo], 4, ch=0, agi=300)
            total, turn = _turn(version, [carnavalo, psychopath], 4, ch=0, agi=300)
            with self.subTest(version=version):
                self.assertEqual([psychopath.name, carnavalo.name], [name for name, _damage in turn])
                self.assertGreater(total, plain * 1.2)

    def test_the_best_turn_counts_carnavalo_as_its_casts_replay_it(self):
        for version in self.EVERY_VERSION:
            spells = _spells(version)
            for element in ('str', 'int', 'cha', 'agi'):
                found = dict(STATS, **{element: 800})
                total, turn = best_turn(found, spells, 11, game_version=version, caster_level=200)
                with self.subTest(version=version, element=element):
                    self.assertAlmostEqual(total, sum(damage for _name, damage in same_turn(
                        found, spells, 11, turn, game_version=version, caster_level=200)))

    def test_only_the_masqueraider_has_a_hit_told_by_the_state_it_holds(self):
        for version in self.EVERY_VERSION:
            with self.subTest(version=version):
                self.assertEqual({'Masqueraider'}, {char_class for char_class in ('Masqueraider', 'Pandawa', 'Rogue', 'Iop')
                                                    if has_held_state_hits(version, char_class)})

    def test_the_generator_names_the_state_of_the_rows_landing_in_place_of_the_plain_ones(self):
        from chardata.tests import itemscraper_module
        name = itemscraper_module('generate_damage_spells')._name_the_hit_of_a_caster_state
        plain = [('Hit in best element', [0]), ('', [1]), ('Hit in best element', [2]), ('', [3])]
        groups = {'a': [0, 1], 'b': [2, 3]}

        def rows(first, second):
            return [{'situation': mask} for mask in (first, first, second, second)]
        self.assertEqual([('Hit in best element', [0]), ('', [1]), ('State 99 - Hit in best element', [2]), ('', [3])],
                         name(plain, groups, rows('A,*e99|80,1,0', 'A,*E99|80,1,0')))
        for first, second in (('A,e99|', 'A,E99|'), ('A,*e99|', 'A,*E98|'), ('A,*E99|', 'A,*e99|'), ('A|', 'A,*E99|')):
            with self.subTest(first=first, second=second):
                self.assertEqual(plain, name(plain, groups, rows(first, second)))


class TheStandingMaskTests(SimpleTestCase):

    def test_a_mask_ticked_as_standing_bars_the_spells_of_the_others(self):
        for version in VERSIONS:
            name = next(spell.name for spell in _spells(version) if spell.spell_id == PSYCHOPATH_MASK)
            with self.subTest(version=version):
                left = _spells(version, standing={name: 'n1'})
                self.assertTrue(left)
                self.assertFalse([spell.name for spell in left if spell.name != name
                                  and (PSYCHOPATHIC in spell.forbids_states
                                       or PSYCHOPATHIC in spell.takes_states)])

    def test_the_spells_of_the_other_versions_swap_no_state_to_open_a_cast(self):
        for version in ('dofus2', 'touch', 'retro'):
            for char_class in ('Masqueraider', 'Pandawa'):
                if version != 'touch' and char_class == 'Masqueraider':
                    continue
                with self.subTest(version=version, char_class=char_class):
                    spells = castable_spells(char_class, 200, version)
                    self.assertEqual(spells, mark_state_swaps(spells, {}))
                    self.assertFalse([spell.name for spell in spells if spell.opens_casts])

# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dofus Touch damage turn spends the AP its casts surely give their caster, and swings no weapon once one forbids it."""
import copy
import itertools
import random
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from chardata.defense_turn import Aim, defense_rows
from chardata.spell_buffs import touch_spell_module
from chardata.spell_combo import WeaponCastable, ap_back, ap_back_by_cast, ap_back_for_version, castable_spells
from chardata.spells_view import _localized_spell_name
from chardata.tests_a_turn_spends_the_ap_its_casts_surely_give import (
    FIRST, TOP, _by_id, _by_name, _effect, _every_order, _gives, _marks, _module, _read, _read_apart, _spell, _turn,
    _without_the_table)
from fashionistapulp.dofus_constants import NEUTRAL, BaseDamage

TOUCH_VERSIONS = ('touch', 'touchbeta')
PRECIPITATION, MUMMIFICATION, VIGOROUS_MASK, CAPER, SCENT = 8289, 7983, 6121, 6105, 7443
NO_FIGHT = 151


def _weapon(cost=4):
    return WeaponCastable(SimpleNamespace(
        name='Invented sword', ap=cost, uses_per_turn=1, crit_chance=0, element_maged=None,
        non_crit_hits={NEUTRAL: [BaseDamage(60, 70, 'earth')]}, crit_hits={}))


class TheGeneratorReadsTheTouchShapesOfApTests(SimpleTestCase):

    def _takes(self, amount, mask='a,A', radius=3, shape='C'):
        return _effect('-#1 to #2 AP', amount, 0, mask, 168, duration=1,
                       zone={'shape': ord(shape), 'param1': radius, 'param2': 0})

    def test_ap_the_same_cast_takes_from_the_fighters_around_it_is_not_given(self):
        table, left_out = _read(_spell(1, self._takes(3), _gives(3)))
        self.assertIsNone(table)
        self.assertEqual({1: ['taken back by the cast']}, left_out)

    def test_ap_taken_from_the_enemies_or_from_the_cell_aimed_at_leaves_the_gift_whole(self):
        for name, taken in (('enemies', self._takes(3, 'A')), ('one cell', self._takes(3, shape='P'))):
            with self.subTest(taken_from=name):
                table, left_out = _read(_spell(1, taken, _gives(3), low=1))
                self.assertEqual([3, 0], [table['steps'][0][0][0], len(left_out)])

    def test_a_boost_asking_for_a_state_worn_for_good_stays_counted(self):
        module = _module()
        power = _effect('#1 to #2 power', 150, 0, 'C,E%d' % NO_FIGHT, effect_metadata={
            'category': 0, 'characteristic': 25, 'bonus_type': 1, 'description': {'en': '#1 to #2 power'}})
        for duration, marked in ((-1, False), (1, True)):
            spells = (_spell(1, _gives(1), max_stack=1), _spell(2, dict(_marks(NO_FIGHT, 'C'), duration=duration)),
                      _spell(3, power))
            table = module.ClassReader({spell['ankama_id']: spell for spell in spells},
                                       module.gd.kinds_by_wording('dofus3'), spells, set(),
                                       {FIRST + 3: {'pow'}}).table()
            bare = [step for entry in table['spells'] if entry['spell_id'] == FIRST + 3
                    for step in table['steps'][entry['steps'][0]] if len(step) > 2]
            with self.subTest(duration=duration):
                self.assertEqual(marked, bool(bare))


class TheTouchTablesHoldWhatTheRowsSayTests(SimpleTestCase):

    def test_precipitation_gives_six_at_its_last_rank_five_before_and_takes_four_or_three_the_turn_after(self):
        for version, (level, given, lost) in itertools.product(TOUCH_VERSIONS, ((TOP, 6, 4), (199, 5, 3), (100, 5, 3))):
            castable = _by_id(castable_spells('Iop', level, version))[PRECIPITATION]
            with self.subTest(version=version, level=level):
                self.assertEqual((2, given, 1, lost), (castable.cost, ap_back(castable), castable.limit,
                                                       castable.ap_lost_next_turn))

    def test_mummification_gives_two_ap_beside_its_power(self):
        for version in TOUCH_VERSIONS:
            castable = _by_id(castable_spells('Xelor', TOP, version))[MUMMIFICATION]
            with self.subTest(version=version):
                self.assertEqual((3, 2, 1, {'pow': 250}),
                                 (castable.cost, ap_back(castable), castable.limit, castable.buff_deltas(1)))

    def test_a_cast_giving_no_more_than_it_costs_and_nothing_else_is_no_cast_of_the_turn(self):
        for version in TOUCH_VERSIONS:
            self.assertIn(VIGOROUS_MASK, {entry['spell_id'] for entry in
                                          ap_back_for_version(version)['Masqueraider']['spells']})
            self.assertNotIn(VIGOROUS_MASK, _by_id(castable_spells('Masqueraider', TOP, version)))

    def test_the_power_a_mask_worn_for_good_opens_stays_in_the_turn(self):
        for version in TOUCH_VERSIONS:
            caper = _by_id(castable_spells('Masqueraider', TOP, version))[CAPER]
            with self.subTest(version=version):
                self.assertTrue(caper.buffs)
                self.assertFalse(getattr(caper, 'ap_steps', None))

    def test_a_scent_that_refunds_the_ap_it_takes_gives_none_on_either_panel(self):
        for version in TOUCH_VERSIONS:
            entry = next(entry for entry in defense_rows(version)['Ecaflip'] if entry['spell_id'] == SCENT)
            found = [Aim(entry['parts'], aim['cast']).at(frozenset(), frozenset()).ap
                     for aim in entry['rows'][-1].values()]
            with self.subTest(version=version):
                self.assertEqual({0}, set(found))
                self.assertNotIn('Ecaflip', ap_back_for_version(version))

    def test_what_is_not_counted_is_named_with_its_reason(self):
        for version in TOUCH_VERSIONS:
            named = {entry['name']: entry['why'] for entries in
                     touch_spell_module(version).TOUCH_AP_BACK_NOT_COUNTED.values() for entry in entries}
            with self.subTest(version=version):
                self.assertEqual(['taken back by the cast'], named['Odorat'])
                self.assertEqual(['chance'], named['Roulette'])
                self.assertEqual(['state'], named['Flèche de Poursuite'])
                self.assertEqual(['condition'], named["Flèche d'Abolition"])
                self.assertEqual([['trigger'], ['trigger']], [named['Griffe Joueuse'], named['Contrat']])

    def test_the_casts_of_ap_alone_are_named_in_each_language_of_the_game(self):
        self.assertEqual(['Precipitation', 'Précipitation', 'Precipitación', 'Precipitação'],
                         [_localized_spell_name('Précipitation', language, 'touch', PRECIPITATION)
                          for language in ('en', 'fr', 'es', 'pt')])


class TheTouchTurnSpendsTheApItsCastsGiveTests(SimpleTestCase):

    def test_precipitation_comes_first_and_the_casts_after_it_spend_four_ap_more(self):
        for version in TOUCH_VERSIONS:
            spells = castable_spells('Iop', TOP, version)
            with _without_the_table():
                plain = castable_spells('Iop', TOP, version)
            for ap in (6, 10, 12):
                total, order = _turn(spells, ap, version)
                with self.subTest(version=version, ap=ap):
                    self.assertEqual('Précipitation', order[0][0])
                    self.assertAlmostEqual(_turn(plain, ap + 4, version)[0], total)
                    self.assertGreater(total, _turn(plain, ap, version)[0])

    def test_the_weapon_is_swung_before_the_cast_that_forbids_it_and_never_after(self):
        weapon = _weapon()
        for version in TOUCH_VERSIONS:
            spells = _by_id(castable_spells('Iop', TOP, version))
            giver = spells[PRECIPITATION]
            dear = next(spell for spell in spells.values() if spell.cost == 3 and spell.alternatives)
            with self.subTest(version=version):
                _total, order = _turn([weapon, giver, dear], 6, version)
                self.assertEqual([weapon.name, 'Précipitation', dear.name], [name for name, _damage in order][:3])
                _total, order = _turn([weapon, giver], 6, version)
                self.assertEqual([weapon.name], [name for name, _damage in order])

    def test_the_turn_is_the_best_of_every_order_of_casts(self):
        draw = random.Random(20261219)
        given = 0
        for trial in range(16):
            version, (char_class, number) = draw.choice(TOUCH_VERSIONS), draw.choice(
                (('Iop', PRECIPITATION), ('Xelor', MUMMIFICATION)))
            spells = [spell for spell in castable_spells(char_class, TOP, version)
                      if not (_read_apart(spell) or spell.needs_states or spell.forbids_states)]
            others = [spell for spell in spells if spell.spell_id != number]
            few = [_by_id(spells)[number]] + draw.sample(others, 3)
            ap = draw.randint(3, 8)
            total, order = _turn(few, ap, version)
            given += any(ap_back_by_cast(few, order))
            with self.subTest(trial=trial, version=version, spells=[spell.name for spell in few], ap=ap):
                self.assertAlmostEqual(_every_order(few, ap, version), total)
        self.assertGreater(given, 5)

    def test_no_turn_casts_two_spells_that_lock_each_other(self):
        for version in TOUCH_VERSIONS:
            locking = 0
            for char_class, entries in defense_rows(version).items():
                locks = {entry['spell_id']: {arg for part in entry['parts'] for _mine, _theirs, op, arg in part
                                             if op == 'lock'} for entry in entries}
                locking += any(locks.values())
                cast = set(_by_id(castable_spells(char_class, TOP, version)))
                both = {(number, other) for number in cast for other in locks.get(number, ())
                        if other in cast and other != number}
                with self.subTest(version=version, char_class=char_class):
                    self.assertEqual(set(), both)
            self.assertGreater(locking, 0)


class TheTouchGeneratorWritesTheApTablesTests(SimpleTestCase):

    def test_a_reworded_ap_effect_stops_the_run(self):
        from chardata.tests import itemscraper_module
        rows = itemscraper_module('touch_spell_rows')
        effects = {str(number): {'descriptionId': wording} for number, wording in rows.AP_WORDINGS.items()}
        effects['168']['descriptionId'] = '#1 MP'
        with self.assertRaises(SystemExit):
            rows.ap_back('touch', {('Effects', 'en'): effects}, {}, {})

    def test_the_states_without_weapon_are_the_ones_the_client_marks(self):
        from chardata.tests import itemscraper_module
        self.assertEqual({7}, itemscraper_module('get_spells_touch').states_without_weapon(
            {'7': {'preventsFight': True}, '8': {'preventsFight': False}, '9': {}}))


class TheWeaponOfTheOtherVersionsIsUntouchedTests(SimpleTestCase):

    def test_precipitation_bars_no_weapon_where_its_state_lands_on_the_others_only(self):
        weapon = _weapon(5)
        for version in ('dofus3', 'beta', 'dofus2'):
            giver = next(spell for spell in castable_spells('Iop', TOP, version) if spell.name == 'Precipitation')
            _total, order = _turn([weapon, giver], 2, version)
            with self.subTest(version=version):
                self.assertEqual(['Precipitation', weapon.name], [name for name, _damage in order])

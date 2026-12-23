# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Dofus 2 opens the Pandawa throws while a fighter is carried: each throw uses up one carry, and picking up asks to be sober."""
from django.test import SimpleTestCase

from chardata.spell_combo import best_turn, castable_spells
from chardata.tests import itemscraper_module

# The rows of effect 51 and the statesCriterion HS=3 of the 2.73 client
THROWS = {12788, 12793, 12808, 12811, 12823}
PICK_UPS = {12787, 12810}
STATS = dict({key: 0 for key in (
    'pow', 'cridam', 'heals', 'final', 'negfinal', 'perspedam', 'perweadam', 'permedam', 'perrandam',
    'earthdam', 'firedam', 'waterdam', 'airdam', 'neutdam', 'pshdam')},
    str=300, int=300, cha=300, agi=300, dam=30, ch=20, hp=3500)


def _turn(ap, only=None, **stats):
    spells = [spell for spell in castable_spells('Pandawa', 200, 'dofus2')
              if only is None or spell.spell_id in only]
    ids = {spell.name: spell.spell_id for spell in spells}
    return [ids[name] for name, _damage in best_turn(
        dict(STATS, **stats), spells, ap, game_version='dofus2', caster_level=200)[1]]


def _throws_what_it_carries(order):
    carried = True
    for spell_id in order:
        if spell_id in PICK_UPS:
            carried = True
        elif spell_id in THROWS:
            if not carried:
                return False
            carried = False
    return True


class ATurnThrowsWhatItCarriesTests(SimpleTestCase):

    def test_every_throw_of_the_best_turn_has_a_fighter_to_throw(self):
        for ap in (7, 11, 12):
            for stats in ({'str': 900}, {'int': 900}, {'cha': 900}, {'agi': 900}, {}):
                order = _turn(ap, **stats)
                with self.subTest(ap=ap, stats=stats, order=order):
                    self.assertTrue(order)
                    self.assertTrue(_throws_what_it_carries(order))

    def test_a_second_throw_costs_the_action_point_of_a_pick_up(self):
        propulsion, brandy = 12788, 12808
        self.assertEqual([propulsion], _turn(4, {propulsion, brandy}))
        self.assertEqual([12787, propulsion], _turn(4, {propulsion, brandy, 12787}))
        order = _turn(5, {propulsion, brandy, 12787})
        self.assertEqual([12787], order[1:2])
        self.assertEqual({propulsion, brandy}, {order[0], order[2]})


class TheReaderTests(SimpleTestCase):

    def _states(self, criterion, *effects):
        rows = [dict({'value': 0, 'target_mask': 'a,A', 'delay': 0}, **row) for row in effects]
        return itemscraper_module('generate_damage_spells')._carry_states(
            {'levels': [{'states_criterion': criterion, 'effects': rows}]})

    def test_a_throw_asks_for_the_carried_fighter_and_lets_it_go(self):
        self.assertEqual({'needs': [[3]], 'takes': [[3]]}, self._states('HS=3', {'effect_id': 51}))

    def test_a_throw_open_without_a_carried_fighter_asks_nothing(self):
        self.assertIsNone(self._states(None, {'effect_id': 51}))

    def test_a_pick_up_asks_to_be_sober_and_to_carry_nobody(self):
        self.assertEqual({'forbids': [[3, 498]], 'gives': [[3]]},
                         self._states('HS=3|(HS=3531&HS!1&HS!8)', {'effect_id': 50}))

    def test_a_drink_gives_the_drunk_state_and_sobering_up_ends_it(self):
        self.assertEqual({'gives': [[498]]}, self._states(
            None, {'effect_id': 950, 'value': 498, 'target_mask': 'c'}))
        self.assertEqual({'takes': [[498]]}, self._states(
            None, {'effect_id': 950, 'value': 3531, 'target_mask': 'C'}))
        self.assertEqual({'needs': [[498]]}, self._states('HS=498', {'effect_id': 99}))

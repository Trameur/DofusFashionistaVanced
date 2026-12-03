# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A caster buff a spell casts on each fighter it hits stacks up to the cap of that cast's grade: one stack in the one-target turn, the cap fully buffed."""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from chardata.spell_buffs import compute_full_buff_stats, get_damage_spells_for_version
from chardata.spell_combo import Castable

MISERLINESS = 13362
VIOLENCE = 13137
VERSIONS = ('dofus2', 'dofus3', 'beta')
GRADE_3 = 2


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_damage_spells')


def _in_version(test, version):
    from fashionistapulp.structure import set_current_game_version
    test.addCleanup(set_current_game_version, 'dofus3')
    set_current_game_version(version)


def _spell(version, spell_id):
    return next(spell for spells in get_damage_spells_for_version(version).values()
                for spell in spells if spell.spell_id == spell_id)


def _power(value, mask='C', flags=0):
    return {'effect_id': 138, 'triggers': 'I', 'target_mask': mask, 'flags': flags,
            'dice': {'min': value, 'max': 0},
            'effect_metadata': {'characteristic': 25, 'bonus_type': 1,
                                'description': {'en': '#1{~1~2 to }#2 Power'}}}


def _cast(mask, grade=2, flags=0):
    return {'effect_id': 1160, 'triggers': 'I', 'target_mask': mask, 'flags': flags,
            'dice': {'min': 900001, 'max': grade}}


def _lookup(cap=10, value=20, mask='C'):
    return {900001: {'ankama_id': 900001, 'levels': [
        {'grade': 1, 'max_stack': 1, 'effects': []},
        {'grade': 2, 'max_stack': cap, 'effects': [_power(value, mask)]}]}}


def _raw(*rows):
    return {'ankama_id': 1, 'levels': [{'max_stack': 1, 'effects': list(rows)}]}


class TheShippedTablesTests(SimpleTestCase):

    def test_miserliness_stacks_ten_times_in_every_version(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(10, _spell(version, MISERLINESS).stacks)

    def test_one_cast_of_miserliness_gives_one_stack_in_the_turn(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                _in_version(self, version)
                cast = Castable(_spell(version, MISERLINESS), GRADE_3, crit=False)
                self.assertEqual({'pow': 50}, cast.buff_deltas(1))

    def test_miserliness_fully_buffed_adds_ten_entities_hit(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                only_it = {'Enutrof': [_spell(version, MISERLINESS)], 'default': []}
                with mock.patch('chardata.spell_buffs.get_damage_spells_for_version',
                                return_value=only_it):
                    stats = compute_full_buff_stats(
                        SimpleNamespace(char_class='Enutrof', level=200), version)
                self.assertEqual({'pow': 500}, stats)

    def test_dofus2_violence_keeps_one_stack_as_its_cast_row_is_for_the_client_only(self):
        self.assertEqual(1, _spell('dofus2', VIOLENCE).stacks)


class TheGeneratorReadsTheCapOfTheCastGradeTests(SimpleTestCase):

    def test_a_cast_on_each_fighter_hit_gives_its_grades_cap(self):
        spell = _raw(_power(20, flags=16), _cast('g,A'))
        self.assertEqual(10, _generator()._stack_limit_of_a_buff_cast_on_each_hit(
            spell, _lookup()))

    def test_a_cast_grade_that_does_not_stack_gives_nothing(self):
        spell = _raw(_power(20), _cast('g,A'))
        self.assertIsNone(_generator()._stack_limit_of_a_buff_cast_on_each_hit(
            spell, _lookup(cap=1)))

    def test_a_cast_on_the_caster_alone_is_not_one_per_fighter_hit(self):
        spell = _raw(_power(20), _cast('C'))
        self.assertIsNone(_generator()._stack_limit_of_a_buff_cast_on_each_hit(
            spell, _lookup()))

    def test_a_cast_row_only_the_tooltip_shows_gives_nothing(self):
        spell = _raw(_power(20), _cast('g,A', flags=16))
        self.assertIsNone(_generator()._stack_limit_of_a_buff_cast_on_each_hit(
            spell, _lookup()))

    def test_a_cast_grade_whose_buff_is_not_the_counted_one_gives_nothing(self):
        for lookup in (_lookup(value=30), _lookup(mask='a')):
            with self.subTest(lookup=lookup):
                spell = _raw(_power(20), _cast('g,A'))
                self.assertIsNone(_generator()._stack_limit_of_a_buff_cast_on_each_hit(
                    spell, lookup))

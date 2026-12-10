# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A fashionista-build carries the character's gender and the weapon element choice out and back in."""

import json
import unittest

from django.test import TestCase

from chardata import fashionista_build
from chardata.models import Char
from chardata.tests_an_exported_build_comes_back_the_same import (
    POINTS, _RoundTrip, _example_items)
from fashionistapulp import weapon_forge


def _old_payload(game='dofus3'):
    payload = fashionista_build.example_payload(game)
    del payload['gender']
    payload.pop('weapon_elements', None)
    return payload


def _codes(answer):
    return [(issue['code'], issue['path']) for issue in answer['warnings']]


class AnOldPayloadReadsAsBeforeTests(TestCase):

    def test_a_payload_without_the_new_fields_has_no_gender_and_no_weapon_choice(self):
        reading = fashionista_build.check(_old_payload())
        self.assertTrue(reading.valid, reading.errors)
        self.assertEqual([], reading.warnings)
        self.assertNotIn('gender', reading.build)
        self.assertEqual({}, reading.build['weapon_forge'])
        answer = fashionista_build.report(_old_payload())
        self.assertEqual((None, None), (answer['gender'], answer['weapon_elements']))

    def test_the_new_fields_change_nothing_else_in_the_build(self):
        old = fashionista_build.check(_old_payload()).build
        new = fashionista_build.check(dict(_old_payload(), gender='female',
                                           weapon_elements={'damage': 'water'})).build
        self.assertEqual((1, {'damage': ('water', 'strong')}),
                         (new.pop('gender'), new['weapon_forge']))
        new['weapon_forge'] = {}
        self.assertEqual(old, new)


class TheGenderIsReadTests(TestCase):

    def _read(self, gender):
        return fashionista_build.check(dict(_old_payload(), gender=gender))

    def test_male_female_and_their_numbers_are_read_in_any_case(self):
        for sent, gender in (('male', 0), ('female', 1), (' Female ', 1), ('MALE', 0),
                             (0, 0), (1, 1), (1.0, 1)):
            with self.subTest(sent=sent):
                reading = self._read(sent)
                self.assertEqual(([], gender), (reading.warnings, reading.build['gender']))

    def test_an_unknown_gender_is_a_warning_and_the_build_still_reads(self):
        for sent in ('robot', 2, -1, True, [], {'sex': 1}, ''):
            with self.subTest(sent=sent):
                reading = self._read(sent)
                self.assertTrue(reading.valid, reading.errors)
                self.assertEqual([('unknown_gender', 'gender')],
                                 [(w['code'], w['path']) for w in reading.warnings])
                self.assertNotIn('gender', reading.build)

    def test_the_validator_answers_the_gender_as_a_word(self):
        answer = fashionista_build.report(dict(_old_payload(), gender=1))
        self.assertEqual('female', answer['gender'])


class TheWeaponElementsAreReadTests(TestCase):

    def _read(self, weapon_elements, game='dofus3'):
        return fashionista_build.check(dict(_old_payload(game),
                                            weapon_elements=weapon_elements))

    def test_an_element_alone_is_the_strong_tier_and_an_object_names_its_tier(self):
        reading = self._read({'damage': 'Fire',
                              'steal': {'element': 'air', 'tier': 'weak'},
                              'heal': {'element': 'neutral'}})
        self.assertEqual([], reading.warnings)
        self.assertEqual({'damage': ('fire', 'strong'), 'steal': ('air', 'weak'),
                          'heal': None}, reading.build['weapon_forge'])

    def test_an_unknown_value_is_a_warning_and_the_rest_is_kept(self):
        reading = self._read({'damage': 'plasma', 'steal': {'element': 'earth', 'tier': 'huge'},
                              'shield': 'fire', 'heal': {'element': 'water', 'colour': 1}})
        self.assertTrue(reading.valid, reading.errors)
        self.assertEqual({('unknown_weapon_element', 'weapon_elements.damage'),
                          ('unknown_weapon_element', 'weapon_elements.steal'),
                          ('unknown_weapon_element', 'weapon_elements.shield'),
                          ('unknown_field', 'weapon_elements.heal.colour')},
                         {(w['code'], w['path']) for w in reading.warnings})
        self.assertEqual({'heal': ('water', 'strong')}, reading.build['weapon_forge'])

    def test_a_field_that_is_not_an_object_is_a_warning(self):
        reading = self._read('fire')
        self.assertTrue(reading.valid, reading.errors)
        self.assertEqual([('unknown_weapon_element', 'weapon_elements')],
                         [(w['code'], w['path']) for w in reading.warnings])
        self.assertEqual({}, reading.build['weapon_forge'])

    def test_what_the_game_does_not_offer_is_a_warning(self):
        self.assertNotIn('heal', weapon_forge.kinds('touch'))
        self.assertNotIn('medium', weapon_forge.tiers('dofus3', 'damage'))
        for game, sent, path in (
                ('touch', {'heal': 'fire'}, 'weapon_elements.heal'),
                ('touch', {'heal': 'neutral'}, 'weapon_elements.heal'),
                ('dofus3', {'damage': {'element': 'fire', 'tier': 'medium'}},
                 'weapon_elements.damage')):
            with self.subTest(game=game, sent=sent):
                reading = self._read(sent, game)
                self.assertTrue(reading.valid, reading.errors)
                self.assertEqual([('weapon_element_not_in_game', path)],
                                 [(w['code'], w['path']) for w in reading.warnings])
                self.assertEqual({}, reading.build['weapon_forge'])

    def test_the_validator_answers_the_choice_in_the_written_shape(self):
        answer = fashionista_build.report(dict(_old_payload(),
                                               weapon_elements={'damage': 'earth',
                                                                'heal': 'neutral'}))
        self.assertEqual({'damage': {'element': 'earth', 'tier': 'strong'},
                          'heal': {'element': 'neutral'}}, answer['weapon_elements'])

    def test_the_examples_and_the_schema_carry_both_fields(self):
        for game in ('dofus3', 'retro', 'touch'):
            with self.subTest(game=game):
                payload = fashionista_build.example_payload(game)
                answer = fashionista_build.report(payload)
                self.assertEqual(([], 'male'), (answer['warnings'], answer['gender']))
                self.assertEqual(payload['weapon_elements'], answer['weapon_elements'])
        properties = fashionista_build.json_schema()['properties']
        self.assertTrue({'gender', 'weapon_elements'} <= set(properties))
        try:
            import jsonschema
        except ImportError:
            raise unittest.SkipTest('jsonschema not installed')
        jsonschema.validate(dict(_old_payload(), gender=1,
                                 weapon_elements={'damage': 'fire',
                                                  'heal': {'element': 'neutral'}}),
                            fashionista_build.json_schema(),
                            cls=jsonschema.Draft202012Validator)


class TheExportCarriesThemBackTests(_RoundTrip):

    def _original(self, gender, choice):
        char = self._build('dofus3', _example_items('dofus3'), 'Iop', 200,
                           dict.fromkeys(POINTS, 100), {},
                           {'ap_exo': True, 'mp_exo': False, 'range_exo': False})
        char.gender = gender
        char.weapon_forge = weapon_forge.write_choice(choice)
        char.save(update_fields=['gender', 'weapon_forge'])
        return char

    def test_a_female_build_with_a_chosen_element_comes_back_the_same(self):
        choice = {'damage': ('water', 'weak'), 'heal': None}
        original = self._original(1, choice)
        payload = self._export(original)
        self.assertEqual('female', payload['gender'])
        self.assertEqual({'damage': {'element': 'water', 'tier': 'weak'},
                          'heal': {'element': 'neutral'}}, payload['weapon_elements'])
        answer = fashionista_build.report(payload)
        self.assertEqual(([], True), (answer['warnings'], answer['valid']))
        _preview, copy = self._send_back_and_confirm(payload, 'Iop')
        self._assert_same(original, copy)
        self.assertEqual(1, copy.gender)
        self.assertEqual(choice, weapon_forge.read_choice(copy.weapon_forge))

    def test_a_build_without_a_choice_writes_no_weapon_field_and_stays_male(self):
        original = self._original(0, {})
        payload = self._export(original)
        self.assertEqual('male', payload['gender'])
        self.assertNotIn('weapon_elements', payload)
        _preview, copy = self._send_back_and_confirm(payload, 'Iop')
        self.assertEqual((0, ''), (copy.gender, copy.weapon_forge))

    def test_an_old_payload_creates_a_male_build_with_no_weapon_choice(self):
        payload = json.loads(json.dumps(_old_payload()))
        _preview, copy = self._send_back_and_confirm(payload, 'Iop')
        self.assertEqual(1, Char.objects.count())
        self.assertEqual((0, ''), (copy.gender, copy.weapon_forge))

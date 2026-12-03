# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dofus 2 spell growing after each cast, whose template has no stack cap, stops growing at the max_stack of the grade whose row the fight applies."""
from unittest import mock

from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version

MARROW_BONE = 13762
CARCASS = 13768
MARKER = 13761
VERSION = 'dofus2'
QUOTE = 'Les dommages du sort sont augmentés après chaque lancer si la cible est la Proie.'
OWN_MAX_STACKS = [2, 3, 4]
MARKER_MAX_STACK = 4
PER_STACK = [6, 7, 8]
BOOSTS = {MARROW_BONE: [6, 7, 8], CARCASS: [4, 5, 6]}
TOOLTIP_ONLY = 16


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_damage_spells')


def _spell(spell_id):
    return next(spell for spells in get_damage_spells_for_version(VERSION).values()
                for spell in spells if spell.spell_id == spell_id)


def _boost(boost, mask='C', flags=None, owner=MARROW_BONE):
    return {'effect_id': 293, 'dice': {'min': owner, 'max': 0}, 'value': boost, 'duration': 3,
            'delay': 0, 'target_mask': mask, 'triggers': 'I', 'flags': flags, 'random': 0}


def _cast_on_the_caster(grade):
    return {'effect_id': 792, 'dice': {'min': MARKER, 'max': grade}, 'value': 0, 'duration': 0,
            'delay': 0, 'target_mask': 'C', 'triggers': 'I', 'flags': None, 'random': 0}


def _raw(own_flags=TOOLTIP_ONLY, max_stacks=OWN_MAX_STACKS, caps=(None, None, None),
         spell_id=MARROW_BONE, casts=True):
    """Marrow Bone's 2.73 rows as the scraper hands them: a template boost with no cap, its own boost row, a cast of the marker on the caster."""
    levels = [{'grade': grade, 'max_stack': cap, 'max_cast_per_turn': 3,
               'max_cast_per_target': 2,
               'effects': ([_cast_on_the_caster(grade + 1)] if casts else [])
               + [_boost(boost, flags=own_flags, owner=spell_id)],
               'critical_effects': []}
              for grade, (cap, boost) in enumerate(zip(max_stacks, PER_STACK), 1)]
    row = {'element': 'WATER', 'ranges': ['12-14', '16-19', '21-24'], 'situation': 'a,A|',
           'triggers': 'I'}
    return {'ankama_id': spell_id, 'name_en': 'Probe', 'level_requirements': [1, 67, 133],
            'description_fr': 'Occasionne des dommages Eau.\n' + QUOTE, 'levels': levels,
            'damage_templates': {'normal': [row],
                                 'critical': [dict(row, ranges=['15-17', '20-22', '25-29'])],
                                 'stackable_damage': {'per_stack': list(PER_STACK),
                                                      'max_stacks': list(caps)}}}


def _marker(cap=MARKER_MAX_STACK, flags=None, values=PER_STACK, mask='C,*E3513'):
    """The marker spell 13761: grades 2 to 4 apply the boost on the caster at the Prey state."""
    return {'ankama_id': MARKER, 'levels': [
        {'grade': grade, 'max_stack': cap, 'effects': [_boost(value, mask=mask, flags=flags)],
         'critical_effects': []}
        for grade, value in enumerate(values, 2)]}


CLIMBS_TO_4 = [['12-14', '16-19', '21-24'],
               ['18-20', '23-26', '29-32'],
               ['24-26', '30-33', '37-40'],
               ['30-32', '37-40', '45-48'],
               ['36-38', '44-47', '53-56']]
HOLDS_AT_2_AND_3 = [['12-14', '16-19', '21-24'],
                    ['18-20', '23-26', '29-32'],
                    ['24-26', '30-33', '37-40'],
                    ['24-26', '37-40', '45-48'],
                    ['24-26', '37-40', '53-56']]


class TheGeneratorReadsTheCapOfTheGradeApplyingTheBoostTests(SimpleTestCase):

    def _convert(self, raw, marker=None):
        gen = _generator()
        lookup = {MARKER: marker} if marker else {}
        with mock.patch.object(gen, 'RECAST_STACKS', gen.RECAST_STACKS_BY_VERSION[VERSION]):
            return gen.convert_spell(raw, spell_lookup=lookup)

    def test_a_tooltip_only_boost_takes_the_max_stack_of_the_grade_it_casts_on_the_caster(self):
        entry = self._convert(_raw(), _marker())
        self.assertTrue(entry.stacks_on_recast)
        self.assertTrue(entry.recast_needs_prey)
        self.assertEqual(entry.aggregates, [('Stack %d' % stack, [stack]) for stack in range(5)])
        self.assertEqual(entry.non_crit_ranges, CLIMBS_TO_4)

    def test_an_applied_boost_of_its_own_keeps_its_own_grades_max_stack(self):
        entry = self._convert(_raw(own_flags=None), _marker())
        self.assertEqual(entry.non_crit_ranges, HOLDS_AT_2_AND_3)

    def test_no_grade_applying_the_boost_with_a_cap_stops_the_generator(self):
        cases = {
            'marker uncapped': (_raw(), _marker(cap=-1)),
            'marker row tooltip only': (_raw(), _marker(flags=TOOLTIP_ONLY)),
            'marker boosts another value': (_raw(), _marker(values=[1, 2, 3])),
            'marker hits the target': (_raw(), _marker(mask='A')),
            'no marker cast': (_raw(casts=False), _marker()),
            'marker missing': (_raw(), None),
            'own grade uncapped': (_raw(own_flags=None, max_stacks=[2, 3, -1]), None),
        }
        for case, (raw, marker) in cases.items():
            with self.subTest(case=case):
                with self.assertRaises(SystemExit):
                    self._convert(raw, marker)

    def test_a_template_that_carries_its_caps_keeps_them(self):
        entry = self._convert(_raw(caps=(4, 4, 4)), _marker(cap=2))
        self.assertEqual(entry.non_crit_ranges[4], ['36-38', '44-47', '53-56'])

    def test_an_unlisted_spell_keeps_its_one_row(self):
        entry = self._convert(_raw(spell_id=1), _marker())
        self.assertFalse(entry.stacks_on_recast)
        self.assertEqual(len(entry.non_crit_ranges), 1)


class Dofus2MarrowBoneAndCarcassGrowEveryGradeUpToStack4Tests(SimpleTestCase):

    def test_each_grade_adds_its_boost_on_every_stack_up_to_4(self):
        for spell_id, boosts in BOOSTS.items():
            spell = _spell(spell_id)
            digest = spell.get_effects_digest()
            for grade, boost in enumerate(boosts):
                for ranks in (digest.non_crit_dams, digest.crit_dams):
                    first = ranks[grade][0]
                    with self.subTest(spell=spell.name, grade=grade + 1):
                        self.assertEqual(
                            [(row.min_dam, row.max_dam) for row in ranks[grade]],
                            [(first.min_dam + boost * stack, first.max_dam + boost * stack)
                             for stack in range(MARKER_MAX_STACK + 1)])

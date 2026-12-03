# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dofus 2 spell growing after each cast, whose template has no stack cap, stops growing at each grade's max_stack."""
from unittest import mock

from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version

MARROW_BONE = 13762
CARCASS = 13768
VERSION = 'dofus2'
QUOTE = 'Les dommages du sort sont augmentés après chaque lancer si la cible est la Proie.'
MAX_STACKS = [2, 3, 4]
BOOSTS = {MARROW_BONE: [6, 7, 8], CARCASS: [4, 5, 6]}


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_damage_spells')


def _spell(spell_id):
    return next(spell for spells in get_damage_spells_for_version(VERSION).values()
                for spell in spells if spell.spell_id == spell_id)


def _raw(max_stacks=MAX_STACKS, caps=(None, None, None), spell_id=MARROW_BONE):
    """Marrow Bone's 2.73 rows as the scraper hands them: a template boost with no cap."""
    levels = [{'grade': grade, 'max_stack': cap, 'max_cast_per_turn': 3,
               'max_cast_per_target': 2, 'effects': [], 'critical_effects': []}
              for grade, cap in enumerate(max_stacks, 1)]
    row = {'element': 'WATER', 'ranges': ['12-14', '16-19', '21-24'], 'situation': 'a,A|',
           'triggers': 'I'}
    return {'ankama_id': spell_id, 'name_en': 'Probe', 'level_requirements': [1, 67, 133],
            'description_fr': 'Occasionne des dommages Eau.\n' + QUOTE, 'levels': levels,
            'damage_templates': {'normal': [row],
                                 'critical': [dict(row, ranges=['15-17', '20-22', '25-29'])],
                                 'stackable_damage': {'per_stack': [6, 7, 8],
                                                      'max_stacks': list(caps)}}}


class TheGeneratorCapsTheUncappedLadderAtEachGradesMaxStackTests(SimpleTestCase):

    def _convert(self, raw):
        gen = _generator()
        with mock.patch.object(gen, 'RECAST_STACKS', gen.RECAST_STACKS_BY_VERSION[VERSION]):
            return gen.convert_spell(raw)

    def test_each_grade_stops_growing_at_its_own_max_stack(self):
        entry = self._convert(_raw())
        self.assertTrue(entry.stacks_on_recast)
        self.assertTrue(entry.recast_needs_prey)
        self.assertEqual(entry.aggregates, [('Stack %d' % stack, [stack]) for stack in range(5)])
        self.assertEqual(entry.non_crit_ranges, [['12-14', '16-19', '21-24'],
                                                 ['18-20', '23-26', '29-32'],
                                                 ['24-26', '30-33', '37-40'],
                                                 ['24-26', '37-40', '45-48'],
                                                 ['24-26', '37-40', '53-56']])

    def test_a_grade_with_no_max_stack_stops_the_generator(self):
        for case, max_stacks in {'unlimited': [2, 3, -1], 'none': [2, None, 4]}.items():
            with self.subTest(case=case):
                with self.assertRaises(SystemExit):
                    self._convert(_raw(max_stacks=max_stacks))

    def test_a_template_that_carries_its_caps_keeps_them(self):
        entry = self._convert(_raw(caps=(4, 4, 4)))
        self.assertEqual(entry.non_crit_ranges[4], ['36-38', '44-47', '53-56'])

    def test_an_unlisted_spell_keeps_its_one_row(self):
        entry = self._convert(_raw(spell_id=1))
        self.assertFalse(entry.stacks_on_recast)
        self.assertEqual(len(entry.non_crit_ranges), 1)


class Dofus2MarrowBoneAndCarcassStopAtTheirMaxStackTests(SimpleTestCase):

    def test_each_grade_climbs_its_boost_up_to_its_max_stack_then_holds(self):
        for spell_id, boosts in BOOSTS.items():
            spell = _spell(spell_id)
            digest = spell.get_effects_digest()
            for grade, (boost, cap) in enumerate(zip(boosts, MAX_STACKS)):
                for ranks in (digest.non_crit_dams, digest.crit_dams):
                    first = ranks[grade][0]
                    with self.subTest(spell=spell.name, grade=grade + 1):
                        self.assertEqual(
                            [(row.min_dam, row.max_dam) for row in ranks[grade]],
                            [(first.min_dam + boost * min(stack, cap),
                              first.max_dam + boost * min(stack, cap))
                             for stack in range(max(MAX_STACKS) + 1)])
